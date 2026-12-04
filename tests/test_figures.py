"""The README figures draw from the build outputs and come out the same each time."""
import hashlib

import pytest

from brqa import figures
from brqa.config import PROCESSED

pytestmark = pytest.mark.skipif(not (PROCESSED / "records_qa.gpkg").exists(), reason="run the build first")


def test_figures_written_in_both_themes(tmp_path, monkeypatch):
    monkeypatch.setattr(figures, "IMG", tmp_path)
    figures.main()
    names = sorted(p.name for p in tmp_path.glob("*.png"))
    assert names == ["precision_dark.png", "precision_light.png",
                     "taxa_per_square_dark.png", "taxa_per_square_light.png"]
    assert all((tmp_path / n).stat().st_size > 20_000 for n in names)


def test_figures_are_reproducible(tmp_path, monkeypatch):
    digests = []
    for run in ("a", "b"):
        out = tmp_path / run
        monkeypatch.setattr(figures, "IMG", out)
        figures.precision_chart("light")
        digests.append(hashlib.sha256((out / "precision_light.png").read_bytes()).hexdigest())
    assert digests[0] == digests[1]


def test_every_square_gets_a_class():
    assert [figures._class_of(v) for v in (0, 24, 25, 99, 100, 199, 200, 604)] == [0, 0, 1, 2, 3, 3, 4, 4]
