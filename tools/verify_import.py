"""Check imported files, their provenance, the EC01 lock and local Markdown targets."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "design-baseline" / "hardware-v1"
BASELINE_SOURCES = BASELINE / "sources.md"
HISTORICAL_REFERENCES = {
    "../../SolarSweeper_Codex_Design_Audit_and_Forward_Plan.md",
    "../../Copy of Captone Report - Mech.docx.pdf",
    "../../TechnicalReport_CPG77.pdf",
    "../../audits/2026-10-31/README.md",
}
LINK = re.compile(r"\]\((<[^>]+>|[^)\s]+)\)")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_sha(path, expected):
    if sha256(path) != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")


def check_links():
    count = 0
    for folder in (ROOT, ROOT / "docs", ROOT / "simulation", BASELINE):
        paths = folder.glob("*.md") if folder == ROOT else folder.rglob("*.md")
        for path in paths:
            for link in LINK.findall(path.read_text(encoding="utf-8-sig")):
                url = urlsplit(link.strip("<>"))
                target = unquote(url.path)
                if url.scheme or url.netloc or not target:
                    continue
                if path == BASELINE_SOURCES and target in HISTORICAL_REFERENCES:
                    continue
                if not (path.parent / target).exists():
                    raise ValueError(f"Broken local link in {path.relative_to(ROOT)}: {target}")
                count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", type=Path, help="Compare the imported original workspace files as well")
    args = parser.parse_args()

    package = json.loads((BASELINE / "verification/package-sha256.json").read_text(encoding="utf-8"))
    for name, expected in package.items():
        check_sha(BASELINE / name, expected)

    manifest = json.loads((ROOT / "docs/import-manifest.json").read_text(encoding="utf-8"))
    transforms = {item["standalone_path"]: item for item in manifest["standalone_transformations"]}
    for name, expected in manifest["source_sha256"].items():
        if args.original:
            check_sha(args.original / name, expected)
        if Path(name).name == "http_samples.json":
            archive = ROOT / (name + ".gz")
            check_sha(archive, transforms[name + ".gz"]["standalone_sha256"])
            with gzip.open(archive, "rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"Decompressed capture differs from the original: {archive}")
        else:
            copy_sha = transforms.get(name, {}).get("standalone_sha256", expected)
            check_sha(ROOT / name, copy_sha)

    links = check_links()
    print(f"Verified {len(package)} locked EC01 files, {len(manifest['source_sha256'])} imported files and {links} local links.")
    if args.original:
        print("Original Capstone inputs match the pre-import hashes.")


if __name__ == "__main__":
    main()
