"""Launch the shared offline viewer from the macOS application bundle."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/village-viewer"))
import offline_host

if __name__ == "__main__":
    offline_host.main()
