import ganymede_flow
import pytest

from ganymede_review.cli import PACK
from ganymede_review.pack.tools import repo as tools


def test_the_flows_check_and_their_tests_pass():
    with ganymede_flow.load(PACK, journal=":memory:") as app:
        assert all(not any(d.is_error for d in ds) for ds in app.check().values())
        results = app.test()
    assert results and all(r.passed for r in results), [r.message for r in results if not r.passed]


def test_the_worst_case_is_bounded():
    with ganymede_flow.load(PACK, journal=":memory:") as app:
        assert app.estimate("review")["calls"] <= 90


def test_read_stays_inside_the_repository(tmp_path):
    (tmp_path / "a.md").write_text("hi", encoding="utf-8")
    assert tools.read(str(tmp_path), "a.md") == "hi"
    with pytest.raises(ValueError, match="outside"):
        tools.read(str(tmp_path), "../secret.txt")
