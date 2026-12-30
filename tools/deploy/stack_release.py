"""Shared schema for the one-file Compose channel. It carries data, never YAML or commands."""

import argparse
import json
import re

from hub_vps import APP, ARCHIVE, HUB_REPO, RESOURCES, checksum, require

CHANNEL = HUB_REPO + ":stack-stable"
LABEL = "io.cochelper.release"
ROLES = ("app", "runtime", "updater")
VERSION = r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}"
DIGEST = r"sha256:[0-9a-f]{64}"


def validate(release):
    fields = {"schema", "build", "appVersion", "resourceVersion", "revision", "archive", *ROLES}
    require(isinstance(release, dict) and set(release) == fields, "Invalid stack release fields")
    require(type(release["schema"]) is int and release["schema"] == 1, "Unsupported stack release schema")
    require(type(release["build"]) is int and 0 < release["build"] < 2**31, "Invalid game build")
    for key, pattern in (("appVersion", VERSION), ("resourceVersion", VERSION),
                         ("revision", "[0-9a-f]{40}"), ("archive", "[0-9a-f]{64}"),
                         *((role, DIGEST) for role in ROLES)):
        require(isinstance(release[key], str) and re.fullmatch(pattern, release[key]),
                f"Invalid stack release {key}")
    require(len({release[key] for key in ROLES}) == len(ROLES), "Duplicate component digest")
    return release


def encode(release):
    return json.dumps(validate(release), sort_keys=True, separators=(",", ":"))


def identity(release):
    return checksum(encode(release))


def image(release, role):
    return HUB_REPO + "@" + release[role]


def verify_image(meta, release, role):
    """The daemon verifies content by digest. Also check the publisher's compatibility labels."""
    labels = meta["Config"].get("Labels") or {}
    require(meta["Os"] == "linux" and labels.get("io.cochelper.component") == role,
            f"Unexpected {role} image")
    require(image(release, role) in meta["RepoDigests"], f"Wrong {role} digest")
    if role == "updater":
        require(meta["Architecture"] in ("amd64", "arm64") and labels.get("io.cochelper.stack") == "1",
                "Incompatible updater")
        return
    require(meta["Architecture"] == "amd64" and labels.get("io.cochelper.build") == str(release["build"]),
            f"Incompatible {role} build")
    if role == "runtime":
        require(labels.get("io.cochelper.archive") == release["archive"], "Wrong resource ZIP")
    else:
        require(labels.get("org.opencontainers.image.revision") == release["revision"]
                and labels.get("org.opencontainers.image.version") == release["appVersion"],
                "Wrong application revision or version")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*ROLES, "revision", "version"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--build", type=int, required=True)
    args = parser.parse_args()
    version = APP.removeprefix("app-")
    require(RESOURCES == f"runtime-{version}-{ARCHIVE[:12]}", "Mismatched runtime tag")
    print(encode(dict(schema=1, build=args.build, appVersion=args.version, resourceVersion=version,
                      revision=args.revision, archive=ARCHIVE, app=args.app, runtime=args.runtime,
                      updater=args.updater)))


if __name__ == "__main__":
    main()
