from datetime import datetime
from pathlib import Path

from chiron.digest import DigestData, Example, TopPattern
from chiron.models import Pattern
from chiron.render import render_markdown, write_digest

GOLDEN = Path(__file__).parent / "golden"


def basic_data() -> DigestData:
    return DigestData(
        period_start=datetime(2026, 7, 1),
        period_end=datetime(2026, 7, 8),
        sessions_analyzed=4,
        top=TopPattern(
            pattern=Pattern.WEAK_VALIDATION,
            session_count=2,
            total_sessions=4,
            examples=[
                Example(
                    "demo: tweak b config",
                    "session modified files but ended with no test run or confirming read",
                ),
                Example(
                    "demo: tweak c config",
                    "session modified files but ended with no test run or confirming read",
                ),
            ],
            mode="local",
            experimental=False,
        ),
    )


def test_markdown_matches_golden() -> None:
    assert render_markdown(basic_data()) == (GOLDEN / "digest_basic.md").read_text()


def test_empty_period_renders_no_findings_notice() -> None:
    data = DigestData(
        period_start=datetime(2026, 7, 1), period_end=datetime(2026, 7, 8), sessions_analyzed=0
    )
    out = render_markdown(data)
    assert "No friction patterns flagged" in out
    assert "chiron commit weak-validation" in out


def test_experimental_pattern_carries_warning() -> None:
    data = basic_data()
    assert data.top is not None
    data.top.pattern = Pattern.PREMATURE_IMPLEMENTATION
    data.top.experimental = True
    data.top.mode = "api"
    out = render_markdown(data)
    assert "Experimental pattern" in out
    assert "API-assisted" in out


def test_write_digest_creates_dated_md(tmp_path: Path) -> None:
    paths = write_digest(basic_data(), tmp_path / "digests", ["md"])
    assert [p.name for p in paths] == ["digest-2026-07-08.md"]
    assert paths[0].read_text().startswith("# Chiron Weekly Digest")
