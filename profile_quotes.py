from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import re

QUOTE_HEADER = re.compile(r"(?:\[QUOTE (\d+)\]|## QUOTE (\d+))", re.IGNORECASE)
COMMENT = re.compile(r"^#+(?:\s|$)")
HISTORY_BORDER = "#" * 48
HISTORY_SEPARATOR = "\n------------------------------------------------\n"
TAIPEI = ZoneInfo("Asia/Taipei")


def parse_quotes(text: str) -> list[str]:
    quotes: list[str] = []
    body: list[str] = []
    authors: list[str] = []
    in_quote = False

    def finish_quote():
        quote = "\n".join(part for part in (" ".join(body), " ".join(authors)) if part)
        if quote:
            quotes.append(quote)

    for line in text.splitlines():
        line = line.strip()
        if QUOTE_HEADER.fullmatch(line):
            finish_quote()
            body.clear()
            authors.clear()
            in_quote = True
        elif in_quote and line and not COMMENT.match(line):
            if line.startswith("---"):
                if author := line[3:].strip():
                    authors.append(f"——— {author}")
            elif body_line := line.strip('"').strip():
                body.append(body_line)

    finish_quote()
    return quotes


def load_quotes(path: Path) -> list[str]:
    return parse_quotes(path.read_text(encoding="utf-8")) or ["No quotes found."]


def format_history_entry(source: str, archived_at: datetime) -> str:
    lines = []
    for line in source.splitlines():
        header = QUOTE_HEADER.fullmatch(line.strip())
        if header:
            lines.append(f"## QUOTE {header[1] or header[2]}")
        elif lines and not COMMENT.match(line.strip()):
            lines.append(line)

    body = "\n".join(lines).strip()
    date = archived_at.astimezone(TAIPEI).strftime("%m/%d/%y")
    return f"{HISTORY_BORDER}\n##### [{date}] LATEST QUOTES UPDATE TIME #####\n{HISTORY_BORDER}\n\n{body}\n{HISTORY_BORDER}"


def archive_quotes(quotes_path: Path, history_path: Path, archived_at: datetime) -> bool:
    source = quotes_path.read_text(encoding="utf-8").strip()
    quotes = parse_quotes(source)
    if not quotes:
        return False

    history = history_path.read_text(encoding="utf-8").strip() if history_path.exists() else ""
    latest = history.split(HISTORY_SEPARATOR, 1)[0]
    if quotes == parse_quotes(latest):
        return False

    snapshot = format_history_entry(source, archived_at)
    if history:
        snapshot += f"\n{HISTORY_SEPARATOR}\n{history}"
    history_path.write_text(snapshot + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    quote_dir = Path(__file__).resolve().parent / "quote"
    archived = archive_quotes(quote_dir / "quotes.txt", quote_dir / "history.txt", datetime.now(TAIPEI))
    print("Archived daily quotes." if archived else "No new daily quote content to archive.")
