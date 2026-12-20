"""Rebuild this edition in a separate directory. No checkout or network is needed."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BOOK_DOCS = ("GUIDE.md", "LABS.md", "PRACTICE.md", "README.md")
ALLOWED = {
    "figures": {".svg"},
    "chapters": {".md"},
    "evidence": {".json", ".csv", ".txt"},
    "labs": {".py", ".mjs"},
    "publishing": {".py", ".js", ".css", ".txt", ".md"},
}
PIN = re.compile(
    r"\[([^\]\n]+)\]\(https://github\.com/([^/]+/[^/]+)/blob/"
    r"([0-9a-f]{40})/([^\n#]+)#L(\d+)(?:-L(\d+))?\)"
)


def prepare(out: Path) -> None:
    out.mkdir()
    for name in BOOK_DOCS:
        shutil.copy2(ROOT / name, out / name)
    for folder, types in ALLOWED.items():
        (out / folder).mkdir()
        for f in sorted((ROOT / folder).iterdir()):
            if f.name.startswith(".") or f.is_symlink():
                continue
            if f.is_file() and f.suffix in types:
                shutil.copy2(f, out / folder / f.name)


def index_sources(out: Path) -> None:
    revs = json.loads((out / "evidence/revisions.json").read_text(encoding="utf-8"))
    pins = dict(revs.values())
    chapters = sorted((out / "chapters").glob("*.md"))
    if [p.name[:3] for p in chapters] != [f"{i:02}-" for i in range(1, 20)]:
        raise ValueError("Expected one file each for chapters 01 through 19.")
    entries = []
    for doc in chapters + [out / f for f in BOOK_DOCS]:
        body = doc.read_text(encoding="utf-8")
        links = list(PIN.finditer(body))
        if len(links) != len(re.findall(r"\]\(https://github\.com/[^/]+/[^/]+/blob/", body)):
            raise ValueError(f"Missing version or line anchor in {doc.name}")
        for match in links:
            label, repo, rev, path, a, b = match.groups()
            if pins.get(repo) != rev or not 1 <= int(a) <= int(b or a):
                raise ValueError(f"Invalid version or range in {doc.name}: {label}")
            url = match[0].split("](", 1)[1][:-1]
            entries.append((doc.relative_to(out).as_posix(), label, repo, path, f"{a}–{b or a}", url))
    with (out / "evidence/sources.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["篇目", "锚点", "仓库", "路径", "行号", "链接"])
        writer.writerows(entries)
    print(f"Indexed {len(entries)} source links.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="A new directory")
    parser.add_argument("--pdf", action="store_true", help="Also print the linked A4 edition")
    args = parser.parse_args()
    dst = args.output.expanduser().resolve()
    if dst.exists() or dst.is_relative_to(ROOT):
        parser.error("Choose a new directory outside the book folder.")
    with TemporaryDirectory(prefix="harness-book-") as tmp:
        out = Path(tmp) / "book"
        prepare(out)
        index_sources(out)
        readme = out / "README.md"
        text = readme.read_text(encoding="utf-8")
        ref = "[打印版 PDF](Agent-Harness.pdf)"
        if args.pdf:
            text = text.replace("打印版即本附件所在的 PDF", ref)
            if ref not in text:
                text = text.replace("[打开离线阅读版](index.html)", "[打开离线阅读版](index.html) · " + ref)
        else:
            text = text.replace(ref + " · ", "").replace("打印版即本附件所在的 PDF · ", "")
        readme.write_text(text, encoding="utf-8")
        env = dict(os.environ, OUT=str(out), B=str(Path(tmp) / "printing"), PYTHONDONTWRITEBYTECODE="1")
        programs = ["build_reader.py"]
        if args.pdf:
            programs.append("book.py")
        for name in programs:
            subprocess.run([sys.executable, "-B", str(HERE / name)], check=True, env=env)
        shutil.copytree(out, dst)
    print("Created", dst)


if __name__ == "__main__":
    main()
