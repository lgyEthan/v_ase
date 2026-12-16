"""Regression for the simplified scientific analysis interface."""
from pathlib import Path

def test_msd_inspector_has_one_opt_in_fit():
    static = Path(__file__).resolve().parents[1] / "v_ase/static"
    page = (static / "index.html").read_text()
    assert page.count('id="msd-enable-fit"') == 1
    for retired in ("msd-drift", "msd-model", "msd-site"):
        assert retired not in page
