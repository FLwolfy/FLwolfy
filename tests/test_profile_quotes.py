from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from profile_quotes import HISTORY_SEPARATOR, archive_quotes, load_quotes, parse_quotes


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
        old = "##### [12/27/26] LATEST QUOTES UPDATE TIME #####\n\n## QUOTE 1\nOld quote.\n--- Author\n"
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

    def test_empty_quotes_do_not_create_history(self):
        self.source.write_text("# A comment\n[QUOTE 1]\n---\n", encoding="utf-8")
        self.assertEqual(load_quotes(self.source), ["No quotes found."])
        self.assertFalse(archive_quotes(self.source, self.history, self.timestamp))
        self.assertFalse(self.history.exists())

    def test_missing_quotes_raise_without_writing_history(self):
        with self.assertRaises(FileNotFoundError):
            archive_quotes(self.source, self.history, self.timestamp)
        self.assertFalse(self.history.exists())
