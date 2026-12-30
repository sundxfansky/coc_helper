"""Transactional updates for official three-service compose.all.yaml deployments."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time

# Python runs with -I. Import only the management image's baked-in siblings.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hub_vps import (BASE, HUB_REPO, OVERLAY, STACK_TEMPLATE, STATE as OLD_STATE, checksum,
                     http, keep_local, read, require, retire, run, write)
from stack_release import (CHANNEL, DIGEST, LABEL, ROLES, encode, identity, image, validate,
                           verify_image)

STATE = Path(".cochelper-stack.json")
READY = Path("/tmp/stack-ready")
LEGACY = {
    "5162efb67fa2c889f714fb946b15660025b279f4276741ba19baa651bdd2b7f6",  # 1.0.5
    "d1a050eda2d58ba114262675b0eba427c7589e71c74c5740da0b71766689868b",  # 1.0.6
}
PREFIX = "com.docker.compose."
ARMIES = "/app/extracts/derived/village-viewer/compositions-"
ERRORS = (KeyError, TypeError, ValueError, OSError, RuntimeError, subprocess.SubprocessError)


def save(state):
    write(STATE, json.dumps(state, sort_keys=True, indent=2) + "\n")


def inspect_image(ref, *, quiet=False):
    if quiet:
        return json.loads(subprocess.check_output(["docker", "image", "inspect", ref],
                                                  stderr=subprocess.DEVNULL, timeout=120))[0]
    return json.loads(run("docker", "image", "inspect", ref))[0]


def digest_of(meta):
    matches = [ref.split("@")[1] for ref in meta.get("RepoDigests", [])
               if re.fullmatch(re.escape(HUB_REPO) + "@" + DIGEST, ref)]
    require(len(matches) == 1, "Expected one immutable image from the COCHelper repository")
    return matches[0]


def fetch():
    # Never start the channel image or accept remote commands, repository names or paths.
    run("docker", "pull", "--quiet", "--platform", "linux/amd64", CHANNEL, timeout=180)
    metadata = inspect_image(CHANNEL)
    digest_of(metadata)
    labels = metadata["Config"]["Labels"]
    require(labels.get("io.cochelper.component") == "stack-release", "Wrong release channel")
    release = json.loads(labels[LABEL])
    require(encode(release) == labels[LABEL], "Invalid release encoding")
    return release


def volume_key(state, release):
    # A replacement ZIP for the same game build also needs a separate tree.
    name = "runtime"
    if release["archive"] != state["initialArchive"]:
        name += "_" + release["archive"]
    return name


def volume(state, release):
    return state["project"] + "_" + volume_key(state, release)


def overlay(state, release):
    validate(release)
    key = volume_key(state, release)
    return f"""# Managed by COCHelper. Keep compose.yaml and .cochelper-stack.json.
services:
  prepare:
    image: {image(release, 'runtime')}
    volumes: !override
      - {key}:/data/local/tmp
  viewer:
    image: {image(release, 'app')}
    environment:
      COCHELPER_LIVE_SLOTS: ${{COCHELPER_LIVE_SLOTS:-{state['slots']}}}
    volumes: !override
      - {key}:/data/local/tmp:ro
      - armies:{ARMIES}{release['build']}
  updater:
    image: {image(release, 'updater')}
    environment:
      COCHELPER_UPDATE_INTERVAL: ${{COCHELPER_UPDATE_INTERVAL:-{state['interval']}}}
volumes:
  {key}: {{}}
"""


def compose(state, *args, override=OVERLAY, timeout=360):
    files = ["-f", str(BASE)]
    if override and override.exists():
        files.extend(["-f", str(override)])
    return run("docker", "compose", "-p", state["project"], *files, *args, timeout=timeout)


def check_directory():
    require(str(Path.cwd()) not in ("/", "/tmp", "/home", "/root"), "Use a dedicated installation directory")
    for name in (".env", "compose.override.yml", "docker-compose.override.yaml", "docker-compose.override.yml"):
        require(read(Path(name)) is None, f"Unexpected {name}")
    return checksum(read(BASE) or "")


def load_state():
    source = check_directory()
    state = json.loads(read(STATE) or "{}")
    if not state:
        require(source in LEGACY or source == checksum(STACK_TEMPLATE.read_text()),
                "Use the unmodified full Compose file saved as compose.yaml")
        return None
    require(state["base"] == source and state.get("filename", "compose.yaml") == BASE.name
            and re.fullmatch("[a-z0-9][a-z0-9_-]*", state["project"])
            and re.fullmatch("[0-9a-f]{64}", state["initialArchive"])
            and type(state["slots"]) is int and 1 <= state["slots"] <= 8
            and type(state["interval"]) is int and 60 <= state["interval"] <= 86400,
            "Unexpected installation or stack state")
    originals = [overlay(state, state["current"])]
    if state.get("pending"):
        originals.append(overlay(state, state["pending"]))
        slots = state.get("pendingSlots", state["slots"])
        require(type(slots) is int and 1 <= slots <= 8, "Invalid pending slot count")
    if state.get("previous"):
        validate(state["previous"])
    require(read(OVERLAY) in originals, "Unmanaged Compose override. No changes made")
    return state


def viewer():
    ids = run("docker", "ps", "-a", "--filter", f"label={PREFIX}project.working_dir={Path.cwd()}",
              "--filter", f"label={PREFIX}service=viewer", "--format", "{{.ID}}").splitlines()
    require(len(ids) == 1, "Expected one viewer in this directory")
    return json.loads(run("docker", "inspect", ids[0]))[0]


def check_viewer(container, state, release):
    labels = container["Config"]["Labels"]
    files = labels[PREFIX + "project.config_files"].split(",")
    require(labels[PREFIX + "project"] == state["project"]
            and labels[PREFIX + "project.working_dir"] == str(Path.cwd())
            and labels[PREFIX + "service"] == "viewer"
            and files in ([str(BASE.absolute())], [str(BASE.absolute()), str(OVERLAY.absolute())]),
            "Unexpected viewer project or Compose files")
    require(container["HostConfig"]["PortBindings"] ==
            {"8795/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8795"}]}, "Unexpected viewer port")
    mounts = {(v.get("Name"), v["Destination"], v["RW"]) for v in container["Mounts"]}
    require(mounts == {(volume(state, release), "/data/local/tmp", False),
                       (state["project"] + "_armies", ARMIES + str(release["build"]), True)},
            "Unexpected runtime or army volume")
    require(container["Image"] == inspect_image(image(release, "app"))["Id"], "Unmanaged viewer image")
    slots, = [v.split("=")[1] for v in container["Config"]["Env"] if v.startswith("COCHELPER_LIVE_SLOTS=")]
    require(re.fullmatch("[1-8]", slots), "Unexpected live slot count")
    return int(slots)


def health():
    return json.loads(http("/health"))


def confirm(release, slots):
    info = health()
    expected = {k: release[k] for k in ("build", "revision", "appVersion", "resourceVersion")}
    expected.update(version=release["resourceVersion"], runtime="docker", engine="libg",
                    liveSlots=slots, workers=slots + 1)
    require(info.get("live") is True and all(info.get(k) == v for k, v in expected.items()),
            "Unexpected native viewer version or capacity")
    return info


def idle(info):
    return info.get("liveBusy") is False and not info.get("liveActive") and not info.get("liveWaiting")


def adopt(interval, migrate):
    """Pin the running app and existing volume before fetching any channel."""
    base, template = read(BASE), STACK_TEMPLATE.read_text()
    legacy = checksum(base) in LEGACY
    require(base == template or (legacy and migrate), "Run migrate once for the original full stack")
    container = viewer()
    project = container["Config"]["Labels"][PREFIX + "project"]
    require(re.fullmatch("[a-z0-9][a-z0-9_-]*", project), "Invalid Compose project name")
    app = inspect_image(container["Image"])
    runtime_ref, = re.findall(r"(?m)^    image: (\S+:runtime-\S+)@sha256:([0-9a-f]{64})$", base)
    runtime = inspect_image(HUB_REPO + "@sha256:" + runtime_ref[1])
    updater_ref, = re.findall(r"(?m)^    image: (\S+:updater-[a-f0-9]{16})$", template)
    updater = inspect_image(updater_ref)
    meta = app["Config"]["Labels"]
    info = health()
    release = validate(dict(schema=1, app=digest_of(app), runtime="sha256:" + runtime_ref[1],
                            updater=digest_of(updater), build=info["build"], resourceVersion=info["resourceVersion"],
                            revision=meta["org.opencontainers.image.revision"],
                            appVersion=meta["org.opencontainers.image.version"],
                            archive=runtime["Config"]["Labels"]["io.cochelper.archive"]))
    for role, metadata in zip(ROLES, (app, runtime, updater)):
        verify_image(metadata, release, role)
    require(runtime_ref[0] == f"{HUB_REPO}:runtime-{release['resourceVersion']}-{release['archive'][:12]}",
            "Wrong initial runtime")
    state = dict(project=project, base=checksum(base), filename=BASE.name, initialArchive=release["archive"], interval=interval,
                 current=release, previous=None, blocked=None)
    state["slots"] = check_viewer(container, state, release)
    require(idle(confirm(release, state["slots"])), "Wait for the active battle and queue before adoption")
    old = read(OVERLAY)
    journal = json.loads(read(OLD_STATE) or "{}")
    if journal:
        require(legacy and not journal.get("pending") and journal["hub_project"] == project
                and journal["hub_file"] == BASE.name and journal["repository"] == HUB_REPO
                and journal["current"]["image"] == image(release, "app")
                and old == f"# Managed by hub_vps.py\nservices:\n  viewer:\n    image: {image(release, 'app')}\n",
                "Unknown or interrupted legacy update. Keeping all files")
    else:
        require(old is None, "Unmanaged Compose override")
    require(container["Config"]["Image"] in (image(release, "app"), HUB_REPO + ":app-" + release["resourceVersion"]),
            "Custom viewer image")
    for role in ROLES:
        keep_local(image(release, role))
    require(check_directory() == state["base"] and read(OVERLAY) == old and not STATE.exists(),
            "Installation changed during adoption")
    write(OVERLAY, overlay(state, release))
    try:
        compose(state, "config", "--quiet")
        save(state)
        if legacy:
            # Run from a one-off container using the downloaded, newer Compose file.
            start(state, "updater")
    except BaseException:
        write(OVERLAY, old)
        write(STATE, None)
        if legacy:
            start(state, "updater")
        raise
    print("Adopted", project, release["appVersion"], release["resourceVersion"], flush=True)
    return state


def newer(current, target):
    """Allow component-only fixes but never silently return to an older channel."""
    def version(release, key):
        return tuple(map(int, release[key].split(".")))

    return (target["build"] >= current["build"] and
            all(version(target, k) >= version(current, k) for k in ("appVersion", "resourceVersion")))


def stage(state, target):
    current = state["current"]
    for role in ROLES:
        ref = image(target, role)
        try:
            metadata = inspect_image(ref, quiet=True)
        except subprocess.CalledProcessError:
            print(f"Fetching {role} {target[role]}", flush=True)
            platform = [] if role == "updater" else ["--platform", "linux/amd64"]
            run("docker", "pull", "--quiet", *platform, ref, timeout=1800)
            metadata = inspect_image(ref)
        verify_image(metadata, target, role)
        if current[role] != target[role]:
            keep_local(ref)

    require(check_directory() == state["base"], "Compose changed while downloading images")
    # Only prepare sees a writable staging volume. The running viewer cannot see this tree.
    with NamedTemporaryFile("w", dir=".", suffix=".yaml") as candidate:
        candidate.write(overlay(state, target))
        candidate.flush()
        path = Path(candidate.name)
        compose(state, "config", "--quiet", override=path)
        if target["archive"] != current["archive"]:
            print(compose(state, "run", "--rm", "--no-deps", "--pull", "never", "prepare",
                          override=path, timeout=1200), flush=True)
        elif target["runtime"] != current["runtime"]:
            # An importer-only update can verify, but must not modify, the live tree.
            run("docker", "run", "--rm", "--pull", "never", "--platform", "linux/amd64",
                "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt",
                "no-new-privileges:true", "--mount",
                f"type=volume,src={volume(state, current)},dst=/data/local/tmp,readonly",
                image(target, "runtime"), timeout=600)
    run("docker", "volume", "inspect", volume(state, target), state["project"] + "_armies")


def start(state, service):
    # A new volume can have the same Compose key and viewer digest (art-only update).
    recreate = ["--force-recreate"] if service == "viewer" else []
    compose(state, "up", "-d", "--no-deps", "--no-build", "--pull", "never", "--wait",
            "--wait-timeout", "240", *recreate, service)


def switch(state, target, source):
    run("docker", "volume", "inspect", volume(state, target), state["project"] + "_armies")
    require(load_state() == state, "Concurrent state change")
    slots = state.get("pendingSlots", state["slots"])
    os.environ["COCHELPER_LIVE_SLOTS"] = str(slots)
    write(OVERLAY, overlay(state, target))
    if target["app"] != source["app"] or target["archive"] != source["archive"]:
        start(state, "viewer")
    require(check_viewer(viewer(), state, target) == slots, "Changed live capacity")
    confirm(target, slots)
    require(b'id="field-focus"' in http("/?lang=zh-CN") and b"function" in http("/viewer.js"),
            "Missing deployment bar or viewer script")
    if target["updater"] != source["updater"]:
        start(state, "updater")


def recover(state):
    target = state["pending"]
    try:
        busy = not idle(health())
    except (OSError, ValueError):
        busy = False  # An unhealthy replacement is why we need the previous images.
    if busy:
        if target["updater"] != state["current"]["updater"]:
            # A battle can start on the new viewer just as its manager fails.
            # Keep serving it but leave a working manager to retry recovery.
            require(load_state() == state, "Unexpected change during recovery")
            write(OVERLAY, overlay(state, state["current"]))
            start(state, "updater")
        print("Recovery deferred during battle or queue", flush=True)
        return
    switch(state, state["current"], target)
    state["blocked"] = identity(target)
    state.pop("pending")
    state.pop("pendingSlots", None)
    save(state)
    print("Restored previous stack", flush=True)


def activate(state, target, rollback):
    current = state["current"]
    slots = int(os.environ.get("COCHELPER_LIVE_SLOTS", state["slots"]))
    stage(state, target)
    require(load_state() == state, "Deployment changed during staging")
    require(check_viewer(viewer(), state, current) == slots, "Viewer changed during staging")
    if not idle(confirm(current, slots)):
        print("Battle or queue started during staging. Keeping the running release", flush=True)
        return
    state["pending"] = target
    state["pendingSlots"] = slots
    save(state)
    try:
        switch(state, target, current)
    except BaseException:
        print("Switch failed. Restoring the previous stack", file=sys.stderr, flush=True)
        recover(state)
        raise
    retired = state["previous"]
    state.update(previous=current, current=target, blocked=identity(current) if rollback else None)
    state.pop("pending")
    state.pop("pendingSlots")
    save(state)
    if retired:
        # Release only our extra cache tags. Keep all named volumes, including older archives.
        for role in ROLES:
            retire({"image": image(retired, role)}, {
                key: {"image": image(state[key], role)} for key in ("current", "previous")})
    print("Verified", target["appVersion"], target["resourceVersion"], target["revision"], flush=True)


def delegate(state):
    # Detached one-off containers survive the replacement of the Compose updater service.
    # Use only the previously validated configuration and the installed management image.
    require(load_state() == state, "Unexpected Compose state before handoff")
    print("Handing off updater replacement to a one-off container", flush=True)
    with NamedTemporaryFile("w", dir=".", suffix=".yaml") as config:
        config.write(overlay(state, state["current"]))
        config.flush()
        return compose(state, "run", "-d", "--no-deps", "--rm", "--pull", "never", "updater", "handoff",
                       override=Path(config.name))


def transaction(action, interval):
    state = load_state()
    if not state:
        require(action in ("watch", "update", "migrate"), "No installed stack state")
        state = adopt(interval, action == "migrate")
    current = state["current"]
    if action == "status":
        try:
            info = health()
        except (OSError, ValueError):
            info = None
        print(json.dumps({**state, "channel": CHANNEL, "volume": volume(state, current), "health": info}))
        return
    if action == "migrate":
        return
    os.environ["COCHELPER_UPDATE_INTERVAL"] = str(interval)
    if state.get("pending"):
        if action == "watch" and state["pending"]["updater"] != current["updater"]:
            return delegate(state)
        return recover(state)
    slots = check_viewer(viewer(), state, current)
    if not idle(confirm(current, slots)):
        print("Skipped deployment during battle or queue", flush=True)
        return
    os.environ["COCHELPER_LIVE_SLOTS"] = str(slots)
    rollback = action == "rollback"
    target = state["previous"] if rollback else fetch()
    require(target, "No previous release")
    if target == current:
        print("Already running", current["appVersion"], current["resourceVersion"], flush=True)
        return
    if not rollback:
        require(newer(current, target), "Ignoring a stale release channel")
        if state["blocked"] == identity(target) and action != "retry":
            print("Skipped a failed or rolled-back release", flush=True)
            return
    if action == "watch" and target["updater"] != current["updater"]:
        return delegate(state)
    activate(state, target, rollback)


def main():
    global BASE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("watch", "update", "migrate", "status", "retry", "rollback", "handoff"))
    action = parser.parse_args().action
    os.umask(0o077)
    period = os.environ.get("COCHELPER_UPDATE_INTERVAL", "600")
    if not re.fullmatch("[0-9]{1,5}", period) or not 60 <= int(period) <= 86400:
        parser.error("COCHELPER_UPDATE_INTERVAL must be 60 to 86400 seconds")
    for key in tuple(os.environ):
        if key.startswith(("COMPOSE_", "DOCKER_", "COCHELPER_")) and key != "DOCKER_CONFIG":
            os.environ.pop(key)
    os.environ["PWD"] = str(Path.cwd())
    if not BASE.exists() and Path("compose.all.yaml").is_file():
        BASE = Path("compose.all.yaml")
    watching = action == "watch"
    if watching:
        # Readiness must not depend on the lock held by the process replacing this service.
        load_state()
        run("docker", "compose", "version")
        run("docker", "version", "--format", "{{.Server.Version}}")
        print(f"Watching {CHANNEL} every {period}s", flush=True)
    READY.touch()
    while True:
        try:
            if action == "status":
                # A long pull or an interrupted switch must not hide the persisted journal.
                return transaction(action, int(period))
            with BASE.open() as lock:
                flags = fcntl.LOCK_EX if action == "handoff" else fcntl.LOCK_EX | fcntl.LOCK_NB
                fcntl.flock(lock, flags)
                worker = transaction(action, int(period))
            if worker:
                # Forward diagnostics only. Stopping this log reader cannot kill the worker.
                subprocess.run(["docker", "logs", "-f", worker], timeout=3000, check=False)
        except BlockingIOError:
            if not watching:
                raise SystemExit("Another update is in progress")
            time.sleep(5)
            continue
        except ERRORS as error:
            if not watching:
                raise SystemExit(str(error))
            print("Update deferred:", error, file=sys.stderr, flush=True)
        if not watching:
            return
        time.sleep(int(period))


if __name__ == "__main__":
    main()
