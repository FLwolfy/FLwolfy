from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import os
import subprocess

from profile_quotes import HISTORY_SEPARATOR, archive_quotes, load_quotes, parse_quotes, quote_commit_time


class QuoteTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / "quotes.txt"
        self.history = Path(directory.name) / "history.txt"
        self.timestamp = datetime(2026, 12, 27, 19, tzinfo=timezone.utc)

    def test_new_and_legacy_headers_comments_and_multiline_quote(self):
        source = (
            '# Instructions\n[QUOTE 1]\n"First line\nsecond line."\n'
            '# A comment\n#hashtag\n--- Author\n\n## QUOTE 2\n"Second quote."\n'
        )
        self.assertEqual(parse_quotes(source), ["First line second line. #hashtag\n——— Author", "Second quote."])

    def test_archive_deduplicates_format_only_changes_and_dates_new_content(self):
        old = "##### [12/28/26] LATEST QUOTES UPDATE TIME #####\n\n## QUOTE 1\nOld quote.\n--- Author\n"
        self.history.write_text(old, encoding="utf-8")
        self.source.write_text('[QUOTE 1]\n"Old quote."\n--- Author\n', encoding="utf-8")
        self.assertFalse(archive_quotes(self.source, self.history, self.timestamp))
        self.assertEqual(self.history.read_text(encoding="utf-8"), old)

        updated = '# Instructions\n\n[QUOTE 1]\n"New quote."\n# A comment\n--- Author\n'
        self.source.write_text(updated, encoding="utf-8")
        self.assertTrue(archive_quotes(self.source, self.history, self.timestamp))
        latest, older = self.history.read_text(encoding="utf-8").split(HISTORY_SEPARATOR, 1)
        self.assertEqual(
            latest.strip(),
            '################################################\n'
            '##### [12/28/26] LATEST QUOTES UPDATE TIME #####\n'
            '################################################\n\n'
            '## QUOTE 1\n"New quote."\n--- Author\n'
            '################################################',
        )
        self.assertEqual(older.strip(), old.strip())
        self.assertFalse(archive_quotes(self.source, self.history, self.timestamp))
        self.assertEqual(self.source.read_text(encoding="utf-8"), updated)

    def test_only_latest_date_changes_if_quote_content_is_unchanged(self):
        latest = "##### [12/27/26] LATEST QUOTES UPDATE TIME #####\n\n## QUOTE 1\nSame quote.\n"
        older = "\n##### [12/26/26] LATEST QUOTES UPDATE TIME #####\n\n## QUOTE 1\nOlder quote.\n"
        history = latest + HISTORY_SEPARATOR + older
        self.history.write_text(history, encoding="utf-8")
        self.source.write_text("[QUOTE 1]\nSame quote.\n", encoding="utf-8")
        self.assertTrue(archive_quotes(self.source, self.history, self.timestamp))
        self.assertEqual(self.history.read_text(encoding="utf-8"), history.replace("[12/27/26]", "[12/28/26]", 1))
        self.assertFalse(archive_quotes(self.source, self.history, self.timestamp))

    def test_commit_time_uses_quotes_commit_not_head_or_author_time(self):
        command = ["git", "-C", str(self.source.parent), "-c", "user.name=Quote Test",
                   "-c", "user.email=quote-test@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run([*command, "init", "-q"], check=True)
        self.source.write_text("[QUOTE 1]\nQuote.\n", encoding="utf-8")
        subprocess.run([*command, "add", "--", self.source.name], check=True)
        env = dict(os.environ, GIT_AUTHOR_DATE="2026-12-26T08:00:00+00:00",
                   GIT_COMMITTER_DATE=self.timestamp.isoformat())
        subprocess.run([*command, "commit", "-qm", "Change quotes"], check=True, env=env)
        env["GIT_COMMITTER_DATE"] = "2026-12-29T00:00:00+00:00"
        subprocess.run([*command, "commit", "-qm", "Unrelated commit", "--allow-empty"], check=True, env=env)
        self.assertEqual(quote_commit_time(self.source).strftime("%m/%d/%y %z"), "12/28/26 +0800")

    def test_commit_time_falls_back_without_git_history(self):
        fallback = quote_commit_time(self.source, self.timestamp)
        self.assertEqual(fallback.strftime("%m/%d/%y %z"), "12/28/26 +0800")

    def test_commit_time_accepts_utc_z_suffix(self):
        result = subprocess.CompletedProcess([], 0, stdout="2026-12-27T19:00:00Z\n")
        with patch("profile_quotes.subprocess.run", return_value=result):
            self.assertEqual(quote_commit_time(self.source).strftime("%m/%d/%y %z"), "12/28/26 +0800")

    def test_empty_quotes_do_not_create_history(self):
        self.source.write_text("# A comment\n[QUOTE 1]\n---\n", encoding="utf-8")
        self.assertEqual(load_quotes(self.source), ["No quotes found."])
        self.assertFalse(archive_quotes(self.source, self.history, self.timestamp))
        self.assertFalse(self.history.exists())

    def test_missing_quotes_raise_without_writing_history(self):
        with self.assertRaises(FileNotFoundError):
            archive_quotes(self.source, self.history, self.timestamp)
        self.assertFalse(self.history.exists())
