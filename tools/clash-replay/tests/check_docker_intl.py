"""Offline smoke test for the local Android 14 x86-64 userland and the upstream bridge."""

import json
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from intl_runtime import BRIDGE, digest, docker_command, verify_inputs

REPORT = BRIDGE / "docker-190032019.json"


def main():
    source, count = verify_inputs()
    command, image = docker_command(BRIDGE)

    def run(*args, check=True):
        result = subprocess.run(
            [*command, *args],
            check=False,
            text=True,
            input="",
            capture_output=True,
            timeout=45,
        )
        if check and result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return result

    identity = json.loads(run("/probe/bridge-build").stdout)
    if identity["machine"] != "x86_64" or identity["kernel"] != "Linux":
        raise RuntimeError("Unexpected guest architecture")
    dependencies = run("--list", "/intl/libg.so").stdout.splitlines()
    if not dependencies or any("not found" in line for line in dependencies):
        raise RuntimeError("Incomplete linker resolution")
    worker = run("/bridge/replay-worker", "/intl/libg.so", "/assets", check=False)
    line = worker.stdout.splitlines()
    reply = json.loads(line[0]) if line and line[0].startswith("{") else {}
    ready = reply.get("status") == 0 and worker.returncode == 0
    report = {
        "source": source,
        "inputsChecked": count,
        "image": image,
        "guest": identity,
        "bridgeSha256": digest(BRIDGE / "libclash_sim.so"),
        "workerSha256": digest(BRIDGE / "replay-worker"),
        "dependencyLines": len(dependencies),
        "workerExit": worker.returncode,
        "workerResponse": reply,
        "workerError": worker.stderr.strip(),
        "workerReady": ready,
        "nativeBattleExecuted": False,
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"{identity['kernel']} {identity['machine']} · Android 14 · 已核验 {count} 个输入文件 · 动态链接器列出 {len(dependencies)} 条依赖"
    )
    print(
        f"桥 {identity['bridgeBuild']} · 本地国际服 {source['apk_version_code']} · Worker {reply}"
    )
    print(REPORT)
    if not ready:
        print(worker.stderr.strip(), file=sys.stderr)
        return 20 if reply.get("status") == 20 else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
