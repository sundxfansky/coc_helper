"""Build and publish separate COCHelper application and runtime images for linux/amd64."""

import argparse
import base64
from getpass import getpass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

import bundle
from vps_runtime import PUBLISHED_ARCHIVE

APP = "app-19.32.21"
RUNTIME = "runtime-19.32.21-" + PUBLISHED_ARCHIVE[:12]
ROOT = bundle.ROOT
sys.path.insert(0, str(ROOT / "tools/village-viewer"))
from app_version import VERSION, source_version

HUB = "https://hub.docker.com/v2/"
GHCR = "ghcr.io/"


def repo_name(name):
    if not re.fullmatch(r"(?:ghcr\.io/)?[a-z0-9][a-z0-9_-]{0,62}/[a-z0-9][a-z0-9_.-]{0,126}", name):
        raise ValueError("Use namespace/repository or ghcr.io/owner/repository without a URL or tag")
    return name


def source_label(repository):
    if not repository.startswith(GHCR):
        return []
    project = repository.removeprefix(GHCR)
    return ["--label", "org.opencontainers.image.source=https://github.com/" + project]


def runtime_context(archive, target):
    """Use a fresh, positive-list context. Do not change the app's .dockerignore."""
    if bundle.digest(bundle.regular(archive)) != PUBLISHED_ARCHIVE:
        raise ValueError("Only the verified 19.32.21 private ZIP may be packaged")
    for name in ("tools/deploy/vps_runtime.py", "tools/deploy/bundle.py",
                 "tools/clash-replay/portable_runtime.py", "tools/village-viewer/intl_equipment.py"):
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(bundle.regular(ROOT / name), dest)
    shutil.copyfile(ROOT / "tools/deploy/Dockerfile.runtime", target / "Dockerfile")
    payload = target / "input.zip"
    shutil.copyfile(archive, payload)
    payload.chmod(0o400)
    if bundle.digest(payload) != PUBLISHED_ARCHIVE:
        raise ValueError("ZIP changed while staging")


def build_runtime(repository, archive):
    with tempfile.TemporaryDirectory(prefix="cochelper-resources-") as folder:
        runtime_context(archive, Path(folder))
        subprocess.run(["docker", "build", "--platform", "linux/amd64", "--network=none",
                        *source_label(repository), "-t", f"{repository}:{RUNTIME}", folder], check=True)


def build_app(repository, revision, ndk=None):
    if not re.fullmatch(r"[0-9a-f]{40}|local", revision):
        raise ValueError("Expected a full commit ID or local")
    with tempfile.TemporaryDirectory(prefix="cochelper-bridge-") as folder:
        target = ["--target", "viewer"]
        if ndk is not None:
            from clash_sim import build_worker
            from intl_runtime import CONTAINER_BRIDGE_SHA256
            directory = Path(folder)
            build_worker(directory, ndk=ndk, client_build=190032022)
            bridge = bundle.regular(directory / "libclash_sim.so")
            # Android clang records its own host build options in .comment. Exclude
            # just that metadata before pinning the entire deployed ELF on both hosts.
            host = {"darwin": "darwin", "win32": "windows"}.get(sys.platform, "linux")
            objcopy = ndk / "toolchains/llvm/prebuilt" / (host + "-x86_64") / "bin/llvm-objcopy"
            if sys.platform == "win32":
                objcopy = objcopy.with_suffix(".exe")
            print("Compiled adapter SHA-256:", bundle.digest(bridge), flush=True)
            subprocess.run([objcopy, "--remove-section=.comment", bridge], check=True)
            checksum = bundle.digest(bridge)
            if checksum != CONTAINER_BRIDGE_SHA256:
                raise ValueError(f"Unexpected adapter checksum {checksum}. Use Android NDK 28.2.13676358.")
            target = ["--target", "viewer-release", "--build-context", "compiled-bridge=" + folder]
        identity = source_version(release=revision != "local")
        if revision != "local" and identity["revision"] != revision:
            raise ValueError("Release revision does not match the source checkout")
        subprocess.run(["docker", "build", "--platform", "linux/amd64", *target,
                        "--build-arg", "APP_VERSION=" + identity["appVersion"],
                        "--build-arg", "REVISION=" + revision, *source_label(repository),
                        "-t", f"{repository}:{APP}", "."], cwd=ROOT, check=True)


def export_runtime(repository, destination):
    """Give the existing Mac installer its original ZIP, with exclusive creation."""
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Refusing to overwrite {destination}")
    ref = repository + ":" + RUNTIME
    image = json.loads(subprocess.check_output(["docker", "image", "inspect", ref]))[0]
    tags_for(image, "runtime")
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        source = Path(folder) / "input.zip"
        container = subprocess.check_output(
            ["docker", "create", "--platform", "linux/amd64", "--network", "none",
             "--read-only", "--cap-drop", "ALL", image["Id"]], text=True).strip()
        try:
            subprocess.run(["docker", "cp", container + ":/input.zip", str(source)], check=True)
        finally:
            subprocess.run(["docker", "rm", "-v", container], check=True, stdout=subprocess.DEVNULL)
        if bundle.digest(bundle.regular(source)) != PUBLISHED_ARCHIVE:
            raise ValueError("Export failed the runtime ZIP integrity check")
        source.chmod(0o600)
        os.link(source, destination)
    print("Verified", destination)


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class HubError(ValueError):
    def __init__(self, status, path):
        self.status = status
        super().__init__(f"Docker Hub {status} at {path}. Check account, access and repository visibility.")


def hub_request(path, **kwargs):
    request = Request(HUB + path, **kwargs)
    try:
        with build_opener(NoRedirects).open(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        raise HubError(exc.code, path) from None


def repository_visibility(repository, username, secret, *, create_public=False):
    if repository.startswith(GHCR):
        raise ValueError("Docker Hub visibility checks do not apply to GHCR")
    namespace, name = repo_name(repository).split("/")
    headers = {}
    if secret:
        auth = hub_request("auth/token", headers={"Content-Type": "application/json"},
                           data=json.dumps({"identifier": username, "secret": secret}).encode())
        headers["Authorization"] = "Bearer " + auth["access_token"]
    collection = f"namespaces/{namespace}/repositories"
    path = f"{collection}/{name}"
    try:
        details = hub_request(path, headers=headers)
    except HubError as error:
        if not secret or not create_public or error.status != 404:
            raise
        # Never change visibility on an existing repository, including a hidden one.
        hub_request(collection, headers={**headers, "Content-Type": "application/json"},
                    data=json.dumps({"name": name, "namespace": namespace, "registry": "docker.io",
                                     "is_private": False,
                                     "description": "COCHelper 19.32.21 · linux/amd64"}).encode())
        details = hub_request(path, headers=headers)
    if (not isinstance(details, dict) or not isinstance(details.get("is_private"), bool)
            or details.get("namespace") != namespace or details.get("name") != name):
        raise ValueError("Cannot verify Docker Hub repository identity and visibility")
    return "private" if details["is_private"] else "public"


def tags_for(image, role):
    if image.get("Os") != "linux" or image.get("Architecture") != "amd64":
        raise ValueError("Expected a linux/amd64 image")
    labels = image["Config"].get("Labels") or {}
    if labels.get("io.cochelper.component") != role or labels.get("io.cochelper.build") != "190032022":
        raise ValueError("Incorrect component or game build")
    if role == "runtime":
        if labels.get("io.cochelper.archive") != PUBLISHED_ARCHIVE:
            raise ValueError("Missing resource archive identity")
        return [RUNTIME]
    revision = labels.get("org.opencontainers.image.revision", "")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Release builds must identify the Git commit")
    # Images published before app versioning have only a commit and a channel.
    version = labels.get("org.opencontainers.image.version")
    if version is None:
        return ["app-" + revision, APP]
    if not VERSION.fullmatch(version):
        raise ValueError("Release builds require a numeric app version")
    return ["app-" + revision, "app-v" + version, APP]


def check_content(image_id, role):
    # Run by ID. A concurrent build must not substitute the payload after inspection.
    args = ["docker", "run", "--rm", "--platform", "linux/amd64", "--network", "none",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true"]
    if role == "runtime":
        actual = subprocess.check_output(
            [*args, "--entrypoint", "sha256sum", image_id, "/input.zip"], text=True)
        if actual.strip() != PUBLISHED_ARCHIVE + "  /input.zip":
            raise ValueError("Unexpected archive inside runtime image")
    else:
        subprocess.run([*args, "--entrypoint", "python", image_id, "-B", "-c",
                        "import os, jsonschema; "
                        "assert not os.path.lexists('/input.zip'); "
                        "assert not os.path.exists('/app/.git'); "
                        "assert not os.path.exists('/intl/libg.so'); "
                        "assert os.path.isfile('/app/tools/village-viewer/serve_intl.py')"], check=True)


def publish(repository, role, username, source=None, *, via_crane=False, visibility="auto",
            create_public=False, use_docker_login=False, confirm_redistribution=False):
    ghcr = repo_name(repository).startswith(GHCR)
    if source:
        repo_name(source)
    if ghcr and (create_public or visibility != "auto"):
        raise ValueError("Manage GHCR package visibility on GitHub. --visibility and --create-public are Docker Hub only.")
    if ghcr and role != "app" and not confirm_redistribution:
        raise ValueError("The runtime contains third-party files. GHCR requires --confirm-redistribution.")
    if confirm_redistribution and (not ghcr or role == "app"):
        raise ValueError("--confirm-redistribution applies only to GHCR runtime publishing")
    if create_public and visibility != "public":
        raise ValueError("--create-public requires --visibility public")
    if not ghcr and use_docker_login and (visibility != "public" or create_public):
        raise ValueError("--use-docker-login requires an existing repository and --visibility public")
    if via_crane and not shutil.which("crane"):
        raise ValueError("--via-crane requires crane on the host PATH")
    # Never pass registry secrets to the inspected image or reuse a token on another host.
    hub_token = os.environ.pop("DOCKERHUB_TOKEN", None)
    ghcr_token = os.environ.pop("GHCR_TOKEN", None)
    token = ghcr_token if ghcr else hub_token
    roles = ("runtime", "app") if role == "release" else (role,)
    pending = []
    for component in roles:
        ref = (source or repository) + ":" + (RUNTIME if component == "runtime" else APP)
        image = json.loads(subprocess.check_output(["docker", "image", "inspect", ref]))[0]
        pending.append((component, image, tags_for(image, component)))
    if use_docker_login:
        # Docker or crane handles registry authentication.
        token = None
    elif not token:
        registry = "GHCR" if ghcr else "Docker Hub"
        token = getpass(f"{registry} access token: ")
        if not token:
            raise ValueError(f"Missing {registry} access token")
    if not ghcr:
        actual = repository_visibility(repository, username, token, create_public=create_public)
        if visibility != "auto" and visibility != actual:
            raise ValueError(f"Expected a {visibility} repository, Docker Hub reports {actual}. Nothing uploaded.")
        if actual == "public" and "runtime" in roles and visibility != "public":
            raise ValueError("The full runtime includes third-party files. If cleared for redistribution, "
                             "select --visibility public explicitly. Use push-app for program-only publishing.")
        print(f"Verified {actual} Docker Hub repository {repository}.", flush=True)
    print(f"Publishing {', '.join(roles)} to {repository}.", flush=True)
    for component, image, _ in pending:
        check_content(image["Id"], component)
    env = dict(os.environ)
    with tempfile.TemporaryDirectory(prefix="cochelper-push-") as folder:
        if not use_docker_login:
            # Token-based CI must not change a developer's saved keychain account.
            if not env.get("DOCKER_HOST"):
                env["DOCKER_HOST"] = subprocess.check_output(
                    ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], text=True).strip()
            env.pop("DOCKER_CONTEXT", None)
            env["DOCKER_CONFIG"] = folder
            auth = base64.b64encode(f"{username}:{token}".encode()).decode()
            config = Path(folder) / "config.json"
            config.touch(mode=0o600)
            host = "ghcr.io" if ghcr else "https://index.docker.io/v1/"
            config.write_text(json.dumps({"auths": {host: {"auth": auth}}}))
        for _, image, tags in pending:
            if via_crane:
                # The Colima VM can be offline while the Mac has registry access.
                # Export the checked image ID locally and send it from the host.
                tar = str(Path(folder) / "image.tar")
                subprocess.run(["docker", "image", "save", "-o", tar, image["Id"]], check=True)
                for tag in tags:
                    subprocess.run(["crane", "push", tar, repository + ":" + tag, "--platform", "linux/amd64"],
                                   env=env, check=True)
                os.unlink(tar)
                continue
            for tag in tags:
                dest = repository + ":" + tag
                subprocess.run(["docker", "tag", image["Id"], dest], env=env, check=True)
                subprocess.run(["docker", "push", dest], env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build-app", "build-runtime", "push-app", "push-runtime",
                                          "push-release", "export-runtime"))
    parser.add_argument("repository", type=repo_name, help="namespace/repository or ghcr.io/owner/repository")
    parser.add_argument("--zip", type=Path, default=ROOT / bundle.NAME)
    parser.add_argument("--revision", default="local")
    parser.add_argument("--ndk", type=Path, help="Build the current x86-64 adapter using NDK 28.2.13676358")
    parser.add_argument("--username", help="Registry login (defaults to the repository owner)")
    parser.add_argument("--source", type=repo_name, help="Local image repository to use for push commands")
    parser.add_argument("--via-crane", action="store_true", help="Push from the host when Docker has no network access")
    parser.add_argument("--visibility", choices=("auto", "public", "private"), default="auto",
                        help="Docker Hub only. Public runtime uploads require --visibility public.")
    parser.add_argument("--create-public", action="store_true",
                        help="Create the specified public repository only if it is missing. Requires --visibility public.")
    parser.add_argument("--use-docker-login", action="store_true",
                        help="Use Docker's current session for GHCR or an existing public Docker Hub repository")
    parser.add_argument("--confirm-redistribution", action="store_true",
                        help="Confirm permission to distribute the full runtime to the selected GHCR package")
    args = parser.parse_args()
    if not args.action.startswith("push-") and (
            args.source or args.via_crane or args.visibility != "auto" or args.create_public or
            args.use_docker_login or args.confirm_redistribution):
        parser.error("Publishing options require a push command")
    if args.ndk and args.action != "build-app":
        parser.error("--ndk requires build-app")
    if args.action == "build-app":
        build_app(args.repository, args.revision, args.ndk)
    elif args.action == "build-runtime":
        build_runtime(args.repository, args.zip)
    elif args.action == "export-runtime":
        export_runtime(args.repository, args.zip)
    else:
        username = args.username or os.environ.get("GHCR_USERNAME" if args.repository.startswith(GHCR) else "DOCKERHUB_USERNAME")
        publish(args.repository, args.action.split("-")[1], username or args.repository.split("/")[-2],
                args.source, via_crane=args.via_crane, visibility=args.visibility, create_public=args.create_public,
                use_docker_login=args.use_docker_login, confirm_redistribution=args.confirm_redistribution)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
