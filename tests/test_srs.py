"""Tests for the SM-2 scheduler in skills/study-session/scripts/srs.py.

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import os
import random
import subprocess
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


    def test_due_limit_must_be_positive(self):
        self.run_cli("add", self.deck, "c1", "Q", "A")
        code, _, err = self.run_cli("due", self.deck, "--limit", "-1")
        self.assertEqual(code, 1)
        self.assertIn("--limit", err)

    def test_forecast(self):
        self.run_cli("add", self.deck, "new", "Q", "A")
        self.run_cli("add", self.deck, "later", "Q", "A")
        self.run_cli("review", self.deck, "later", "5", "--today", "2026-01-10")  # due 2026-01-11
        code, out, _ = self.run_cli("forecast", self.deck, "--days", "3", "--today", "2026-01-10")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("today") and lines[0].split()[1] == "1")
        self.assertIn("2026-01-11", lines[1])
        self.assertEqual(lines[1].split()[2], "1")
        self.assertEqual(lines[2].split()[2], "0")
        self.assertIn("total in 3 day(s): 2", out)
        self.assertEqual(self.run_cli("forecast", self.deck, "--days", "0")[0], 1)

    def test_export_to_anki(self):
        self.run_cli("add", self.deck, "c1", "Line one\nline <two> & a\ttab", "4", "--tags", "linear algebra,basics")
        out_file = os.path.join(self._tmp.name, "anki.txt")
        code, out, _ = self.run_cli("export", self.deck, out_file)
        self.assertEqual(code, 0)
        self.assertIn("review history is not carried over", out)
        with open(out_file, encoding="utf-8", newline="") as fh:
            text = fh.read()
        lines = text.split("\n")
        self.assertEqual(lines[:3], ["#separator:tab", "#html:true", "#tags column:3"])
        self.assertEqual(lines[3].split("\t"),
                         ["Line one<br>line &lt;two&gt; &amp; a tab", "4", "linear_algebra basics"])
        self.assertNotIn("\r", text)
        self.assertEqual(lines[4], "")  # file ends with exactly one newline

    def test_export_to_stdout_and_missing_deck(self):
        self.run_cli("add", self.deck, "c1", "Q", "A")
        code, out, _ = self.run_cli("export", self.deck, "-")
        self.assertEqual((code, out.splitlines()[-1]), (0, "Q\tA\t"))
        self.assertEqual(self.run_cli("export", self.deck + ".missing", "-")[0], 1)


class BadFileTests(unittest.TestCase):
    def test_non_numeric_fields_give_a_clean_error(self):
        cases = [("ease", "abc"), ("ease", None), ("ease", float("nan")), ("interval", 1.5),
                 ("reps", True), ("lapses", "2"), ("interval", float("inf"))]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                with self.assertRaises(DeckError) as ctx:
                    Card.from_dict({"id": "c", "front": "f", "back": "b", key: value})
                self.assertIn(key, str(ctx.exception))

    def test_whole_number_floats_are_accepted(self):
        card = Card.from_dict({"id": "c", "front": "f", "back": "b", "interval": 6.0, "ease": 2})
        self.assertEqual((card.interval, card.ease), (6, 2.0))
        self.assertIsInstance(card.interval, int)


class LongRunTests(unittest.TestCase):
    """Simulate months of reviews and check the rules hold on every step."""

    def test_invariants_over_random_review_histories(self):
        rng = random.Random(1234)
        for _ in range(200):
            card, today = new_card(), TODAY
            lapses = 0
            for _ in range(60):
                q = rng.choice([0, 1, 2, 3, 3, 4, 4, 5, 5, 5])
                before = card
                card = review_card(card, q, today)
                lapses += q < 3
                self.assertGreaterEqual(card.ease, srs.MIN_EASE)
                self.assertGreaterEqual(card.interval, 1)
                self.assertEqual(card.due, today + timedelta(days=card.interval))
                self.assertEqual(card.lapses, lapses)
                if q < 3:
                    self.assertEqual((card.reps, card.interval), (0, 1))
                elif before.reps >= 2 and q >= 4:
                    # a confident recall never shortens the gap
                    self.assertGreaterEqual(card.interval, before.interval)
                self.assertLessEqual(card.interval, srs.MAX_INTERVAL_DAYS)
                today = min(card.due, TODAY + timedelta(days=3650))

    def test_perfect_student_reaches_long_intervals(self):
        card, today = new_card(), TODAY
        for _ in range(8):
            card = review_card(card, 5, today)
            today = card.due
        self.assertGreater(card.interval, 365)  # 1, 6, 17, 50, ... grows past a year
        self.assertEqual(card.lapses, 0)

    def test_interval_is_capped_instead_of_overflowing(self):
        card, today = new_card(), TODAY
        for _ in range(40):
            card = review_card(card, 5, today)
        self.assertEqual(card.interval, srs.MAX_INTERVAL_DAYS)

    def test_struggling_student_stays_on_short_intervals(self):
        card, today = new_card(), TODAY
        for q in [3, 2, 3, 1, 3, 3, 2] * 4:
            card = review_card(card, q, today)
            today = card.due
            self.assertLessEqual(card.interval, 6)
        self.assertEqual(card.ease, srs.MIN_EASE)

    def test_a_month_of_daily_sessions_keeps_the_deck_consistent(self):
        rng = random.Random(7)
        deck = Deck([new_card(id=f"c{i}") for i in range(40)])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "deck.json")
            for day in range(30):
                today = TODAY + timedelta(days=day)
                for card in deck.due_cards(today)[:15]:
                    deck.review(card.id, rng.choice([2, 3, 4, 5, 5]), today)
                deck.save(path)
                deck = Deck.load(path)
                stats = deck.stats(today)
                self.assertEqual(stats["new"] + stats["learning"] + stats["mature"], 40)
            self.assertEqual(sum(n for _, n in deck.forecast(today, 365)), 40)


class ScriptTests(unittest.TestCase):
    """Run srs.py as the agent does: a separate process, from any folder."""

    def test_runs_as_a_script_from_another_directory(self):
        script = ROOT / "skills" / "study-session" / "scripts" / "srs.py"
        seed = ROOT / "examples" / "seed-cards.example.json"
        with tempfile.TemporaryDirectory() as tmp:
            def run(*args):
                return subprocess.run([sys.executable, str(script), *args], cwd=tmp,
                                      capture_output=True, text=True, timeout=30)
            r = run("import", "decks/la.json", str(seed))
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run("due", "decks/la.json", "--limit", "1")
            card_id = r.stdout.split("\t")[0]
            self.assertEqual(run("review", "decks/la.json", card_id, "4").returncode, 0)
            self.assertEqual(run("stats", "decks/la.json").returncode, 0)
            r = run("review", "decks/la.json", card_id, "9")
            self.assertEqual(r.returncode, 1)
            self.assertIn("error:", r.stderr)
            self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
