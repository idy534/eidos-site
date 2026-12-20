"""Verify every source anchor for one or more local Git checkouts, without network I/O."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REVS = json.loads((ROOT / "evidence/revisions.json").read_text())
SOURCES = ROOT / "evidence/sources.csv"


def verify(checkouts):
    counts = Counter()

    @lru_cache(maxsize=None)
    def lines(key, relative):
        if relative.startswith("/") or ".." in Path(relative).parts:
            raise ValueError(relative)
        revision = REVS[key][1]
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError("A pinned commit is required.")
        return subprocess.check_output(
            ["git", "--no-lazy-fetch", "-C", str(checkouts[key]), "show", revision + ":" + relative],
        ).decode().splitlines()

    with SOURCES.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source)
        next(rows)
        for doc, label, repo, path, positions, url in rows:
            (key,) = [key for key, value in REVS.items() if value[0] == repo]
            if key not in checkouts:
                continue
            a, b = map(int, positions.split("–"))
            fragment = f"#L{a}" + (f"-L{b}" if a != b else "")
            expected = f"https://github.com/{repo}/blob/{REVS[key][1]}/{path}{fragment}"
            content = lines(key, path)
            if (not 1 <= a <= b <= len(content) or expected != url
                    or url not in (ROOT / doc).read_text(encoding="utf-8")
                    or not content[a - 1].strip() or not content[b - 1].strip()):
                raise ValueError((doc, label, url))
            counts[repo] += 1
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key, (slug, _revision) in REVS.items():
        parser.add_argument("--" + key, help=f"Local checkout for {slug}", type=Path)
    repos = {key: path for key, path in vars(parser.parse_args()).items() if path is not None}
    if not repos:
        parser.error("Pass at least one local checkout, e.g. --E /path/to/Eidos")
    print(json.dumps(verify(repos), indent=2))
