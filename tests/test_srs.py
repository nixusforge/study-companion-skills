"""Tests for the SM-2 scheduler in skills/study-session/scripts/srs.py.

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "study-session" / "scripts"))

import srs  # noqa: E402
from srs import Card, Deck, DeckError, review_card  # noqa: E402

TODAY = date(2026, 1, 10)


def new_card(**overrides) -> Card:
    base = dict(id="c1", front="Q", back="A")
    base.update(overrides)
    return Card(**base)


class ReviewCardTests(unittest.TestCase):
    def test_first_three_passes_follow_sm2_intervals(self):
        card = new_card()
        card = review_card(card, 4, TODAY)
        self.assertEqual(card.interval, 1)
        self.assertEqual(card.reps, 1)
        card = review_card(card, 4, TODAY)
        self.assertEqual(card.interval, 6)
        self.assertEqual(card.reps, 2)
        card = review_card(card, 4, TODAY)
        # round(6 * 2.5 ease after a q=4 review, which leaves ease unchanged) = 15
        self.assertEqual(card.interval, 15)
        self.assertEqual(card.reps, 3)

    def test_due_date_is_today_plus_interval(self):
        card = review_card(new_card(), 5, TODAY)
        self.assertEqual(card.due, TODAY + timedelta(days=1))
        card = review_card(card, 5, TODAY)
        self.assertEqual(card.due, TODAY + timedelta(days=6))

    def test_perfect_recall_raises_ease(self):
        card = review_card(new_card(), 5, TODAY)
        self.assertAlmostEqual(card.ease, 2.6)

    def test_correct_with_difficulty_lowers_ease(self):
        card = review_card(new_card(), 3, TODAY)
        self.assertAlmostEqual(card.ease, 2.36)

    def test_ease_never_drops_below_floor(self):
        card = new_card()
        for _ in range(20):
            card = review_card(card, 3, TODAY)
        self.assertEqual(card.ease, srs.MIN_EASE)

    def test_lapse_resets_reps_and_interval_and_counts(self):
        card = new_card(interval=30, reps=5, ease=2.5)
        lapsed = review_card(card, 1, TODAY)
        self.assertEqual(lapsed.reps, 0)
        self.assertEqual(lapsed.interval, 1)
        self.assertEqual(lapsed.lapses, 1)
        self.assertEqual(lapsed.due, TODAY + timedelta(days=1))
        self.assertLess(lapsed.ease, card.ease)

    def test_relearning_after_lapse_restarts_the_sequence(self):
        card = review_card(new_card(interval=30, reps=5), 0, TODAY)
        card = review_card(card, 4, TODAY)
        self.assertEqual(card.interval, 1)
        card = review_card(card, 4, TODAY)
        self.assertEqual(card.interval, 6)

    def test_interval_is_always_at_least_one_day(self):
        card = new_card(interval=1, reps=2, ease=1.3)
        card = review_card(card, 3, TODAY)
        self.assertGreaterEqual(card.interval, 1)

    def test_input_card_is_not_mutated(self):
        card = new_card()
        review_card(card, 5, TODAY)
        self.assertEqual(card.reps, 0)
        self.assertIsNone(card.due)

    def test_quality_must_be_an_integer_in_range(self):
        for bad in (-1, 6, 3.0, "4", None, True, False):
            with self.subTest(quality=bad), self.assertRaises(DeckError):
                review_card(new_card(), bad, TODAY)


class CardValidationTests(unittest.TestCase):
    def test_missing_front_is_rejected(self):
        with self.assertRaises(DeckError):
            Card.from_dict({"id": "x", "front": "", "back": "a"})

    def test_bad_due_date_is_rejected(self):
        with self.assertRaises(DeckError):
            Card.from_dict({"id": "x", "front": "q", "back": "a", "due": "10/01/2026"})

    def test_ease_below_floor_in_file_is_rejected(self):
        with self.assertRaises(DeckError):
            Card.from_dict({"id": "x", "front": "q", "back": "a", "ease": 1.0})

    def test_tags_must_be_strings(self):
        with self.assertRaises(DeckError):
            Card.from_dict({"id": "x", "front": "q", "back": "a", "tags": [1]})

    def test_missing_optional_fields_get_defaults(self):
        card = Card.from_dict({"id": "x", "front": "q", "back": "a"})
        self.assertEqual((card.ease, card.interval, card.reps, card.lapses), (2.5, 0, 0, 0))
        self.assertIsNone(card.due)
        self.assertTrue(card.is_new)


class DeckTests(unittest.TestCase):
    def test_due_includes_never_reviewed_and_past_or_today(self):
        deck = Deck(
            [
                new_card(id="new"),
                new_card(id="past", due=TODAY - timedelta(days=2), reps=2, interval=6),
                new_card(id="today", due=TODAY, reps=2, interval=6),
                new_card(id="future", due=TODAY + timedelta(days=1), reps=2, interval=6),
            ]
        )
        ids = [c.id for c in deck.due_cards(TODAY)]
        self.assertEqual(ids, ["new", "past", "today"])

    def test_due_is_sorted_oldest_first(self):
        deck = Deck(
            [
                new_card(id="b", due=TODAY - timedelta(days=1)),
                new_card(id="a", due=TODAY - timedelta(days=5)),
            ]
        )
        self.assertEqual([c.id for c in deck.due_cards(TODAY)], ["a", "b"])

    def test_duplicate_ids_are_rejected(self):
        with self.assertRaises(DeckError):
            Deck([new_card(id="same"), new_card(id="same")])
        deck = Deck([new_card(id="same")])
        with self.assertRaises(DeckError):
            deck.add(new_card(id="same"))

    def test_merge_skips_existing_ids(self):
        deck = Deck([new_card(id="a", back="original")])
        added = deck.merge([new_card(id="a", back="seed"), new_card(id="b")])
        self.assertEqual(added, 1)
        self.assertEqual(deck.get("a").back, "original")
        self.assertIn("b", deck)

    def test_review_unknown_card_raises(self):
        with self.assertRaises(DeckError):
            Deck().review("missing", 4, TODAY)

    def test_stats_counts(self):
        deck = Deck(
            [
                new_card(id="new"),
                new_card(id="learning", reps=1, interval=1, due=TODAY + timedelta(days=1)),
                new_card(id="mature", reps=5, interval=40, due=TODAY + timedelta(days=40)),
                new_card(id="due", reps=2, interval=6, due=TODAY),
            ]
        )
        stats = deck.stats(TODAY)
        self.assertEqual(stats["total"], 4)
        self.assertEqual(stats["new"], 1)
        self.assertEqual(stats["due"], 2)
        self.assertEqual(stats["learning"], 2)
        self.assertEqual(stats["mature"], 1)

    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "deck.json")
            deck = Deck([review_card(new_card(tags=["t1"]), 4, TODAY)])
            deck.save(path)
            loaded = Deck.load(path)
            self.assertEqual(loaded.to_data(), deck.to_data())
            self.assertEqual(loaded.get("c1").tags, ["t1"])
            # No temp files left behind.
            self.assertEqual(os.listdir(tmp), ["deck.json"])

    def test_load_rejects_invalid_json_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            Path(bad).write_text("{not json", encoding="utf-8")
            with self.assertRaises(DeckError):
                Deck.load(bad)
            with self.assertRaises(DeckError):
                Deck.load(os.path.join(tmp, "absent.json"))


class CliTests(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = srs.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.deck = os.path.join(self._tmp.name, "deck.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_add_due_review_flow(self):
        code, out, _ = self.run_cli("add", self.deck, "c1", "What is 2+2?", "4", "--tags", "math")
        self.assertEqual(code, 0)
        self.assertIn("added c1", out)

        code, out, _ = self.run_cli("due", self.deck, "--today", "2026-01-10")
        self.assertEqual(code, 0)
        self.assertIn("c1\tnew\tWhat is 2+2?", out)

        code, out, _ = self.run_cli("review", self.deck, "c1", "5", "--today", "2026-01-10")
        self.assertEqual(code, 0)
        self.assertIn("next interval 1 day(s), due 2026-01-11", out)

        code, out, _ = self.run_cli("due", self.deck, "--today", "2026-01-10")
        self.assertEqual(out.strip(), "no cards due")

        code, out, _ = self.run_cli("due", self.deck, "--today", "2026-01-11")
        self.assertIn("c1", out)

    def test_invalid_quality_is_an_error_and_leaves_deck_unchanged(self):
        self.run_cli("add", self.deck, "c1", "q", "a")
        before = Path(self.deck).read_text(encoding="utf-8")
        code, _, err = self.run_cli("review", self.deck, "c1", "9")
        self.assertEqual(code, 1)
        self.assertIn("between 0 and 5", err)
        self.assertEqual(Path(self.deck).read_text(encoding="utf-8"), before)

    def test_import_merges_seed_and_skips_existing(self):
        seed = os.path.join(self._tmp.name, "seed.json")
        Path(seed).write_text(
            json.dumps({"cards": [{"id": "a", "front": "q1", "back": "a1"},
                                  {"id": "b", "front": "q2", "back": "a2"}]}),
            encoding="utf-8",
        )
        self.run_cli("add", self.deck, "a", "existing", "keep")
        code, out, _ = self.run_cli("import", self.deck, seed)
        self.assertEqual(code, 0)
        self.assertIn("imported 1 new cards, skipped 1", out)
        data = json.loads(Path(self.deck).read_text(encoding="utf-8"))
        self.assertEqual({c["id"] for c in data["cards"]}, {"a", "b"})
        self.assertEqual(next(c for c in data["cards"] if c["id"] == "a")["back"], "keep")

    def test_stats_and_check(self):
        self.run_cli("add", self.deck, "c1", "q", "a")
        code, out, _ = self.run_cli("stats", self.deck, "--today", "2026-01-10")
        self.assertIn("total: 1", out)
        self.assertIn("new: 1", out)
        code, out, _ = self.run_cli("check", self.deck)
        self.assertEqual((code, out.strip()), (0, "ok: 1 cards"))

    def test_check_reports_duplicate_ids(self):
        Path(self.deck).write_text(
            json.dumps({"cards": [{"id": "x", "front": "q", "back": "a"},
                                  {"id": "x", "front": "q", "back": "a"}]}),
            encoding="utf-8",
        )
        code, _, err = self.run_cli("check", self.deck)
        self.assertEqual(code, 1)
        self.assertIn("duplicate", err)

    def test_example_seed_file_validates_and_imports(self):
        example = ROOT / "examples" / "seed-cards.example.json"
        code, out, _ = self.run_cli("check", str(example))
        self.assertEqual((code, out.strip()), (0, "ok: 3 cards"))
        code, out, _ = self.run_cli("import", self.deck, str(example))
        self.assertEqual(code, 0)
        self.assertIn("imported 3 new cards", out)

    def test_bad_today_argument(self):
        self.run_cli("add", self.deck, "c1", "q", "a")
        code, _, err = self.run_cli("due", self.deck, "--today", "tomorrow")
        self.assertEqual(code, 1)
        self.assertIn("YYYY-MM-DD", err)


if __name__ == "__main__":
    unittest.main()
