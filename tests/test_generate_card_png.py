from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from generate_card_png import quote_candidates, static_svg
from profile_quotes import HISTORY_SEPARATOR


class CardPngTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.history = Path(directory.name) / "history.txt"
        self.current = Path(directory.name) / "quotes.txt"

    def test_candidates_include_older_entries_without_separators_or_duplicates(self):
        first = '## QUOTE 1\n"First line\nsecond line."\n--- A'
        second = "## QUOTE 1\nOlder quote.\n--- B"
        self.history.write_text(HISTORY_SEPARATOR.join([first, second, second]), encoding="utf-8")
        self.assertEqual(quote_candidates(self.history, self.current),
                         ["First line second line.\n——— A", "Older quote.\n——— B"])

    def test_empty_archive_falls_back_to_current_quotes(self):
        self.history.write_text("## QUOTE 1\n--- Author only", encoding="utf-8")
        self.current.write_text("[QUOTE 1]\nFallback quote.", encoding="utf-8")
        self.assertEqual(quote_candidates(self.history, self.current), ["Fallback quote."])

    def test_no_quote_in_either_file_is_an_error(self):
        self.current.write_text("[QUOTE 1]\n# No quote", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "No quotes found"):
            quote_candidates(self.history, self.current)

    def test_static_svg_replaces_quotes_and_resolves_animations(self):
        source = """<svg xmlns="http://www.w3.org/2000/svg">
          <g opacity="0" transform="translate(0,14)">
            <animate attributeName="opacity" values="0;1" fill="freeze"/>
            <animateTransform attributeName="transform" type="translate" values="0 14;0 0" fill="freeze"/>
            <g id="dailyQuoteBody"><text>Old quote<animate attributeName="opacity"/></text></g>
            <text opacity="1">Cursor<animate attributeName="opacity" repeatCount="indefinite"/></text>
          </g>
        </svg>"""
        svg = static_svg(source, "New & different\n——— Author")
        group = svg.find("{*}g")
        self.assertEqual((group.get("opacity"), group.get("transform")), ("1", "translate(0 0)"))
        self.assertEqual(group.find("{*}text").get("opacity"), "1")
        self.assertEqual([node.text for node in group.find("{*}g")], ["New & different", "——— Author"])
        self.assertIsNone(svg.find(".//{*}animate"))
        self.assertIsNone(svg.find(".//{*}animateTransform"))

    def test_svg_without_quote_area_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "missing the daily quote area"):
            static_svg('<svg xmlns="http://www.w3.org/2000/svg"/>', "Quote")
