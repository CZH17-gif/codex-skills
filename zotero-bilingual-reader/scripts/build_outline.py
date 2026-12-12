"""Build a machine-local Zotero XPI using the Python that runs this script."""
import argparse
import json
import sys
import zipfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--online-headings", action="store_true",
                        help="Allow Google translation of unresolved section titles")
    args = parser.parse_args()
    try:
        import fitz
        import requests
        assert hasattr(fitz, "TEXTFLAGS_DICT") and callable(fitz.open)
    except (ImportError, AssertionError) as exc:
        raise SystemExit("This interpreter requires PyMuPDF and requests.") from exc

    assets = Path(__file__).resolve().parents[1] / "assets"
    target = args.output.resolve()
    if target.suffix.lower() != ".xpi":
        parser.error("Expected an output path ending in .xpi")
    source = (assets / "bootstrap.js").read_text(encoding="utf-8")
    source = source.replace("__PYTHON_PATH__", json.dumps(sys.executable))
    source = source.replace("__ONLINE_HEADINGS__", json.dumps(args.online_headings))
    source = source.replace("__WORKER_SOURCE__", json.dumps(
        (assets / "outline.py").read_text(encoding="utf-8"), ensure_ascii=True))
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(assets / "manifest.json", "manifest.json")
        archive.writestr("bootstrap.js", source)
    print(target)


if __name__ == "__main__":
    main()
