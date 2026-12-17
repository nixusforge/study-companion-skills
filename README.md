# study-companion-skills

Two agent skills for learning something properly, plus the scheduler they use.

- **build-curriculum** turns a goal ("be able to do X in 8 weeks") into sequenced
  modules with objectives, practice tasks, checkpoints, hour estimates and seed
  flashcards.
- **study-session** runs an active-recall session over a deck of flashcards. The
  learner answers first, then rates their recall, and the scheduler decides when
  each card comes back.
- **srs.py** is the spaced-repetition scheduler behind study-session. It uses the
  published SM-2 algorithm, stores decks as plain JSON, and needs only Python 3.9+.

## Layout

```
skills/
  build-curriculum/SKILL.md
  study-session/SKILL.md
  study-session/scripts/srs.py
examples/seed-cards.example.json
tests/test_srs.py
```

## Quick start

Build a curriculum (in an agent that loads the skill):

> Build me a curriculum to get comfortable with linear algebra for machine learning.
> I have about 4 hours a week and 10 weeks.

That writes `curriculum/<goal-slug>/curriculum.md` and `seed-cards.json` in your
working folder. Then start a session:

> Start a study session on the linear algebra deck.

Or drive the scheduler yourself:

```bash
S=skills/study-session/scripts/srs.py
python3 $S import deck.json examples/seed-cards.example.json
python3 $S due deck.json --limit 10
python3 $S review deck.json linear-algebra-01 4   # quality 0-5
python3 $S stats deck.json
```

### Quality scale

| Quality | Meaning | Study-session button |
|---|---|---|
| 0-2 | Recall failed | Again (1) |
| 3 | Correct with serious difficulty | Hard |
| 4 | Correct after hesitation | Good |
| 5 | Perfect | Easy |

A failed review (0-2) resets the card to relearn tomorrow. A passed review moves it
out by 1, then 6 days, then by its ease factor.

## Commands

| Command | Purpose |
|---|---|
| `import DECK SEED` | Merge cards from a seed file. Existing ids are kept. |
| `add DECK ID FRONT BACK [--tags a,b]` | Add one card. |
| `due DECK [--limit N]` | List cards due today or earlier, oldest first. |
| `review DECK ID QUALITY` | Record a review and reschedule. |
| `stats DECK` | Counts: total, due, new, learning, mature. |
| `forecast DECK [--days N]` | How many cards come due each day, starting today. |
| `export DECK OUT.txt` | Write the cards as a file Anki 2.1.54+ can import (cards only, not review history). |
| `check FILE` | Validate a deck or seed file without changing it. |

Every command except `check` takes `--today YYYY-MM-DD`, which is useful for testing and for
catching up on a missed day.

## Deck format

```json
{
  "cards": [
    {
      "id": "linear-algebra-01",
      "front": "What is a basis of a vector space?",
      "back": "A linearly independent set of vectors that spans the space.",
      "tags": ["linear-algebra"]
    }
  ]
}
```

Seed files only need `id`, `front` and `back`. The scheduler adds `ease`,
`interval`, `reps`, `lapses` and `due` on the first review. A card with `"due": null`
is new and due immediately.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

### Trigger tests

Each skill has a `triggers.toml` listing prompts that should and should not load
it. Run them against a real agent with [triggerproof](https://github.com/nixusforge/triggerproof):

```bash
triggerproof run skills --model haiku
```

The first run found that `build-curriculum` often failed to load on plain
requests like "where do I start with statistics?". Two rounds of description
fixes took it from 5 of 8 prompts passing to 12 of 13, including new prompts
written before each fix. The full numbers are in triggerproof's README.

The tests use only the standard library. They cover the SM-2 intervals and ease
updates, lapses, the ease floor, due filtering, deck validation, atomic saves, the
Anki export and the CLI end to end. A long-run test replays 200 random review
histories of 60 reviews each and a month of daily sessions on a 40-card deck,
checking the scheduling rules on every step. That test found a real bug: SM-2 has
no ceiling on intervals, so a long run of good answers overflowed the date and
crashed. Intervals are now capped at 100 years.

## Status

See [PLAN.md](PLAN.md) for what is built, what is verified, and what is still open.

## License

MIT. See [LICENSE](LICENSE).
