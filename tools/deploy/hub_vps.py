#!/usr/bin/env python3
"""Update a COCHelper Compose installation from a public or private registry."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time
from urllib.request import ProxyHandler, build_opener

APP = "app-19.32.21"
RESOURCES = "runtime-19.32.21-4df7de78aa68"
ARCHIVE = "4df7de78aa68c232d29a2ac425ad9a0edcfad27190970fb6a47910879ea36bec"
LOCAL_ZIP = Path("COCHelper-Runtime-19.32.21.zip")
INSTALLED = "installed"
BASE = Path("compose.yaml")
OVERLAY = Path("compose.override.yaml")
STATE = Path(".cochelper-hub.json")
PROJECT = "cochelper"
HUB_MODE = False
HUB_COMPOSE = "f40525640de4afc445d90565736bf82d0863a9431c6cef9b027c81704b8fcdc3"
# This copy is baked into the dedicated updater, outside the host deployment mount.
STACK_TEMPLATE = Path("/usr/local/lib/cochelper/compose.all.yaml")
HUB_REPO = "ghcr.io/sundxfansky/coc_helper"
# Only the stand-alone 9c52535 update may be replaced during adoption.
UI_PATCH = "45e4210ef29f63b42a7fd124e23c3c170e31589c67cda1ec5155a7a7446f57b8"
# Keep the original offline installer and the one with build-time app metadata.
# Never accept a locally modified project just because it has the same service names.
BASE_COMPOSE_DIGESTS = {
    "53086d96624894b8ae7a8921de198421eac4b16ba1988b15459c49fe7fdb7857",
    "4d2a7c50902ad1a599a836902780cd3ee9d78e2c3f8148b8b26595e7d78f3118",
}
LOCAL = build_opener(ProxyHandler({}))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, timeout=120):
    return subprocess.check_output(args, text=True, timeout=timeout, stdin=subprocess.DEVNULL).strip()


def hub_overlay(source):
    """Only accept known configurations. Default Compose loads the stack pin on restart."""
    if source == HUB_COMPOSE:
        return Path(".cochelper-viewer.yaml")
    if STACK_TEMPLATE.is_file() and source == checksum(STACK_TEMPLATE.read_text()):
        return Path("compose.override.yaml")
    return None


def select_hub_project(filename, project):
    """Opt in to the standalone two-image Compose installation, never guess a directory."""
    global BASE, OVERLAY, PROJECT, HUB_MODE
    require(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.ya?ml", filename), "Invalid Compose file name")
    require(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project), "Invalid Compose project name")
    BASE, PROJECT = Path(filename), project
    OVERLAY = hub_overlay(checksum(read(BASE) or "")) or Path(".cochelper-viewer.yaml")
    HUB_MODE = True


def select_docker_project():
    """Resolve the installed project from Compose's own labels, before the first pull."""
    directory = str(Path.cwd())
    require(directory not in ("/", "/root", "/home", "/tmp") and read(Path(".env")) is None,
            "Use a dedicated installation directory without .env")
    prefix = "com.docker.compose."
    viewers = run("docker", "ps", "-a", "--filter", f"label={prefix}project.working_dir={directory}",
                  "--filter", f"label={prefix}service=viewer", "--format", "{{.ID}}").splitlines()
    if not viewers:
        # A power loss during 'compose up' can leave no viewer to inspect.
        state = json.loads(read(STATE) or "{}")
        require(state.get("pending"), "Start the original viewer first in this directory")
        if state.get("hub_project"):
            select_hub_project(state.get("hub_file", "compose.hub.yaml"), state["hub_project"])
        return
    require(len(viewers) == 1, "Multiple viewers in this directory; cannot choose a project")
    labels = json.loads(run("docker", "inspect", "-f", "{{json .Config.Labels}}", viewers[0]))
    project = labels[prefix + "project"]
    files = labels[prefix + "project.config_files"].split(",")
    base = Path(files[0])
    require(base.parent == Path.cwd() and labels[prefix + "project.working_dir"] == directory,
            "Viewer belongs to another Compose directory")
    source = checksum(read(Path(base.name)) or "")
    pin = hub_overlay(source)
    if pin:
        require(files[1:] in ([], [str(pin.absolute())]),
                "Unexpected Compose override; keeping the running configuration")
        select_hub_project(base.name, project)
    else:
        require(source in BASE_COMPOSE_DIGESTS and project == "cochelper" and base.name == "compose.yaml"
                and files[1:] in ([], [str(Path.cwd() / "compose.override.yaml")]),
                "Unsupported offline project or Compose override")


def compose(*args, overlay=False):
    files = ["-f", str(BASE)]
    if overlay and OVERLAY.exists():
        files.extend(["-f", str(OVERLAY)])
    return run("docker", "compose", "-p", PROJECT, *files, *args, timeout=300)


def read(path):
    require(not path.is_symlink(), f"Refusing symlink: {path}")
    return path.read_text() if path.exists() else None


def write(path, text):
    if text is None:
        path.unlink(missing_ok=True)
        return
    with NamedTemporaryFile("w", dir=".", delete=False) as tmp:
        tmp.write(text)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def save(state):
    write(STATE, json.dumps(state, sort_keys=True, indent=2) + "\n")


def checksum(text):
    return hashlib.sha256(text.encode()).hexdigest()


def check_repo(value):
    # Local distribution registry for isolated end-to-end testing.
    require(re.fullmatch(r"(?:ghcr\.io/|127\.0\.0\.1:[0-9]{1,5}/)?[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_.-]*", value),
            "Expected namespace/repository or ghcr.io/owner/repository")
    return value


def image_identity(meta, repo, role):
    labels = meta["Config"].get("Labels") or {}
    require(meta["Os"] == "linux" and meta["Architecture"] == "amd64", "Wrong platform")
    require(labels.get("io.cochelper.component") == role and labels.get("io.cochelper.build") == "190032022",
            "Wrong component or incompatible game build")
    refs = meta.get("RepoDigests") or []
    if repo.count("/") == 1:
        refs = {ref.removeprefix("docker.io/") for ref in refs}
    matches = [ref for ref in refs if re.fullmatch(re.escape(repo) + r"@sha256:[a-f0-9]{64}", ref)]
    require(len(matches) == 1, "Cannot pin image digest")
    if role == "runtime":
        require(labels.get("io.cochelper.archive") == ARCHIVE, "Resource ZIP identity mismatch")
        return matches[0]
    revision = labels.get("org.opencontainers.image.revision", "")
    require(re.fullmatch("[a-f0-9]{40}", revision), "Missing Git revision")
    return {"image": matches[0], "revision": revision}


def pull(repo, role):
    tag = repo + ":" + (APP if role == "app" else RESOURCES)
    run("docker", "pull", "--quiet", "--platform", "linux/amd64", tag, timeout=900)
    return image_identity(json.loads(run("docker", "image", "inspect", tag))[0], repo, role)


def keep_tag(image):
    repo, digest = image.split("@sha256:")
    require(re.fullmatch("[a-f0-9]{64}", digest), "Invalid cached digest")
    return check_repo(repo) + ":cochelper-keep-" + digest


def keep_local(image):
    # The containerd image store can discard a repo@digest when a pull moves
    # the last tag in *that repository*. An existing container is not enough.
    run("docker", "tag", image, keep_tag(image))
    run("docker", "image", "inspect", image, "--format", "{{.Id}}")


def retire(release, state):
    image = (release or {}).get("image")
    if not image or image in (state["current"].get("image"), state["previous"].get("image")):
        return
    try:
        tag = keep_tag(image)
        refs = json.loads(run("docker", "image", "inspect", tag, "--format", "{{json .RepoDigests}}"))
        if image in refs:
            run("docker", "image", "rm", tag)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("Could not remove obsolete rollback tag:", error, file=sys.stderr)


def verify_volume(resources):
    # Adoption must never write to the currently mounted data volume.
    run("docker", "volume", "inspect", "cochelper_runtime")
    command = [resources]
    if resources == INSTALLED:
        require(LOCAL_ZIP.is_file() and not LOCAL_ZIP.is_symlink(), f"Missing original {LOCAL_ZIP}")
        digest = hashlib.sha256()
        with LOCAL_ZIP.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        require(digest.hexdigest() == ARCHIVE, "Original runtime ZIP digest mismatch")
        # The offline installer already knows how to verify this specific volume.
        # Use the ZIP owner's uid so no additional capabilities are needed.
        owner = LOCAL_ZIP.stat()
        command = ["--user", f"{owner.st_uid}:{owner.st_gid}",
                   "--mount", f"type=bind,src={LOCAL_ZIP.absolute()},dst=/input.zip,readonly",
                   "cochelper-viewer:19.32.21", "python", "tools/deploy/vps_runtime.py", "install"]
    run("docker", "run", "--pull", "never", "--rm", "--network", "none", "--platform", "linux/amd64",
        "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
        "--mount", "type=volume,src=cochelper_runtime,dst=/data/local/tmp,readonly",
        *command, timeout=300)


def overlay(app, resources):
    if HUB_MODE:
        return f"# Managed by hub_vps.py\nservices:\n  viewer:\n    image: {app}\n"
    # The original gateway and both named volumes keep their project identity.
    prepare = "" if resources == INSTALLED else f"""  prepare:
    image: {resources}
    cap_add: !reset []
    command: ["python", "tools/deploy/vps_runtime.py", "install", "--pinned"]
    volumes: !override
      - runtime:/data/local/tmp
"""
    return f"""# Managed by hub_vps.py. Keep the offline compose.yaml unchanged.
services:
{prepare}  viewer:
    image: {app}
    build: !reset null
"""


def http(path):
    with LOCAL.open("http://127.0.0.1:8795" + path, timeout=6) as response:
        return response.read(1024 * 1024)


def health():
    result = json.loads(http("/health"))
    require(result.get("build") == 190032022 and result.get("runtime") == "docker"
            and result.get("engine") == "libg" and result.get("live") is True,
            "Unexpected native server")
    return result


def confirm(release):
    last_error = None
    for _ in range(20):
        try:
            info = health()
            if release.get("revision"):
                require(info.get("revision") == release["revision"], "Wrong viewer revision")
            page = http("/?lang=zh-CN")
            require(b'id="view-subtitle"' in page and b'id="layout-link-panel"' in page,
                    "Missing village UI")
            if release.get("revision"):
                require(b'id="field-focus"' in page and b"function" in http("/viewer.js"),
                        "Missing deployment bar or viewer code")
            return
        except (ValueError, OSError) as error:
            last_error = error
            time.sleep(1)
    raise RuntimeError(f"Gateway check failed: {last_error}")


def switch(release):
    write(OVERLAY, release["overlay"])
    compose("config", "--quiet", overlay=True)
    compose("up", "-d", "--no-deps", "--no-build", "--pull", "never", "--wait",
            "--wait-timeout", "220", "viewer", overlay=True)
    confirm(release)


def recover(state):
    target = state["pending"]
    require(read(OVERLAY) in (target["overlay"], state["current"]["overlay"]),
            "Another administrator changed the override; not replacing it")
    switch(state["current"])
    state["blocked"] = target.get("image")
    state.pop("pending")
    save(state)
    print("Restored and verified previous release", flush=True)


def activate(state, target, rollback=False):
    previous = state["current"]
    retired = state.get("previous")
    require(read(OVERLAY) == previous["overlay"], "Compose override changed during the pull")
    state["pending"] = target
    save(state)
    try:
        switch(target)
    except BaseException:
        print("Switch failed; restoring the preceding release", file=sys.stderr)
        recover(state)
        raise
    state["previous"], state["current"] = previous, target
    state.pop("pending")
    state["blocked"] = previous.get("image") if rollback else None
    save(state)
    retire(retired, state)
    print("Verified", target.get("revision") or "offline release", flush=True)


def first_state(repo):
    require(repo, "First run: migrate --repository namespace/repository")
    old = read(OVERLAY)
    require(old is None or checksum(old) == UI_PATCH, "Unknown compose.override.yaml; kept intact")
    return {"repository": check_repo(repo), "current": {"overlay": old}, "previous": None}


def check_hub_project():
    """Validate the active service and both existing mounts before pinning any image."""
    require(hub_overlay(checksum(read(BASE) or "")) == OVERLAY, "Unsupported standalone Compose configuration")
    viewer = compose("ps", "-a", "-q", "viewer")
    if not viewer:
        # A terminated Compose recreate can leave only the volumes and pending journal.
        journal = json.loads(read(STATE) or "{}")
        require(journal.get("pending") and journal.get("hub_project") == PROJECT, "No installed viewer")
        configure_slots(journal["hub_slots"])
        run("docker", "volume", "inspect", PROJECT + "_runtime", PROJECT + "_armies")
        return None
    container = json.loads(run("docker", "inspect", viewer))[0]
    labels = container["Config"]["Labels"]
    require(labels.get("com.docker.compose.project.working_dir") == str(Path.cwd())
            and labels.get("com.docker.compose.project") == PROJECT
            and labels.get("com.docker.compose.service") == "viewer",
            "Unexpected standalone project")
    files = labels.get("com.docker.compose.project.config_files", "").split(",")
    require(files in ([str(BASE.absolute())], [str(BASE.absolute()), str(OVERLAY.absolute())]),
            "Unexpected Compose override; keeping the running configuration")
    require(container["HostConfig"]["PortBindings"] ==
            {"8795/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8795"}]}, "Unexpected viewer port")
    mounts = {(v.get("Name"), v["Destination"], v["RW"]) for v in container["Mounts"]}
    require(mounts == {(PROJECT + "_runtime", "/data/local/tmp", False),
                       (PROJECT + "_armies", "/app/extracts/derived/village-viewer/compositions-190032022", True)},
            "Unexpected standalone viewer volumes")
    slots = [v.split("=", 1)[1] for v in container["Config"]["Env"] if v.startswith("COCHELPER_LIVE_SLOTS=")]
    require(len(slots) == 1, "Unknown live slot configuration")
    configure_slots(slots[0])
    return container


def configure_slots(value):
    require(isinstance(value, str) and re.fullmatch("[1-8]", value), "Invalid live slot count")
    os.environ["COCHELPER_LIVE_SLOTS"] = value


def adopt_hub_project(container):
    """Make the currently running digest a rollback target before pulling the channel."""
    require(container["Config"]["Image"] == HUB_REPO + ":" + APP, "Viewer is using a custom or pinned image")
    metadata = json.loads(run("docker", "image", "inspect", container["Image"]))[0]
    current = image_identity(metadata, HUB_REPO, "app")
    info = health()
    require(current["revision"] == info.get("revision"), "Running revision differs from the image")
    require(info.get("liveBusy") is False, "Finish the live battle before first migration")
    current["overlay"] = overlay(current["image"], INSTALLED)
    require(read(OVERLAY) in (None, current["overlay"]), "Unmanaged viewer override")
    keep_local(current["image"])
    state = {"repository": HUB_REPO, "current": current, "previous": None,
             "runtime_source": INSTALLED, "resources": INSTALLED, "hub_project": PROJECT,
             "hub_slots": os.environ["COCHELPER_LIVE_SLOTS"], "hub_file": str(BASE)}
    write(OVERLAY, current["overlay"])
    save(state)
    return state


def check_project():
    if HUB_MODE:
        require(read(Path(".env")) is None, "Unexpected .env; keeping the running configuration")
        return check_hub_project()
    source = read(BASE)
    require(source and checksum(source) in BASE_COMPOSE_DIGESTS, "Unsupported offline Compose configuration")
    for path in (".env", "compose.override.yml", "docker-compose.override.yml", "docker-compose.override.yaml"):
        require(read(Path(path)) is None, "Unexpected " + path)
    gateway = compose("ps", "-q", "gateway")
    require(gateway and compose("port", "gateway", "8795") == "127.0.0.1:8795", "Unexpected gateway")
    labels = json.loads(run("docker", "inspect", "-f", "{{json .Config.Labels}}", gateway))
    require(labels.get("com.docker.compose.project.working_dir") == str(Path.cwd()),
            "The gateway belongs to a different directory")


def transaction(action, repo=None, runtime_source=None):
    container = check_project()
    saved = read(STATE)
    require(saved or action == "migrate", "Run migrate once before enabling updates")
    if HUB_MODE:
        require(repo in (None, HUB_REPO) and runtime_source in (None, INSTALLED),
                "Standalone updates only track the COCHelper GHCR app and reuse installed resources")
        state = json.loads(saved) if saved else adopt_hub_project(container)
        require(state.get("hub_project") == PROJECT and state.get("repository") == HUB_REPO
                and state.get("resources") == INSTALLED, "Update state belongs to another project")
        if container:
            expected = {HUB_REPO + ":" + APP, state["current"]["image"]}
            if state.get("pending"):
                expected.add(state["pending"]["image"])
            require(container["Config"]["Image"] in expected, "Unmanaged viewer image; no changes made")
        state["hub_slots"] = os.environ["COCHELPER_LIVE_SLOTS"]
    else:
        state = json.loads(saved) if saved else first_state(repo)
        require("hub_project" not in state, "Use --hub-compose for this installation")
    repository = check_repo(state["repository"])
    require(not repo or repo == repository, "Refusing a repository change")
    source = state.get("runtime_source", repository if saved else runtime_source or repository)
    if source != INSTALLED:
        check_repo(source)
    require(not runtime_source or runtime_source == source, "Refusing a runtime source change")
    state["runtime_source"] = source
    current = state["current"]
    if action == "status":
        print(json.dumps({"repository": repository, "runtime_source": source, "image": current.get("image"),
                          "pending": "pending" in state, "blocked": state.get("blocked"),
                          "health": health()}, ensure_ascii=False))
        return
    if "pending" in state:
        try:
            if health().get("liveBusy"):
                print("Recovery deferred during a live battle", flush=True)
                return
        except (ValueError, OSError):
            pass  # An unhealthy replacement is exactly what recovery handles.
        print("Recovering an interrupted update", flush=True)
        recover(state)
        return
    require(read(OVERLAY) == current["overlay"], "Unmanaged local override; no changes made")
    if action == "rollback":
        require(state.get("previous"), "No previous release")
        require(not health().get("liveBusy"), "Finish the live battle before rollback")
        if current.get("image"):
            keep_local(current["image"])
        activate(state, state["previous"], rollback=True)
        return
    info = health()
    if info.get("liveBusy"):
        print("Skipped deployment while a live battle is active", flush=True)
        return
    if current.get("image"):
        keep_local(current["image"])
    target = pull(repository, "app")
    if target["image"] == current.get("image"):
        if info.get("revision") != current.get("revision") and not health().get("liveBusy"):
            # An explicit -f compose.yaml can bypass the saved override.
            switch(current)
        confirm(current)
        print("Already running", target["revision"], flush=True)
        return
    if target["image"] == state.get("blocked") and action != "retry":
        print("Skipped previously failed or rolled-back digest", target["image"], flush=True)
        return
    if not state.get("resources"):
        resources = INSTALLED if source == INSTALLED else pull(source, "runtime")
        verify_volume(resources)
        state["resources"] = resources
    target["overlay"] = overlay(target["image"], state["resources"])
    if health().get("liveBusy"):
        print("Battle started while fetching images; leaving viewer unchanged", flush=True)
        return
    activate(state, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("migrate", "status", "update", "retry", "rollback", "watch"))
    parser.add_argument("--directory", type=Path, default=Path.cwd())
    parser.add_argument("--docker", action="store_true", help="Run inside the dedicated Compose updater")
    parser.add_argument("--hub-compose", metavar="FILE", help="Standalone deployment using the original compose.hub.yaml")
    parser.add_argument("--project", help="Standalone Compose project name (default: cochelper-local)")
    parser.add_argument("--repository", help="Docker Hub or GHCR repository for initial migration")
    runtime = parser.add_mutually_exclusive_group()
    runtime.add_argument("--runtime-repository", dest="runtime_source", help="Separate repository for resources")
    runtime.add_argument("--use-installed-runtime", dest="runtime_source", action="store_const", const=INSTALLED,
                         help="Validate the original offline ZIP and volume without a resource pull")
    args = parser.parse_args()
    os.umask(0o077)
    os.chdir(args.directory)
    interval = 600
    if args.docker:
        if args.hub_compose or args.project or args.repository or args.runtime_source:
            parser.error("The Docker updater detects the installed project and tracks only COCHelper GHCR")
        period = os.environ.get("COCHELPER_UPDATE_INTERVAL", "600")
        if not re.fullmatch("[0-9]{1,5}", period) or not 60 <= int(period) <= 86400:
            parser.error("COCHELPER_UPDATE_INTERVAL must be 60 to 86400 seconds")
        interval = int(period)
        args.repository = HUB_REPO
        os.environ["PWD"] = str(Path.cwd())
        for key in tuple(os.environ):
            if key.startswith(("DOCKER_", "COCHELPER_", "COMPOSE_")) and key != "DOCKER_CONFIG":
                os.environ.pop(key)
    for key in ("COMPOSE_FILE", "COMPOSE_PROJECT_NAME", "COMPOSE_PROFILES"):
        os.environ.pop(key, None)
    if args.hub_compose:
        select_hub_project(args.hub_compose, args.project or "cochelper-local")
        # The stock file uses these variables for one-off developer overrides.
        for key in tuple(os.environ):
            if key.startswith("COCHELPER_"):
                os.environ.pop(key)
    elif args.project:
        parser.error("--project requires --hub-compose")
    watching = args.action == "watch"
    selected = not args.docker
    while True:
        try:
            if not selected:
                select_docker_project()
                selected = True
                if watching:
                    print(f"Watching {PROJECT} ({BASE}) via {HUB_REPO}:{APP} every {interval}s",
                          file=sys.stderr, flush=True)
            with BASE.open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                action = "update" if watching else args.action
                source = args.runtime_source
                if args.docker and not STATE.exists() and action in ("update", "migrate"):
                    action, source = "migrate", INSTALLED
                transaction(action, args.repository, source)
        except (KeyError, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
            if not watching:
                raise SystemExit(str(error))
            print("Update deferred:", error, file=sys.stderr, flush=True)
        if not watching:
            return
        time.sleep(interval)


if __name__ == "__main__":
    main()
