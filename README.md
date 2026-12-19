# study-companion-skills

Two agent skills for learning a subject and remembering it through practice.

- **build-curriculum** helps you decide where to start, what to learn next and how to practise. It saves a learning plan and starter flashcards.
- **study-session** teaches unfamiliar material, asks you to recall it and schedules reviews using your own ratings.
- **srs.py** manages JSON flashcard decks using an SM-2 based scheduling algorithm. It needs Python 3.9+ and no external packages.

## Quick start

Ask an agent with the skills installed for a learning plan.

> I want to learn linear algebra for machine learning. Where do I start?

Include your available time, experience and deadline if you know them. The skill saves its work in `curriculum/<goal-slug>/`.

- `curriculum.md` contains the learning plan.
- `seed-cards.json` contains starter flashcards.

When you are ready to practise, ask for a study session.

> Help me study linear algebra. I'm completely new to it.

The session introduces unfamiliar ideas before asking questions. You can also practise from your notes without creating a deck.

## Using the scheduler directly

Run these commands from the repository root.

```bash
S=skills/study-session/scripts/srs.py
python3 "$S" import deck.json examples/seed-cards.example.json
python3 "$S" due deck.json --limit 10
python3 "$S" review deck.json linear-algebra-01 4
python3 "$S" stats deck.json
```

Only record a review after attempting the question and choosing a rating.

### Quality scale

| Quality | Meaning | Study-session rating |
|---|---|---|
| 0-2 | Failed recall | Again (1) |
| 3 | Correct with serious difficulty | Hard |
| 4 | Correct after hesitation | Good |
| 5 | Immediate, complete recall | Easy |

A failed review resets the successful review count and schedules the card for tomorrow.

Successful reviews use intervals of 1 day, then 6 days, then the previous interval multiplied by the updated ease factor and rounded to whole days.

Ease has a minimum of 1.3. Intervals are capped at 36,500 days to limit calendar growth. A review that would exceed Python's supported date range returns an error without changing the deck.

## Commands

| Command | Purpose |
|---|---|
| `import DECK SEED` | Merge cards while preserving existing ids and their progress. |
| `add DECK ID FRONT BACK [--tags a,b]` | Add a card, creating the deck if needed. |
| `due DECK [--limit N]` | List new cards followed by scheduled cards due today or earlier. |
| `review DECK ID QUALITY` | Record a review and reschedule the card. |
| `stats DECK` | Show total, due, new, learning and mature counts. |
| `forecast DECK [--days N]` | Count scheduled cards by day, including overdue and new cards today. |
| `export DECK OUT.txt` | Export cards for Anki 2.1.54+ without review history. Use `-` for standard output. |
| `check FILE` | Validate a deck or seed file without changing it. |

Every command except `check` accepts `--today YYYY-MM-DD`. The date affects scheduling and date-based reports. Import and export validate the argument but preserve the stored scheduling data.

The forecast counts each card once using its current due date. It cannot predict subsequent reviews.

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

Seed cards require unique ids and nonempty `front` and `back` strings. Tags are optional.

The scheduler maintains `ease`, `interval`, `reps`, `lapses` and `due`. A card without a due date or recorded reviews is new and immediately available. Cards with recorded reviews require a due date.

Use `import` to add new material to an existing deck. Reimporting an existing id preserves its contents and review history.

## Tests

Run the scheduler tests from the repository root.

```bash
python3 -m unittest discover -s tests -v
```

The tests use the Python standard library. They cover scheduling, validation, calendar boundaries, saving, importing, exporting and command-line behavior.

Each skill also has a `triggers.toml` containing requests that should and should not load it. Run these separately with [triggerproof](https://github.com/nixusforge/triggerproof).

```bash
triggerproof run skills --model haiku
```

An earlier version of the descriptions was measured. The first run found that `build-curriculum` often failed to load on plain
requests like "where do I start with statistics?". Two rounds of description
fixes took it from 5 of 8 prompts passing to 12 of 13, including new prompts
written before each fix. The full numbers are in triggerproof's README.

Trigger performance depends on the agent and model. Use the actual test output when reporting results.

## Status

See [PLAN.md](PLAN.md) for what is built, what is verified, and what is still open.

## License

MIT. See [LICENSE](LICENSE).
