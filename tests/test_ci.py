import importlib.util
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "check_readme_sections", ROOT / "scripts" / "check_readme_sections.py")
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)

GOOD = """# m99
## The problem
x
## What is automated
x
## How to run
x
## Disclaimer
Support tool for the safety officer, not a substitute for a professional decision.
"""


def test_good_readme_passes():
    assert checker.missing_sections(GOOD) == []


def test_missing_sections_are_named():
    assert checker.missing_sections(GOOD.replace("## How to run", "## Usage")) == ["How to run"]


def test_check_dir_flags_module_without_readme(tmp_path):
    (tmp_path / "m99_x").mkdir()
    assert checker.check(tmp_path) == ["m99_x: README.md missing"]
    (tmp_path / "m99_x" / "README.md").write_text(GOOD)
    assert checker.check(tmp_path) == []


def test_script_exit_code(tmp_path):
    (tmp_path / "m99_x").mkdir()
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_readme_sections.py"),
                        str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 1 and "README.md missing" in r.stdout


def test_workflow_yaml_is_valid_and_has_three_jobs():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())
    assert {"gitleaks", "tests"} <= set(wf["jobs"])
    steps = " ".join(str(s) for s in wf["jobs"]["tests"]["steps"])
    assert "3.12" in steps and "pytest" in steps and "check_readme_sections" in steps
    assert "gitleaks" in str(wf["jobs"]["gitleaks"])
