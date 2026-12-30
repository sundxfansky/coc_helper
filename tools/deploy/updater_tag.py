"""Pin the management image to its build inputs, independently of viewer releases."""
import argparse
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
STACK = ROOT / "compose.all.yaml"
TAG = re.compile(rb"(?m)^    image: ghcr\.io/sundxfansky/coc_helper:(updater-[0-9a-f]{16})$")


def tagged_stack():
    source = STACK.read_bytes()
    match, = TAG.finditer(source)
    start, end = match.span(1)
    # The bundle includes this YAML. Omit just its own reference from the input.
    inputs = [source[:start] + source[end:]]
    for name in ("Dockerfile.updater", "Dockerfile.updater.dockerignore", "hub_vps.py",
                 "stack_release.py", "stack_update.py"):
        inputs.append((ROOT / "tools/deploy" / name).read_bytes())
    tag = "updater-" + hashlib.sha256(b"\0".join(inputs)).hexdigest()[:16]
    return tag, source[:start] + tag.encode() + source[end:]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Refresh the image reference in compose.all.yaml")
    args = parser.parse_args()
    tag, expected = tagged_stack()
    if args.write:
        STACK.write_bytes(expected)
    elif STACK.read_bytes() != expected:
        parser.error("Run python3 -B tools/deploy/updater_tag.py --write before releasing")
    print(tag)
