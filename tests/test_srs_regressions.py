"""Regression tests for scheduler validation, persistence and calendar boundaries."""

import contextlib
import csv
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "study-session" / "scripts"))

import srs  # noqa: E402
from srs import Card, Deck, DeckError, review_card  # noqa: E402

TODAY = date(2026, 1, 10)


def card_data(**overrides):
    data = {"id": "c1", "front": "Q", "back": "A"}
    data.update(overrides)
    return data


def run_cli(*argv):
    stdout = io.StringIO()
    stderr = io.StringIO()

    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = srs.main(list(argv))

    return code, stdout.getvalue(), stderr.getvalue()


class SchedulingRegressionTests(unittest.TestCase):
    def test_review_at_calendar_limit_preserves_original_card(self):
        original = Card.from_dict(card_data())
        deck = Deck([original])

        with self.assertRaises(DeckError):
            deck.review(original.id, 4, date.max)

        self.assertIs(deck.get(original.id), original)
        self.assertEqual(original.reps, 0)
        self.assertIsNone(original.due)

    def test_review_can_land_exactly_on_last_supported_date(self):
        today = date.max - timedelta(days=1)
        updated = review_card(Card.from_dict(card_data()), 4, today)

        self.assertEqual(updated.due, date.max)
        self.assertEqual(updated.interval, 1)

    def test_long_interval_cannot_overflow_calendar(self):
        card = Card.from_dict(card_data(
            reps=2,
            interval=srs.MAX_INTERVAL_DAYS,
            due=TODAY.isoformat(),
        ))

        today = date.max - timedelta(days=srs.MAX_INTERVAL_DAYS - 1)

        with self.assertRaises(DeckError):
            review_card(card, 5, today)

        self.assertEqual(card.due, TODAY)

    def test_extreme_finite_ease_is_capped_before_multiplication(self):
        card = Card.from_dict(card_data(
            ease=sys.float_info.max,
            reps=2,
            interval=6,
            due=TODAY.isoformat(),
        ))

        updated = review_card(card, 4, TODAY)

        self.assertEqual(updated.interval, srs.MAX_INTERVAL_DAYS)
        self.assertEqual(
            updated.due,
            TODAY + timedelta(days=srs.MAX_INTERVAL_DAYS),
        )

    def test_large_whole_interval_does_not_require_float_conversion(self):
        huge = int(sys.float_info.max) * 2

        card = Card.from_dict(card_data(
            interval=huge,
            reps=2,
            due=TODAY.isoformat(),
        ))

        updated = review_card(card, 4, TODAY)

        self.assertEqual(card.interval, huge)
        self.assertEqual(updated.interval, srs.MAX_INTERVAL_DAYS)

    def test_unrepresentable_ease_raises_deck_error(self):
        huge = int(sys.float_info.max) * 2

        with self.assertRaisesRegex(DeckError, "ease"):
            Card.from_dict(card_data(ease=huge))

    def test_in_memory_ease_matches_serialized_ease(self):
        card = Card.from_dict(card_data())

        for quality in (5, 5, 5, 3, 4, 1, 5):
            card = review_card(card, quality, TODAY)
            restored = Card.from_dict(card.to_dict())

            self.assertEqual(restored, card)

    def test_review_does_not_share_mutable_tags(self):
        original = Card.from_dict(card_data(tags=["math"]))
        updated = review_card(original, 4, TODAY)

        updated.tags.append("reviewed")

        self.assertEqual(original.tags, ["math"])

    def test_statistics_categories_do_not_overlap(self):
        card = Card.from_dict(card_data(interval=srs.MATURE_INTERVAL_DAYS))
        stats = Deck([card]).stats(TODAY)

        self.assertEqual(stats["new"], 1)
        self.assertEqual(stats["learning"], 0)
        self.assertEqual(stats["mature"], 0)
        self.assertEqual(
            stats["new"] + stats["learning"] + stats["mature"],
            stats["total"],
        )

    def test_new_card_precedes_scheduled_minimum_date(self):
        deck = Deck([
            Card.from_dict(card_data(id="a", due=date.min.isoformat())),
            Card.from_dict(card_data(id="b")),
        ])

        self.assertEqual(
            [card.id for card in deck.due_cards(TODAY)],
            ["b", "a"],
        )


class ValidationRegressionTests(unittest.TestCase):
    def test_review_history_without_due_date_is_rejected(self):
        for field in ("reps", "lapses"):
            for include_null in (True, False):
                with self.subTest(field=field, include_null=include_null):
                    data = card_data(**{field: 1})

                    if include_null:
                        data["due"] = None

                    with self.assertRaisesRegex(DeckError, "due"):
                        Card.from_dict(data)

    def test_new_seed_with_null_due_is_valid(self):
        card = Card.from_dict(card_data(due=None))

        self.assertTrue(card.is_new)
        self.assertIsNone(card.due)

    def test_only_canonical_calendar_dates_are_accepted(self):
        compact = TODAY.isoformat().replace("-", "")
        iso_year, iso_week, iso_day = TODAY.isocalendar()
        week_date = f"{iso_year}-W{iso_week:02d}-{iso_day}"

        for invalid in (compact, week_date, "tomorrow", True, 1):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(DeckError, "YYYY-MM-DD"):
                    Card.from_dict(card_data(due=invalid))

    def test_nonfinite_numbers_are_rejected_for_every_numeric_field(self):
        for field in ("ease", "interval", "reps", "lapses"):
            for value in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(field=field, value=value):
                    with self.assertRaisesRegex(DeckError, field):
                        Card.from_dict(card_data(**{field: value}))

    def test_negative_counts_are_rejected(self):
        for field in ("interval", "reps", "lapses"):
            with self.subTest(field=field):
                with self.assertRaises(DeckError):
                    Card.from_dict(card_data(
                        due=TODAY.isoformat(),
                        **{field: -1},
                    ))

    def test_valid_whole_number_floats_remain_supported(self):
        card = Card.from_dict(card_data(
            interval=6.0,
            reps=2.0,
            lapses=0.0,
            due=TODAY.isoformat(),
        ))

        for value in (card.interval, card.reps, card.lapses):
            self.assertIsInstance(value, int)


class ForecastRegressionTests(unittest.TestCase):
    def test_nonpositive_or_noninteger_horizon_is_rejected(self):
        deck = Deck([
            Card.from_dict(card_data(
                due=(TODAY - timedelta(days=1)).isoformat(),
            )),
        ])

        for days in (0, -1, True, 1.5):
            with self.subTest(days=days):
                with self.assertRaises(DeckError):
                    deck.forecast(TODAY, days)

    def test_forecast_at_calendar_limit(self):
        deck = Deck([Card.from_dict(card_data())])

        self.assertEqual(deck.forecast(date.max, 1), [(date.max, 1)])

        with self.assertRaises(DeckError):
            deck.forecast(date.max, 2)

    def test_forecast_counts_overdue_and_new_cards_once(self):
        tomorrow = TODAY + timedelta(days=1)
        later = tomorrow + timedelta(days=1)

        deck = Deck([
            Card.from_dict(card_data(id="new")),
            Card.from_dict(card_data(
                id="past",
                due=(TODAY - timedelta(days=1)).isoformat(),
            )),
            Card.from_dict(card_data(id="today", due=TODAY.isoformat())),
            Card.from_dict(card_data(id="tomorrow", due=tomorrow.isoformat())),
            Card.from_dict(card_data(id="later", due=later.isoformat())),
        ])

        rows = deck.forecast(TODAY, 2)

        self.assertEqual(rows, [(TODAY, 3), (tomorrow, 1)])
        self.assertEqual(rows[0][1], deck.stats(TODAY)["due"])


class FileRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.directory = Path(self.temp.name)
        self.path = self.directory / "deck.json"
        self.seed = self.directory / "seed.json"

        Deck([Card.from_dict(card_data())]).save(str(self.path))

    def test_invalid_utf8_produces_a_clean_error(self):
        self.path.write_bytes(b"\xff")

        with self.assertRaisesRegex(DeckError, "UTF-8"):
            Deck.load(str(self.path))

        code, stdout, stderr = run_cli("check", str(self.path))

        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("UTF-8", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_invalid_seed_preserves_existing_deck(self):
        before = self.path.read_bytes()

        for malformed in (b"{bad json", b"\xff"):
            with self.subTest(malformed=malformed):
                self.seed.write_bytes(malformed)

                code, stdout, stderr = run_cli(
                    "import", str(self.path), str(self.seed),
                )

                self.assertEqual(code, 1)
                self.assertEqual(stdout, "")
                self.assertIn("error:", stderr)
                self.assertIn(str(self.seed), stderr)
                self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_history_is_reported_instead_of_crashing_due(self):
        self.path.write_text(
            json.dumps({"cards": [card_data(reps=1, due=None)]}),
            encoding="utf-8",
        )

        before = self.path.read_bytes()

        for command in ("check", "due", "stats"):
            with self.subTest(command=command):
                code, stdout, stderr = run_cli(command, str(self.path))

                self.assertEqual(code, 1)
                self.assertEqual(stdout, "")
                self.assertIn("due", stderr)
                self.assertNotIn("Traceback", stderr)
                self.assertEqual(self.path.read_bytes(), before)

    def test_calendar_error_does_not_save_review(self):
        before = self.path.read_bytes()

        code, stdout, stderr = run_cli(
            "review", str(self.path), "c1", "4",
            "--today", date.max.isoformat(),
        )

        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn(date.max.isoformat(), stderr)
        self.assertEqual(self.path.read_bytes(), before)

    def test_calendar_error_does_not_print_partial_forecast(self):
        code, stdout, stderr = run_cli(
            "forecast", str(self.path),
            "--today", date.max.isoformat(),
            "--days", "2",
        )

        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn(date.max.isoformat(), stderr)

    def test_import_validates_today_before_creating_deck(self):
        destination = self.directory / "new.json"

        code, stdout, stderr = run_cli(
            "import", str(destination), str(self.path),
            "--today", "tomorrow",
        )

        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("YYYY-MM-DD", stderr)
        self.assertFalse(destination.exists())

    def test_compact_today_is_rejected(self):
        compact = TODAY.isoformat().replace("-", "")

        code, stdout, stderr = run_cli(
            "due", str(self.path), "--today", compact,
        )

        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("YYYY-MM-DD", stderr)

    def test_reimport_preserves_review_history(self):
        deck = Deck.load(str(self.path))
        reviewed = deck.review("c1", 5, TODAY)
        deck.save(str(self.path))

        self.seed.write_text(
            json.dumps({"cards": [card_data(back="replacement")]}),
            encoding="utf-8",
        )

        code, _, stderr = run_cli(
            "import", str(self.path), str(self.seed),
        )

        self.assertEqual(code, 0, stderr)
        self.assertEqual(Deck.load(str(self.path)).get("c1"), reviewed)

    def test_failed_atomic_replace_preserves_deck_and_removes_temp(self):
        before = self.path.read_bytes()

        deck = Deck.load(str(self.path))
        deck.review("c1", 4, TODAY)

        with mock.patch.object(
            srs.os,
            "replace",
            side_effect=OSError("replace failed"),
        ):
            with self.assertRaises(OSError):
                deck.save(str(self.path))

        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.directory.glob(".srs-*.tmp")), [])


class ExportRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.directory = Path(self.temp.name)
        self.deck = self.directory / "deck.json"
        self.output = self.directory / "anki.txt"

        Deck([Card.from_dict(card_data())]).save(str(self.deck))

    def test_export_cannot_overwrite_source_deck(self):
        before = self.deck.read_bytes()

        code, stdout, stderr = run_cli(
            "export", str(self.deck), str(self.deck),
        )

        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("different", stderr)
        self.assertEqual(self.deck.read_bytes(), before)

    def test_export_cannot_overwrite_source_through_hard_link(self):
        try:
            os.link(self.deck, self.output)
        except (OSError, NotImplementedError):
            self.skipTest("Hard links are unavailable on this filesystem")

        before = self.deck.read_bytes()

        code, _, stderr = run_cli(
            "export", str(self.deck), str(self.output),
        )

        self.assertEqual(code, 1)
        self.assertIn("different", stderr)
        self.assertEqual(self.deck.read_bytes(), before)

    def test_export_accepts_documented_today_option(self):
        code, _, stderr = run_cli(
            "export", str(self.deck), str(self.output),
            "--today", TODAY.isoformat(),
        )

        self.assertEqual(code, 0, stderr)
        self.assertTrue(self.output.exists())

    def test_invalid_export_date_does_not_touch_destination(self):
        self.output.write_text("existing", encoding="utf-8")

        code, stdout, stderr = run_cli(
            "export", str(self.deck), str(self.output),
            "--today", "tomorrow",
        )

        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("YYYY-MM-DD", stderr)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "existing")

    def test_export_preserves_quotes_and_normalizes_line_endings(self):
        card = Card.from_dict(card_data(
            front='"quoted"\rnext\r\nlast',
            back='A "quote"\nand a\ttab',
            tags=["linear algebra", "basics"],
        ))

        text = Deck([card]).to_anki()

        self.assertNotIn("\r", text)

        lines = text.splitlines()
        rows = list(csv.reader(lines[3:], delimiter="\t"))

        self.assertEqual(rows, [[
            '"quoted"<br>next<br>last',
            'A "quote"<br>and a tab',
            "linear_algebra basics",
        ]])

    def test_front_beginning_with_hash_is_not_an_anki_comment(self):
        card = Card.from_dict(card_data(front="# heading"))

        text = Deck([card]).to_anki()
        line = text.splitlines()[3]

        self.assertFalse(line.startswith("#"))
        self.assertTrue(line.startswith("&#35; heading\t"))

    def test_export_does_not_change_deck_or_review_history(self):
        deck = Deck.load(str(self.deck))
        deck.review("c1", 4, TODAY)
        deck.save(str(self.deck))

        before = self.deck.read_bytes()

        code, _, stderr = run_cli(
            "export", str(self.deck), str(self.output),
        )

        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.deck.read_bytes(), before)

        exported = self.output.read_text(encoding="utf-8")
        self.assertNotIn(TODAY.isoformat(), exported)
        self.assertNotIn("lapses", exported)


if __name__ == "__main__":
    unittest.main()
