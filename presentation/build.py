"""Build the deck into standalone HTML files: python3 build.py  ->  site/

Every stylesheet, script and font is inlined, so site/index.html opens straight from
disk with no server, and the same folder is what GitHub Pages serves.
"""

import base64
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "site"
PAGES = ["index.html", "presenter.html"]


def inline_fonts(css: str, css_dir: Path) -> str:
    def repl(m: re.Match) -> str:
        font = (css_dir / m.group(1)).resolve()
        data = base64.b64encode(font.read_bytes()).decode("ascii")
        return f'url("data:font/ttf;base64,{data}")'

    return re.sub(r'url\("([^"]+\.ttf)"\)', repl, css)


def build_page(name: str) -> str:
    html = (HERE / name).read_text(encoding="utf-8")

    def css(m: re.Match) -> str:
        path = HERE / m.group(1)
        return f"<style>\n{inline_fonts(path.read_text(encoding='utf-8'), path.parent)}\n</style>"

    def js(m: re.Match) -> str:
        code = (HERE / m.group(1)).read_text(encoding="utf-8").replace("</script", "<\\/script")
        return f"<script>\n{code}\n</script>"

    html = re.sub(r'<link rel="stylesheet" href="([^"]+)">', css, html)
    html = re.sub(r'<script src="([^"]+)"></script>', js, html)
    leftover = re.findall(r'(?:href|src)="(?!#|https?:|data:)([^"]+\.(?:css|js))"', html)
    if leftover:
        raise SystemExit(f"{name}: not inlined: {leftover}")
    return html


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name in PAGES:
        (OUT / name).write_text(build_page(name), encoding="utf-8")
        print(f"site/{name}: {(OUT / name).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
