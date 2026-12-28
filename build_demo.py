"""Builds the online demo in docs/, ready for GitHub Pages. Run: python build_demo.py"""
import json
import shutil
from pathlib import Path

from cases import THEMES, generate_case, load_first_case

HERE = Path(__file__).parent
DOCS = HERE / "docs"


def main():
    DOCS.mkdir(exist_ok=True)
    cases, seen, seed = [load_first_case()], set(), 0
    while len(seen) < len(THEMES):  # one case per built-in setting
        case, _ = generate_case(seed)
        if case["title"] not in seen:
            seen.add(case["title"])
            cases.append(case)
        seed += 1
    for case in cases:
        case.pop("clue_ids")
        for d in case["documents"]:
            d.pop("facts", None)
            d.setdefault("events", [])
    (DOCS / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    for name in ("style.css", "art.js", "game.js", "engine.js"):
        shutil.copy(HERE / "static" / name, DOCS / name)
    shutil.copytree(HERE / "static" / "fonts", DOCS / "fonts", dirs_exist_ok=True)
    page = (HERE / "static" / "index.html").read_text(encoding="utf-8")
    (DOCS / "index.html").write_text(page.replace('<script src="game.js">', '<script src="engine.js"></script>\n<script src="game.js">'), encoding="utf-8")
    (DOCS / ".nojekyll").touch()
    print(f"Built docs/ with {len(cases)} cases.")


if __name__ == "__main__":
    main()
