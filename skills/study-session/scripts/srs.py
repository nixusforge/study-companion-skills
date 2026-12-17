#!/usr/bin/env python3
"""Spaced-repetition scheduler using the SM-2 algorithm, with a JSON deck file.

Standard library only. Python 3.9+.

Deck file format (a seed file from build-curriculum uses the same shape,
with only id, front and back filled in):

    {
      "cards": [
        {
          "id": "linear-algebra-01",
          "front": "What is a basis?",
          "back": "A linearly independent spanning set.",
          "tags": ["vector-spaces"],
          "ease": 2.5,
          "interval": 0,
          "reps": 0,
          "lapses": 0,
          "due": null
        }
      ]
    }

A card with "due": null has never been reviewed and is due immediately.

Quality scale for review (SM-2): 0-2 = failed recall, 3-5 = recalled.
    0 blackout, 1 wrong, 2 wrong but recognised the answer,
    3 correct with serious difficulty, 4 correct after hesitation, 5 perfect.

Commands:
    srs.py add    DECK ID FRONT BACK [--tags a,b] [--today YYYY-MM-DD]
    srs.py import DECK SEED [--today YYYY-MM-DD]
    srs.py due    DECK [--today YYYY-MM-DD] [--limit N]
    srs.py review DECK ID QUALITY [--today YYYY-MM-DD]
    srs.py stats  DECK [--today YYYY-MM-DD]
    srs.py forecast DECK [--days N] [--today YYYY-MM-DD]
    srs.py export DECK OUT.txt   (Anki 2.1.54+ text import; - for stdout)
    srs.py check  FILE
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence

MIN_EASE = 1.3
DEFAULT_EASE = 2.5
MIN_QUALITY = 0
MAX_QUALITY = 5
MATURE_INTERVAL_DAYS = 21  # cards at or above this interval count as "mature"
MAX_INTERVAL_DAYS = 36500  # 100 years; SM-2 itself has no ceiling and would overflow dates


class DeckError(Exception):
    """Raised for malformed deck files, unknown cards and invalid input."""


@dataclass
class Card:
    id: str
    front: str
    back: str
    tags: List[str] = field(default_factory=list)
    ease: float = DEFAULT_EASE
    interval: int = 0
    reps: int = 0
    lapses: int = 0
    due: Optional[date] = None  # None means never reviewed: due immediately

    @property
    def is_new(self) -> bool:
        return self.reps == 0 and self.lapses == 0 and self.due is None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "front": self.front,
            "back": self.back,
            "tags": list(self.tags),
            "ease": round(self.ease, 4),
            "interval": self.interval,
            "reps": self.reps,
            "lapses": self.lapses,
            "due": self.due.isoformat() if self.due else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Card":
        if not isinstance(data, dict):
            raise DeckError(f"card must be an object, got {type(data).__name__}")
        for key in ("id", "front", "back"):
            value = data.get(key)
            if not isinstance(value, str) or not value.strip():
                raise DeckError(f"card field '{key}' must be a non-empty string")
        tags = data.get("tags", [])
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise DeckError(f"card '{data['id']}': 'tags' must be a list of strings")
        due_raw = data.get("due")
        due = None
        if due_raw is not None:
            try:
                due = date.fromisoformat(due_raw)
            except (TypeError, ValueError):
                raise DeckError(f"card '{data['id']}': 'due' must be YYYY-MM-DD or null")
        card = cls(
            id=data["id"],
            front=data["front"],
            back=data["back"],
            tags=list(tags),
            ease=_number(data, "ease", DEFAULT_EASE, float),
            interval=_number(data, "interval", 0, int),
            reps=_number(data, "reps", 0, int),
            lapses=_number(data, "lapses", 0, int),
            due=due,
        )
        if card.ease < MIN_EASE:
            raise DeckError(f"card '{card.id}': ease {card.ease} is below {MIN_EASE}")
        if card.interval < 0 or card.reps < 0 or card.lapses < 0:
            raise DeckError(f"card '{card.id}': interval, reps and lapses must be >= 0")
        return card


def _number(data: dict, key: str, default, kind):
    """Read a numeric card field, rejecting text, booleans, NaN and fractions for ints."""
    value = data.get(key, default)
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    if ok and kind is int:
        ok = float(value).is_integer()
    if ok:
        ok = value == value and value not in (float("inf"), float("-inf"))
    if not ok:
        what = "a whole number" if kind is int else "a number"
        raise DeckError(f"card '{data['id']}': '{key}' must be {what}, got {value!r}")
    return kind(value)


def validate_quality(quality: object) -> int:
    # bool is a subclass of int in Python, so reject it explicitly.
    if isinstance(quality, bool) or not isinstance(quality, int):
        raise DeckError(f"quality must be an integer from {MIN_QUALITY} to {MAX_QUALITY}")
    if not MIN_QUALITY <= quality <= MAX_QUALITY:
        raise DeckError(f"quality must be between {MIN_QUALITY} and {MAX_QUALITY}, got {quality}")
    return quality


def review_card(card: Card, quality: int, today: date) -> Card:
    """Return a new Card scheduled after one review. The input is not modified.

    Implements SM-2:
      * ease' = ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)), floored at 1.3
      * q < 3: relearn. reps reset to 0, interval becomes 1 day, lapses += 1
      * q >= 3: interval is 1 day, then 6 days, then round(previous * ease')
      * intervals are capped at MAX_INTERVAL_DAYS (100 years)
    """
    quality = validate_quality(quality)
    gap = 5 - quality
    ease = max(MIN_EASE, card.ease + (0.1 - gap * (0.08 + gap * 0.02)))

    if quality < 3:
        reps = 0
        lapses = card.lapses + 1
        interval = 1
    else:
        lapses = card.lapses
        if card.reps == 0:
            interval = 1
        elif card.reps == 1:
            interval = 6
        else:
            interval = min(MAX_INTERVAL_DAYS, max(1, round(card.interval * ease)))
        reps = card.reps + 1

    return Card(
        id=card.id,
        front=card.front,
        back=card.back,
        tags=list(card.tags),
        ease=ease,
        interval=interval,
        reps=reps,
        lapses=lapses,
        due=today + timedelta(days=interval),
    )


def _anki_field(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = text.replace("\r\n", "\n").replace("\n", "<br>").replace("\t", " ")
    return text


def _is_due(card: Card, today: date) -> bool:
    return card.due is None or card.due <= today


class Deck:
    def __init__(self, cards: Sequence[Card] = ()):
        self._cards: Dict[str, Card] = {}
        for card in cards:
            self._insert(card)

    def _insert(self, card: Card) -> None:
        if card.id in self._cards:
            raise DeckError(f"duplicate card id '{card.id}'")
        self._cards[card.id] = card

    def __len__(self) -> int:
        return len(self._cards)

    def __contains__(self, card_id: str) -> bool:
        return card_id in self._cards

    def cards(self) -> List[Card]:
        return list(self._cards.values())

    def get(self, card_id: str) -> Card:
        try:
            return self._cards[card_id]
        except KeyError:
            raise DeckError(f"no card with id '{card_id}'") from None

    def add(self, card: Card) -> None:
        self._insert(card)

    def merge(self, cards: Sequence[Card]) -> int:
        """Add cards whose ids are not already present. Returns how many were added."""
        added = 0
        for card in cards:
            if card.id not in self._cards:
                self._cards[card.id] = card
                added += 1
        return added

    def due_cards(self, today: date) -> List[Card]:
        due = [c for c in self._cards.values() if _is_due(c, today)]
        due.sort(key=lambda c: (c.due or date.min, c.id))
        return due

    def review(self, card_id: str, quality: int, today: date) -> Card:
        updated = review_card(self.get(card_id), quality, today)
        self._cards[card_id] = updated
        return updated

    def stats(self, today: date) -> dict:
        cards = self._cards.values()
        return {
            "total": len(self._cards),
            "due": sum(1 for c in cards if _is_due(c, today)),
            "new": sum(1 for c in cards if c.is_new),
            "learning": sum(
                1 for c in cards if not c.is_new and c.interval < MATURE_INTERVAL_DAYS
            ),
            "mature": sum(1 for c in cards if c.interval >= MATURE_INTERVAL_DAYS),
        }

    def forecast(self, today: date, days: int) -> List[tuple]:
        """(date, count) for today and the next days-1 days. Overdue and new cards count today."""
        counts = [0] * days
        for c in self._cards.values():
            offset = 0 if c.due is None else (c.due - today).days
            if offset < days:
                counts[max(0, offset)] += 1
        return [(today + timedelta(days=i), n) for i, n in enumerate(counts)]

    def to_anki(self) -> str:
        """Tab-separated text that Anki 2.1.54+ imports as Basic notes (front, back, tags).

        Only the cards move; Anki cannot import review history from a text file,
        so every card starts as new there.
        """
        lines = ["#separator:tab", "#html:true", "#tags column:3"]
        for c in self._cards.values():
            tags = " ".join("_".join(t.split()) for t in c.tags)
            lines.append("\t".join([_anki_field(c.front), _anki_field(c.back), tags]))
        return "\n".join(lines) + "\n"

    @classmethod
    def from_data(cls, data: object) -> "Deck":
        if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
            raise DeckError("deck must be an object with a 'cards' list")
        deck = cls()
        for raw in data["cards"]:
            deck.add(Card.from_dict(raw))
        return deck

    def to_data(self) -> dict:
        return {"cards": [c.to_dict() for c in self._cards.values()]}

    @classmethod
    def load(cls, path: str) -> "Deck":
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except FileNotFoundError:
            raise DeckError(f"deck file not found: {path}") from None
        except json.JSONDecodeError as exc:
            raise DeckError(f"{path} is not valid JSON: {exc}") from None
        return cls.from_data(data)

    def save(self, path: str) -> None:
        """Write atomically so an interrupted save cannot corrupt the deck."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".srs-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.to_data(), fh, indent=2, ensure_ascii=False)
                fh.write("\n")
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise


def load_or_empty(path: str) -> Deck:
    if os.path.exists(path):
        return Deck.load(path)
    return Deck()


# ---------------------------------------------------------------- CLI


def _today(arg: Optional[str]) -> date:
    if arg is None:
        return date.today()
    try:
        return date.fromisoformat(arg)
    except ValueError:
        raise DeckError(f"--today must be YYYY-MM-DD, got '{arg}'") from None


def _cmd_add(args: argparse.Namespace) -> int:
    today = _today(args.today)
    deck = load_or_empty(args.deck)
    tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else []
    deck.add(Card.from_dict({"id": args.id, "front": args.front, "back": args.back, "tags": tags}))
    deck.save(args.deck)
    print(f"added {args.id} ({len(deck)} cards in deck, created {today.isoformat()})")
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    with open(args.seed, encoding="utf-8") as fh:
        seed = Deck.from_data(json.load(fh))
    deck = load_or_empty(args.deck)
    added = deck.merge(seed.cards())
    deck.save(args.deck)
    skipped = len(seed) - added
    print(f"imported {added} new cards, skipped {skipped} already present ({len(deck)} total)")
    return 0


def _cmd_due(args: argparse.Namespace) -> int:
    today = _today(args.today)
    deck = Deck.load(args.deck)
    due = deck.due_cards(today)
    if args.limit is not None:
        if args.limit < 1:
            raise DeckError("--limit must be 1 or more")
        due = due[: args.limit]
    for card in due:
        status = "new" if card.is_new else f"due {card.due.isoformat()}"
        print(f"{card.id}\t{status}\t{card.front}")
    if not due:
        print("no cards due")
    return 0


def _cmd_review(args: argparse.Namespace) -> int:
    today = _today(args.today)
    deck = Deck.load(args.deck)
    updated = deck.review(args.id, args.quality, today)
    deck.save(args.deck)
    print(
        f"{updated.id}: quality {args.quality}, next interval {updated.interval} day(s), "
        f"due {updated.due.isoformat()}, ease {updated.ease:.2f}, lapses {updated.lapses}"
    )
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    today = _today(args.today)
    stats = Deck.load(args.deck).stats(today)
    for key in ("total", "due", "new", "learning", "mature"):
        print(f"{key}: {stats[key]}")
    return 0


def _cmd_forecast(args: argparse.Namespace) -> int:
    if not 1 <= args.days <= 365:
        raise DeckError("--days must be from 1 to 365")
    today = _today(args.today)
    rows = Deck.load(args.deck).forecast(today, args.days)
    for day, count in rows:
        label = "today" if day == today else day.strftime("%a %Y-%m-%d")
        print(f"{label:<15} {count:>4}  {'#' * min(count, 50)}")
    print(f"total in {args.days} day(s): {sum(n for _, n in rows)}")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    deck = Deck.load(args.deck)
    text = deck.to_anki()
    if args.out == "-":
        sys.stdout.write(text)
        return 0
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(f"wrote {len(deck)} cards to {args.out}; in Anki use File > Import "
          "(cards arrive as new, review history is not carried over)")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    # from_data rejects malformed cards and duplicate ids; nothing is written.
    deck = Deck.load(args.file)
    print(f"ok: {len(deck)} cards")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="srs.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add", help="add one card to a deck (creates the deck if needed)")
    p.add_argument("deck")
    p.add_argument("id")
    p.add_argument("front")
    p.add_argument("back")
    p.add_argument("--tags", help="comma-separated tags")
    p.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    p.set_defaults(func=_cmd_add)

    p = sub.add_parser("import", help="merge cards from a seed file, skipping existing ids")
    p.add_argument("deck")
    p.add_argument("seed")
    p.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    p.set_defaults(func=_cmd_import)

    p = sub.add_parser("due", help="list cards due today or earlier")
    p.add_argument("deck")
    p.add_argument("--limit", type=int)
    p.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    p.set_defaults(func=_cmd_due)

    p = sub.add_parser("review", help="record a review and reschedule the card")
    p.add_argument("deck")
    p.add_argument("id")
    p.add_argument("quality", type=int, help=f"{MIN_QUALITY}-{MAX_QUALITY}")
    p.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    p.set_defaults(func=_cmd_review)

    p = sub.add_parser("stats", help="counts of total, due, new, learning and mature cards")
    p.add_argument("deck")
    p.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    p.set_defaults(func=_cmd_stats)

    p = sub.add_parser("forecast", help="how many cards come due each day, starting today")
    p.add_argument("deck")
    p.add_argument("--days", type=int, default=7, help="how many days to show (default 7)")
    p.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    p.set_defaults(func=_cmd_forecast)

    p = sub.add_parser("export", help="write the cards as a file Anki can import")
    p.add_argument("deck")
    p.add_argument("out", help="output .txt file, or - for stdout")
    p.set_defaults(func=_cmd_export)

    p = sub.add_parser("check", help="validate a deck or seed file without changing it")
    p.add_argument("file")
    p.set_defaults(func=_cmd_check)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (DeckError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
