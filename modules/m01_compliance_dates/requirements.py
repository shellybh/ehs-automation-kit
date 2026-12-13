"""Requirements for m01, read from requirements.csv (the integer rows of the verified matrix)."""
import csv
from pathlib import Path

from common.schemas import Requirement

PATH = Path(__file__).with_name("requirements.csv")


def load_requirements() -> list[Requirement]:
    with PATH.open(encoding="utf-8", newline="") as f:
        return [Requirement(**row) for row in csv.DictReader(f)]
