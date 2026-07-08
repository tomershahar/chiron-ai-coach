"""~/.chironrc (TOML) loading. Missing or malformed file falls back to defaults — fail silent."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

RC_PATH = Path("~/.chironrc")


def _expand(p: str | Path) -> Path:
    return Path(p).expanduser()


@dataclass
class Config:
    history_root: Path = field(default_factory=lambda: _expand("~/.claude/projects"))
    db_path: Path = field(default_factory=lambda: _expand("~/.chiron/chiron.db"))
    output_dir: Path = field(default_factory=lambda: _expand("~/.chiron/digests"))
    formats: list[str] = field(default_factory=lambda: ["md", "html"])
    cadence: str = "weekly"  # hardcoded weekly in v0.1; the key exists for later


def load_config(rc_path: Path | None = None) -> Config:
    path = (rc_path or RC_PATH).expanduser()
    cfg = Config()
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return cfg
    for key in ("history_root", "db_path", "output_dir"):
        if key in raw:
            setattr(cfg, key, _expand(raw[key]))
    if isinstance(raw.get("formats"), list):
        cfg.formats = [str(f) for f in raw["formats"]]
    if isinstance(raw.get("cadence"), str):
        cfg.cadence = raw["cadence"]
    return cfg
