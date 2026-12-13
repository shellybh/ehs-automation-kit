"""requirements.csv must match the verified matrix (docs/m01_matrix_draft.md), row by row."""
import re

from common.config import ROOT
from modules.m01_compliance_dates.requirements import load_requirements

MATRIX = ROOT / "docs" / "m01_matrix_draft.md"
ROW_ID = re.compile(r"^[A-Z]{3}-\d{2}$")
# matrix columns: 0 id, 1 exposure_kind, 2 requirement, 3 kind, 4 frequency_months,
# 5 notes, 6 official source, 7 quote, 8 fetched, 9 verified
ID, EXPOSURE, KIND, FREQ, SOURCE, VERIFIED = 0, 1, 3, 4, 6, 9


def matrix_rows() -> dict[str, list[str]]:
    rows = {}
    for line in MATRIX.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if ROW_ID.match(cells[ID]):
            rows[cells[ID]] = cells
    return rows


def test_matrix_has_seven_rows_all_verified():
    rows = matrix_rows()
    assert len(rows) == 7
    assert all(cells[VERIFIED].startswith("yes") for cells in rows.values())


def test_requirements_are_exactly_the_integer_rows_of_the_matrix():
    integer_rows = {rid: c for rid, c in matrix_rows().items() if c[FREQ].isdigit()}
    reqs = {r.requirement_id: r for r in load_requirements()}
    assert set(reqs) == set(integer_rows) == {"NOI-01", "NOI-02", "GEN-01", "WAH-01", "FLK-01"}
    for rid, cells in integer_rows.items():
        r = reqs[rid]
        assert r.frequency_months == int(cells[FREQ]), rid
        assert r.exposure_kind == cells[EXPOSURE], rid
        assert r.kind == cells[KIND], rid
        assert r.source_url in cells[SOURCE], rid  # the URL comes from the matrix, not from memory
        assert r.verified is True, rid


def test_none_rows_create_no_requirement():
    rows = matrix_rows()
    none_ids = {rid for rid, c in rows.items() if c[FREQ] == "none"}
    assert none_ids == {"WAH-02", "FLK-02"}
    assert none_ids.isdisjoint({r.requirement_id for r in load_requirements()})
