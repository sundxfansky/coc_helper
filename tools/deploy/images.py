"""Build two separate linux/amd64 images. Only the private publisher reads a Hub token."""

import argparse
import base64
from getpass import getpass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

import bundle
from vps_runtime import PUBLISHED_ARCHIVE

APP = "app-19.32.18"
RUNTIME = "runtime-19.32.18-" + PUBLISHED_ARCHIVE[:12]
ROOT = bundle.ROOT
HUB = "https://hub.docker.com/v2/"


def repo_name(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,62}/[a-z0-9][a-z0-9_.-]{0,126}", name):
        raise ValueError("Use a Docker Hub namespace/repository without a URL or tag")
    return name


def runtime_context(archive, target):
    """Use a fresh, positive-list context. Do not change the app's .dockerignore."""
    if bundle.digest(bundle.regular(archive)) != PUBLISHED_ARCHIVE:
        raise ValueError("Only the verified 19.32.18 private ZIP may be packaged")
    for name in ("tools/deploy/vps_runtime.py", "tools/deploy/bundle.py",
                 "tools/clash-replay/portable_runtime.py"):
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
                        "-t", f"{repository}:{RUNTIME}", folder], check=True)


def build_app(repository, revision):
    if not re.fullmatch(r"[0-9a-f]{40}|local", revision):
        raise ValueError("Expected a full commit ID or local")
    subprocess.run(["docker", "build", "--platform", "linux/amd64", "--target", "viewer",
                    "--build-arg", "REVISION=" + revision, "-t", f"{repository}:{APP}", "."],
                   cwd=ROOT, check=True)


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


def hub_request(path, **kwargs):
    request = Request(HUB + path, **kwargs)
    try:
        with build_opener(NoRedirects).open(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        raise ValueError(f"Docker Hub {exc.code} at {path}. Check account, access and repository visibility.") from None


def require_private(repository, username, secret):
    namespace, name = repo_name(repository).split("/")
    auth = hub_request("auth/token", headers={"Content-Type": "application/json"},
                       data=json.dumps({"identifier": username, "secret": secret}).encode())
    details = hub_request(f"namespaces/{namespace}/repositories/{name}",
                          headers={"Authorization": "Bearer " + auth["access_token"]})
    if (details.get("is_private") is not True or details.get("namespace") != namespace
            or details.get("name") != name):
        raise ValueError("Publishing requires an existing private Docker Hub repository")


def tags_for(image, role):
    if image.get("Os") != "linux" or image.get("Architecture") != "amd64":
        raise ValueError("Expected a linux/amd64 image")
    labels = image["Config"].get("Labels") or {}
    if labels.get("io.cochelper.component") != role or labels.get("io.cochelper.build") != "190032019":
        raise ValueError("Incorrect component or game build")
    if role == "runtime":
        if labels.get("io.cochelper.archive") != PUBLISHED_ARCHIVE:
            raise ValueError("Missing resource archive identity")
        return [RUNTIME]
    revision = labels.get("org.opencontainers.image.revision", "")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Release builds must identify the Git commit")
    return ["app-" + revision, APP]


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


def publish(repository, role, username, source=None, *, via_crane=False):
    if via_crane and not shutil.which("crane"):
        raise ValueError("--via-crane requires crane on the host PATH")
    token = os.environ.pop("DOCKERHUB_TOKEN", None)
    roles = ("runtime", "app") if role == "release" else (role,)
    pending = []
    for component in roles:
        ref = (source or repository) + ":" + (RUNTIME if component == "runtime" else APP)
        image = json.loads(subprocess.check_output(["docker", "image", "inspect", ref]))[0]
        pending.append((component, image, tags_for(image, component)))
    token = token or getpass("Docker Hub access token: ")
    require_private(repository, username, token)
    for component, image, _ in pending:
        check_content(image["Id"], component)
    # An isolated config avoids changing a developer's saved keychain account.
    env = dict(os.environ)
    if not env.get("DOCKER_HOST"):
        env["DOCKER_HOST"] = subprocess.check_output(
            ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], text=True).strip()
    env.pop("DOCKER_CONTEXT", None)
    with tempfile.TemporaryDirectory(prefix="cochelper-push-") as folder:
        env["DOCKER_CONFIG"] = folder
        auth = base64.b64encode(f"{username}:{token}".encode()).decode()
        config = Path(folder) / "config.json"
        config.touch(mode=0o600)
        config.write_text(json.dumps({"auths": {"https://index.docker.io/v1/": {"auth": auth}}}))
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
    parser.add_argument("repository", type=repo_name, help="Docker Hub namespace/repository")
    parser.add_argument("--zip", type=Path, default=ROOT / bundle.NAME)
    parser.add_argument("--revision", default="local")
    parser.add_argument("--username", default=os.environ.get("DOCKERHUB_USERNAME"))
    parser.add_argument("--source", type=repo_name, help="Local image repository to use for push commands")
    parser.add_argument("--via-crane", action="store_true", help="Push from the host when Docker has no network access")
    args = parser.parse_args()
    if (args.source or args.via_crane) and not args.action.startswith("push-"):
        parser.error("--source and --via-crane require a push command")
    if args.action == "build-app":
        build_app(args.repository, args.revision)
    elif args.action == "build-runtime":
        build_runtime(args.repository, args.zip)
    elif args.action == "export-runtime":
        export_runtime(args.repository, args.zip)
    else:
        publish(args.repository, args.action.split("-")[1], args.username or args.repository.split("/")[0],
                args.source, via_crane=args.via_crane)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
