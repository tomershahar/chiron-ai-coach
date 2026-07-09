from pathlib import Path

from chiron.render import render_html, write_digest
from tests.test_render import basic_data


def test_html_is_self_contained() -> None:
    html = render_html(basic_data())
    assert "<style>" in html  # inline CSS only
    for marker in ("http://", "https://", "<script", "@import"):
        assert marker not in html, f"external/active content found: {marker}"


def test_html_carries_the_same_digest_content() -> None:
    html = render_html(basic_data())
    assert "Chiron Weekly Digest" in html
    assert "You accept changes without seeing them work." in html
    assert "2 of 4 sessions" in html
    assert "chiron commit weak-validation" in html


def test_html_escapes_session_content() -> None:
    data = basic_data()
    assert data.top is not None
    data.top.examples[0].snippet = "<script>alert('xss from a prompt')</script>"
    html = render_html(data)
    assert "<script>" not in html


def test_write_digest_emits_both_formats(tmp_path: Path) -> None:
    paths = write_digest(basic_data(), tmp_path, ["md", "html"])
    assert [p.suffix for p in paths] == [".md", ".html"]
    assert paths[1].read_text().strip().startswith("<")
