from pathlib import Path

from chiron.config import Config, load_config


def test_defaults_when_rc_missing(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "nope.chironrc")
    assert cfg.history_root == Path("~/.claude/projects").expanduser()
    assert cfg.db_path == Path("~/.chiron/chiron.db").expanduser()
    assert cfg.output_dir == Path("~/.chiron/digests").expanduser()
    assert cfg.formats == ["md", "html"]
    assert cfg.cadence == "weekly"


def test_rc_overrides_and_expands_user(tmp_path: Path) -> None:
    rc = tmp_path / "rc.toml"
    rc.write_text('history_root = "~/custom/history"\nformats = ["md"]\n')
    cfg = load_config(rc)
    assert cfg.history_root == Path("~/custom/history").expanduser()
    assert cfg.formats == ["md"]
    assert cfg.cadence == "weekly"  # untouched default


def test_malformed_rc_falls_back_to_defaults(tmp_path: Path) -> None:
    rc = tmp_path / "rc.toml"
    rc.write_text("this is [not toml")
    cfg = load_config(rc)
    assert cfg == Config()
