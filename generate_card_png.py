from pathlib import Path
from random import choice
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
import re
import shutil
import struct
import subprocess

from profile_quotes import HISTORY_SEPARATOR, parse_quotes


ROOT = Path(__file__).resolve().parent
SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)


def quote_candidates(history_path: Path, current_path: Path) -> list[str]:
    history = history_path.read_text(encoding="utf-8") if history_path.exists() else ""
    quotes = [quote for entry in history.split(HISTORY_SEPARATOR) for quote in parse_quotes(entry)]
    candidates = list(dict.fromkeys(quote for quote in quotes if not quote.startswith("——— ")))
    if not candidates:
        candidates = [
            quote for quote in parse_quotes(current_path.read_text(encoding="utf-8"))
            if not quote.startswith("——— ")
        ]
    if not candidates:
        raise ValueError("No quotes found in the archive or current quotes.")
    return candidates


def static_svg(source: str, quote: str) -> ET.Element:
    root = ET.fromstring(source)
    body = root.find(".//{*}g[@id='dailyQuoteBody']")
    if body is None:
        raise ValueError("SVG is missing the daily quote area.")
    body[:] = []
    text, _, author = quote.partition("\n")
    for role, value in (("quote", text), ("author", author)):
        if value:
            ET.SubElement(body, f"{{{SVG}}}text", {"data-role": role}).text = value

    for parent in root.iter():
        for node in list(parent):
            if node.tag not in (f"{{{SVG}}}animate", f"{{{SVG}}}animateTransform"):
                continue
            if node.get("fill") == "freeze":
                value = (node.get("values") or node.get("to", "")).split(";")[-1]
                transform = node.get("type")
                parent.set(node.attrib["attributeName"], f"{transform}({value})" if transform else value)
            parent.remove(node)

    styles = "\n".join(node.text or "" for node in root.iter(f"{{{SVG}}}style"))
    rank = re.search(r"@keyframes rankAnimation\s*\{.*?\bto\s*\{\s*stroke-dashoffset:\s*([\d.]+)", styles, re.S)
    style = ET.SubElement(root, f"{{{SVG}}}style")
    style.text = "* { animation: none !important; transition: none !important; } #statsCards .stagger { opacity: 1; }"
    if rank:
        style.text += f" #statsCards .rank-circle {{ stroke-dashoffset: {rank[1]}; }}"
    return root


FIT_QUOTE = r"""
const body = document.querySelector('#dailyQuoteBody');
const [x, y, width, height] = ['x', 'y', 'width', 'height'].map(k => Number(body.dataset[k]));
const rows = [...body.children].map(node => [node, node.textContent, node.dataset.role === 'author']);
function wrap(node, text) {
    const lines = [];
    let line = '';
    for (const word of text.split(/\s+/)) {
        node.textContent = line ? line + ' ' + word : word;
        if (node.getComputedTextLength() <= width) {
            line = node.textContent;
            continue;
        }
        if (line) lines.push(line);
        line = '';
        for (const ch of word) {
            node.textContent = line + ch;
            if (line && node.getComputedTextLength() > width) {
                lines.push(line);
                line = '';
            }
            line += ch;
        }
    }
    if (line) lines.push(line);
    return lines;
}
for (let size = 20; size >= 1; size--) {
    const lines = rows.flatMap(([node, text, right]) => {
        node.setAttribute('font-size', right ? size * .84 : size);
        return wrap(node, text).map(line => [node, line, right]);
    });
    const step = size * 1.25;
    if (lines.length * step > height) continue;
    body.replaceChildren(...lines.map(([node, line, right], index) => {
        const row = node.cloneNode(false);
        row.textContent = line;
        row.setAttribute('x', right ? x + width : x);
        row.setAttribute('y', y + size + index * step);
        if (right) row.setAttribute('text-anchor', 'end');
        return row;
    }));
    break;
}
"""


def generate_png() -> None:
    chrome = next((path for name in ("google-chrome", "chromium", "chromium-browser")
                   if (path := shutil.which(name))), None)
    if chrome is None:
        raise RuntimeError("Install Google Chrome or Chromium to render card.png.")
    quotes = quote_candidates(ROOT / "quote/history.txt", ROOT / "quote/quotes.txt")
    svg = static_svg((ROOT / "card-light.svg").read_text(encoding="utf-8"), choice(quotes))
    width, height = (int(svg.attrib[key]) for key in ("width", "height"))
    html = (
        '<!doctype html><meta charset="utf-8">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; '
        'style-src \'unsafe-inline\'; script-src \'unsafe-inline\'">'
        '<style>html,body{margin:0;overflow:hidden}body>svg{display:block}</style>'
        + ET.tostring(svg, encoding="unicode")
        + f"<script>{FIT_QUOTE}</script>"
    )
    with TemporaryDirectory() as directory:
        temp = Path(directory)
        page = temp / "card.html"
        page.write_text(html, encoding="utf-8")
        screenshot = temp / "card.png"
        subprocess.run(
            [chrome, "--headless", "--disable-background-networking", "--no-first-run",
             f"--user-data-dir={temp / 'chrome'}", "--force-device-scale-factor=2",
             "--default-background-color=00000000", f"--window-size={width},{height}",
             f"--screenshot={screenshot}", page.as_uri()],
            check=True, timeout=60,
        )
        png = screenshot.read_bytes()
    if (png[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            or struct.unpack(">II", png[16:24]) != (width * 2, height * 2)):
        raise ValueError("Chrome did not render a PNG at the expected size.")
    (ROOT / "card.png").write_bytes(png)
    print(f"Generated card.png: {width * 2} × {height * 2}, {len(png):,} bytes")


if __name__ == "__main__":
    generate_png()
