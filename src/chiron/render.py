"""Render DigestData to files. The file is the artifact; the terminal only points at it."""

from pathlib import Path

from jinja2 import Environment, PackageLoader

from chiron.digest import DigestData

_env = Environment(
    loader=PackageLoader("chiron", "templates"),
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
    # session content is untrusted text; escape it in HTML output only
    autoescape=lambda name: name is not None and ".html" in name,
)


def render_markdown(data: DigestData) -> str:
    return _env.get_template("digest.md.j2").render(data=data)


def render_html(data: DigestData) -> str:
    return _env.get_template("digest.html.j2").render(data=data)


def write_digest(data: DigestData, output_dir: Path, formats: list[str]) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = data.period_end.strftime("%Y-%m-%d")
    paths = []
    if "md" in formats:
        path = output_dir / f"digest-{stamp}.md"
        path.write_text(render_markdown(data), encoding="utf-8")
        paths.append(path)
    if "html" in formats:
        path = output_dir / f"digest-{stamp}.html"
        path.write_text(render_html(data), encoding="utf-8")
        paths.append(path)
    return paths
