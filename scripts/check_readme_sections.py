"""Check that every module README has the required sections (SPEC §4).

Usage: python scripts/check_readme_sections.py [modules_dir]
Exit code 1 and a list of problems if anything is missing.
"""
import re
import sys
from pathlib import Path

REQUIRED = ["The problem", "What is automated", "How to run", "Disclaimer"]


def missing_sections(text: str) -> list[str]:
    headings = {h.strip().lower() for h in re.findall(r"^#{1,3}\s+(.+)$", text, re.M)}
    return [s for s in REQUIRED if s.lower() not in headings]


def check(modules_dir: Path) -> list[str]:
    problems = []
    for folder in sorted(p for p in modules_dir.iterdir() if p.is_dir() and p.name[:1] == "m"
                         and p.name[1:3].isdigit()):
        readme = folder / "README.md"
        if not readme.exists():
            problems.append(f"{folder.name}: README.md missing")
            continue
        problems += [f"{folder.name}: section '{s}' missing"
                     for s in missing_sections(readme.read_text(encoding="utf-8"))]
    return problems


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "modules"
    found = check(root)
    print("\n".join(found) if found else "README sections OK")
    sys.exit(1 if found else 0)
