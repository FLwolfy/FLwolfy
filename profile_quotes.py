from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import re
import subprocess

QUOTE_HEADER = re.compile(r"(?:\[QUOTE (\d+)\]|## QUOTE (\d+))", re.IGNORECASE)
COMMENT = re.compile(r"^#+(?:\s|$)")
HISTORY_BORDER = "#" * 48
HISTORY_SEPARATOR = "\n------------------------------------------------\n"
HISTORY_DATE = re.compile(r"^(##### \[)\d{2}/\d{2}/\d{2}(\] LATEST QUOTES UPDATE TIME #####)$", re.MULTILINE)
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


def quote_commit_time(path: Path, fallback: datetime | None = None) -> datetime:
    try:
        result = subprocess.run(
            ["git", "-C", str(path.parent), "log", "-1", "--format=%cI", "--", path.name],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0 and result.stdout.strip():
            return datetime.fromisoformat(result.stdout.strip().replace("Z", "+00:00")).astimezone(TAIPEI)
    except (OSError, ValueError):
        pass
    return (fallback or datetime.now(TAIPEI)).astimezone(TAIPEI)


def format_history_entry(source: str, date: str) -> str:
    lines = []
    for line in source.splitlines():
        header = QUOTE_HEADER.fullmatch(line.strip())
        if header:
            lines.append(f"## QUOTE {header[1] or header[2]}")
        elif lines and not COMMENT.match(line.strip()):
            lines.append(line)

    body = "\n".join(lines).strip()
    return f"{HISTORY_BORDER}\n##### [{date}] LATEST QUOTES UPDATE TIME #####\n{HISTORY_BORDER}\n\n{body}\n{HISTORY_BORDER}"


def archive_quotes(quotes_path: Path, history_path: Path, committed_at: datetime) -> bool:
    source = quotes_path.read_text(encoding="utf-8").strip()
    quotes = parse_quotes(source)
    if not quotes:
        return False

    date = committed_at.astimezone(TAIPEI).strftime("%m/%d/%y")
    history = history_path.read_text(encoding="utf-8") if history_path.exists() else ""
    latest, separator, older = history.partition(HISTORY_SEPARATOR)
    if quotes == parse_quotes(latest):
        updated = HISTORY_DATE.sub(lambda match: f"{match[1]}{date}{match[2]}", latest, count=1)
        if updated == latest:
            return False
        history_path.write_text(updated + separator + older, encoding="utf-8")
        return True

    snapshot = format_history_entry(source, date)
    if history.strip():
        snapshot += f"\n{HISTORY_SEPARATOR}\n{history.strip()}"
    history_path.write_text(snapshot + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    quote_dir = Path(__file__).resolve().parent / "quote"
    quotes_path = quote_dir / "quotes.txt"
    updated = archive_quotes(quotes_path, quote_dir / "history.txt", quote_commit_time(quotes_path))
    print("Updated daily quote history." if updated else "Daily quote history is current.")
