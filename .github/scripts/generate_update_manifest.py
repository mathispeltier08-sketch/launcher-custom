import argparse
import json
import re
from pathlib import Path


VERSION_PATTERN = re.compile(r'^VERSION_LAUNCHER\s*=\s*"([^"]+)"$', re.MULTILINE)
CHECKSUM_FILES = {
    "windows": "windows.sha256",
    "linux": "linux.sha256",
    "macos_intel": "macos_intel.sha256",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hash-dir", type=Path, required=True)
    args = parser.parse_args()

    version_match = VERSION_PATTERN.search(Path("launcher.py").read_text(encoding="utf-8"))
    if not version_match:
        raise RuntimeError("VERSION_LAUNCHER is missing from launcher.py")

    manifest_path = Path("update.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["version"] = version_match.group(1)

    for platform, filename in CHECKSUM_FILES.items():
        checksum_path = args.hash_dir / filename
        checksum = checksum_path.read_text(encoding="utf-8").split()[0].lower()
        if not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise RuntimeError(f"Invalid SHA-256 checksum in {checksum_path}")
        manifest["downloads"][platform]["sha256"] = f"sha256:{checksum}"

    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
