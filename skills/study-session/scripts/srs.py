#!/usr/bin/env python3
"""Spaced-repetition scheduler using an SM-2 based algorithm and JSON decks.

Standard library only. Python 3.9+.

A seed file contains a cards list. Each card requires id, front and back.
Tags and scheduling fields are optional.

Quality 0-2 means failed recall. Quality 3-5 means successful recall.

Commands:
    srs.py add      DECK ID FRONT BACK [--tags a,b]
    srs.py import   DECK SEED
    srs.py due      DECK [--limit N]
    srs.py review   DECK ID QUALITY
    srs.py stats    DECK
    srs.py forecast DECK [--days N]
    srs.py export   DECK OUT.txt
    srs.py check    FILE

Every command except check accepts --today YYYY-MM-DD.
Use - as the export destination to write to standard output.
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import math
import os
import sys
import tempfile
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence

MIN_EASE = 1.3
DEFAULT_EASE = 2.5
MIN_QUALITY = 0
MAX_QUALITY = 5
MATURE_INTERVAL_DAYS = 21
MAX_INTERVAL_DAYS = 36500
MAX_FORECAST_DAYS = 365
EASE_PRECISION = 4


class DeckError(Exception):
    """Raised for malformed decks, unknown cards and invalid input."""


def _parse_date(value: object, field_name: str) -> date:
    """Accept only calendar dates in the documented YYYY-MM-DD format."""
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            pass
        else:
            if parsed.isoformat() == value:
                return parsed

    raise DeckError(f"{field_name} must be YYYY-MM-DD")


def _advance_date(start: date, days: int) -> date:
    """Reject unrepresentable dates before changing scheduling state."""
    if days > (date.max - start).days:
        raise DeckError(
            f"adding {days} day(s) to {start.isoformat()} "
            f"would exceed {date.max.isoformat()}"
        )
    return start + timedelta(days=days)


def _number(data: dict, key: str, default, kind):
    """Read a finite number without converting large integers to floats unnecessarily."""
    value = data.get(key, default)

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if kind is int and isinstance(value, int):
            return value

        try:
            number = float(value)
        except OverflowError:
            pass
        else:
            if math.isfinite(number):
                if kind is float:
                    return number
                if number.is_integer():
                    return int(number)

    expected = "a whole number" if kind is int else "a finite number"
    raise DeckError(f"card '{data['id']}': '{key}' must be {expected}")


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
    due: Optional[date] = None

    @property
    def is_new(self) -> bool:
        return self.reps == 0 and self.lapses == 0 and self.due is None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "front": self.front,
            "back": self.back,
            "tags": list(self.tags),
            "ease": round(self.ease, EASE_PRECISION),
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

        card_id = data["id"]
        tags = data.get("tags", [])

        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise DeckError(f"card '{card_id}': 'tags' must be a list of strings")

        due_raw = data.get("due")
        due = None
        if due_raw is not None:
            due = _parse_date(due_raw, f"card '{card_id}': 'due'")

        card = cls(
            id=card_id,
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

        if card.due is None and (card.reps or card.lapses):
            raise DeckError(
                f"card '{card.id}': 'due' is required when reps or lapses are nonzero"
            )

        return card


def validate_quality(quality: object) -> int:
    if isinstance(quality, bool) or not isinstance(quality, int):
        raise DeckError(f"quality must be an integer from {MIN_QUALITY} to {MAX_QUALITY}")

    if not MIN_QUALITY <= quality <= MAX_QUALITY:
        raise DeckError(
            f"quality must be between {MIN_QUALITY} and {MAX_QUALITY}, got {quality}"
        )

    return quality


def _next_interval(previous: int, ease: float) -> int:
    """Cap the result before multiplication can overflow."""
    if previous <= 0:
        return 1

    if previous >= MAX_INTERVAL_DAYS:
        return MAX_INTERVAL_DAYS

    if ease >= MAX_INTERVAL_DAYS / previous:
        return MAX_INTERVAL_DAYS

    return max(1, round(previous * ease))


def review_card(card: Card, quality: int, today: date) -> Card:
    """Return a rescheduled card without modifying the input.

    Successful reviews use intervals of 1 day, 6 days and then the
    previous interval multiplied by the updated ease factor.

    Failed reviews reset successful repetitions and schedule tomorrow.
    """
    quality = validate_quality(quality)
    gap = MAX_QUALITY - quality
    change = 0.1 - gap * (0.08 + gap * 0.02)

    # Keep in-memory scheduling consistent with saved and reloaded decks.
    ease = round(max(MIN_EASE, card.ease + change), EASE_PRECISION)

    if quality < 3:
        reps = 0
        lapses = card.lapses + 1
        interval = 1
    else:
        reps = card.reps + 1
        lapses = card.lapses

        if card.reps == 0:
            interval = 1
        elif card.reps == 1:
            interval = 6
        else:
            interval = _next_interval(card.interval, ease)

    due = _advance_date(today, interval)

    return replace(
        card,
        tags=list(card.tags),
        ease=ease,
        interval=interval,
        reps=reps,
        lapses=lapses,
        due=due,
    )


def _anki_field(text: str) -> str:
    """Escape HTML and keep each exported field on one physical line."""
    text = html.escape(text, quote=False)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\n", "<br>").replace("\t", " ")


def _is_due(card: Card, today: date) -> bool:
    return card.due is None or card.due <= today


class Deck:
    def __init__(self, cards: Sequence[Card] = ()):
        self._cards: Dict[str, Card] = {}
        for card in cards:
            self.add(card)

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
        if card.id in self._cards:
            raise DeckError(f"duplicate card id '{card.id}'")
        self._cards[card.id] = card

    def merge(self, cards: Sequence[Card]) -> int:
        """Add missing ids while preserving existing cards and review history."""
        added = 0

        for card in cards:
            if card.id not in self._cards:
                self.add(card)
                added += 1

        return added

    def due_cards(self, today: date) -> List[Card]:
        due = [card for card in self._cards.values() if _is_due(card, today)]

        # Keep new cards first, including when a scheduled date is date.min.
        due.sort(key=lambda card: (
            card.due is not None,
            card.due or date.min,
            card.id,
        ))

        return due

    def review(self, card_id: str, quality: int, today: date) -> Card:
        updated = review_card(self.get(card_id), quality, today)
        self._cards[card_id] = updated
        return updated

    def stats(self, today: date) -> dict:
        cards = self._cards.values()
        total = len(self._cards)
        new = sum(card.is_new for card in cards)
        mature = sum(
            not card.is_new and card.interval >= MATURE_INTERVAL_DAYS
            for card in cards
        )

        return {
            "total": total,
            "due": sum(_is_due(card, today) for card in cards),
            "new": new,
            "learning": total - new - mature,
            "mature": mature,
        }

    def forecast(self, today: date, days: int) -> List[tuple]:
        """Count each scheduled card once, including new and overdue cards today."""
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            raise DeckError("forecast days must be a positive integer")

        # Validate the end date before allocating the result.
        _advance_date(today, days - 1)

        counts = [0] * days

        for card in self._cards.values():
            offset = 0 if card.due is None else (card.due - today).days
            if offset < days:
                counts[max(0, offset)] += 1

        return [
            (today + timedelta(days=offset), count)
            for offset, count in enumerate(counts)
        ]

    def to_anki(self) -> str:
        """Export tab-separated Basic notes without review history."""
        output = io.StringIO()
        output.write("#separator:tab\n#html:true\n#tags column:3\n")

        writer = csv.writer(output, delimiter="\t", lineterminator="\n")

        for card in self._cards.values():
            front = _anki_field(card.front)

            # Anki treats a leading hash as a comment or file header.
            if front.startswith("#"):
                front = "&#35;" + front[1:]

            tags = " ".join("_".join(tag.split()) for tag in card.tags)
            writer.writerow([front, _anki_field(card.back), tags])

        return output.getvalue()

    @classmethod
    def from_data(cls, data: object) -> "Deck":
        if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
            raise DeckError("deck must be an object with a 'cards' list")

        deck = cls()

        for raw in data["cards"]:
            deck.add(Card.from_dict(raw))

        return deck

    def to_data(self) -> dict:
        return {"cards": [card.to_dict() for card in self._cards.values()]}

    @classmethod
    def load(cls, path: str) -> "Deck":
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except FileNotFoundError:
            raise DeckError(f"deck file not found: {path}") from None
        except UnicodeDecodeError:
            raise DeckError(f"{path} is not valid UTF-8") from None
        except (ValueError, RecursionError) as exc:
            raise DeckError(f"{path} is not valid JSON: {exc}") from None

        return cls.from_data(data)

    def save(self, path: str) -> None:
        """Write atomically so an interrupted save preserves the previous deck."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)

        fd, tmp = tempfile.mkstemp(
            dir=directory,
            prefix=".srs-",
            suffix=".tmp",
        )

        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(
                    self.to_data(),
                    fh,
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                )
                fh.write("\n")

            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except FileNotFoundError:
                pass
            raise


def load_or_empty(path: str) -> Deck:
    if os.path.exists(path):
        return Deck.load(path)
    return Deck()


def _today(arg: Optional[str]) -> date:
    if arg is None:
        return date.today()
    return _parse_date(arg, "--today")


def _cmd_add(args: argparse.Namespace) -> int:
    deck = load_or_empty(args.deck)
    tags = [tag.strip() for tag in (args.tags or "").split(",") if tag.strip()]

    card = Card.from_dict({
        "id": args.id,
        "front": args.front,
        "back": args.back,
        "tags": tags,
    })

    deck.add(card)
    deck.save(args.deck)

    print(f"added {args.id} ({len(deck)} cards in deck, added {args.today.isoformat()})")
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    seed = Deck.load(args.seed)
    deck = load_or_empty(args.deck)

    added = deck.merge(seed.cards())
    skipped = len(seed) - added

    deck.save(args.deck)

    print(
        f"imported {added} new cards, skipped {skipped} already present "
        f"({len(deck)} total)"
    )
    return 0


def _cmd_due(args: argparse.Namespace) -> int:
    if args.limit is not None and args.limit < 1:
        raise DeckError("--limit must be 1 or more")

    deck = Deck.load(args.deck)
    due = deck.due_cards(args.today)

    if args.limit is not None:
        due = due[:args.limit]

    for card in due:
        status = "new" if card.is_new else f"due {card.due.isoformat()}"
        print(f"{card.id}\t{status}\t{card.front}")

    if not due:
        print("no cards due")

    return 0


def _cmd_review(args: argparse.Namespace) -> int:
    deck = Deck.load(args.deck)
    updated = deck.review(args.id, args.quality, args.today)
    deck.save(args.deck)

    print(
        f"{updated.id}: quality {args.quality}, next interval {updated.interval} day(s), "
        f"due {updated.due.isoformat()}, ease {updated.ease:.2f}, lapses {updated.lapses}"
    )
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    stats = Deck.load(args.deck).stats(args.today)

    for key, value in stats.items():
        print(f"{key}: {value}")

    return 0


def _cmd_forecast(args: argparse.Namespace) -> int:
    if not 1 <= args.days <= MAX_FORECAST_DAYS:
        raise DeckError(f"--days must be from 1 to {MAX_FORECAST_DAYS}")

    rows = Deck.load(args.deck).forecast(args.today, args.days)

    for day, count in rows:
        label = "today" if day == args.today else f"{day.strftime('%a')} {day.isoformat()}"
        print(f"{label:<15} {count:>4}  {'#' * min(count, 50)}")

    print(f"total in {args.days} day(s): {sum(count for _, count in rows)}")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    deck = Deck.load(args.deck)

    if args.out == "-":
        sys.stdout.write(deck.to_anki())
        return 0

    # samefile also detects relative paths, symbolic links and hard links.
    if os.path.exists(args.out) and os.path.samefile(args.deck, args.out):
        raise DeckError("export destination must be different from the deck file")

    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(deck.to_anki())

    print(
        f"wrote {len(deck)} cards to {args.out}. In Anki use File > Import "
        "(cards arrive as new, review history is not carried over)"
    )
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    deck = Deck.load(args.file)
    print(f"ok: {len(deck)} cards")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="srs.py",
        description=__doc__.split("\n\n")[0],
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def deck_command(name, help_text, handler):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("deck")
        command.add_argument("--today", help="override today's date (YYYY-MM-DD)")
        command.set_defaults(func=handler)
        return command

    p = deck_command("add", "add a card, creating the deck if needed", _cmd_add)
    p.add_argument("id")
    p.add_argument("front")
    p.add_argument("back")
    p.add_argument("--tags", help="comma-separated tags")

    p = deck_command("import", "merge a seed file, skipping existing ids", _cmd_import)
    p.add_argument("seed")

    p = deck_command("due", "list cards due today or earlier", _cmd_due)
    p.add_argument("--limit", type=int)

    p = deck_command("review", "record a review and reschedule the card", _cmd_review)
    p.add_argument("id")
    p.add_argument("quality", type=int, help=f"{MIN_QUALITY}-{MAX_QUALITY}")

    deck_command("stats", "show card counts", _cmd_stats)

    p = deck_command("forecast", "show daily due counts", _cmd_forecast)
    p.add_argument("--days", type=int, default=7, help="days to show (default 7)")

    p = deck_command("export", "write cards in Anki text import format", _cmd_export)
    p.add_argument("out", help="output .txt file, or - for stdout")

    p = sub.add_parser("check", help="validate a deck or seed file without changing it")
    p.add_argument("file")
    p.set_defaults(func=_cmd_check)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        if args.command != "check":
            args.today = _today(args.today)

        return args.func(args)
    except (DeckError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
