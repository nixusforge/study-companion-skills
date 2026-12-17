---
name: study-session
description: Run an active-recall study session over a spaced-repetition deck. Use when the user wants to study, review flashcards, "quiz me", or work through cards that are due. Uses the bundled srs.py scheduler (SM-2) to pick due cards and reschedule them after each answer.
---

# Study session

Run a short, honest recall session. The learner answers first, then you reveal
the answer, then the learner rates their own recall. The scheduler decides when
each card comes back.

The scheduler is `scripts/srs.py` in this skill folder. It needs only Python 3.9+.
The examples below use the path `scripts/srs.py` from this skill folder. Deck and
seed paths are relative to the learner's working folder, so pass the full path to
`srs.py` if you run it from anywhere else. Replace `DECK` with the deck file.

## Deck location

- The deck is a JSON file, usually `curriculum/<goal-slug>/deck.json`.
- If the user has no deck yet and has a `seed-cards.json` from `build-curriculum`,
  create the deck from it:

  ```bash
  python3 scripts/srs.py import curriculum/<goal-slug>/deck.json curriculum/<goal-slug>/seed-cards.json
  ```

- Never edit the deck JSON by hand. Use `srs.py` for every change.

## Start the session

1. Check the queue:

   ```bash
   python3 scripts/srs.py stats DECK
   python3 scripts/srs.py due DECK --limit 20
   ```

2. If nothing is due, say so and offer a short preview of the next cards or a new module.
3. Cap a session at about 20 cards, or about 15 minutes, unless the learner asks for more.
   Tell them how many cards are in the queue.

## Run each card

1. **Show only the front.** Do not show the back yet.
2. **Wait for the learner's attempt.** If they say "I don't know", that counts as an
   attempt. Go to step 3 with a low rating.
3. **Reveal the back.** If the attempt was wrong or partly wrong, give a short
   explanation of the reason, two or three sentences. Explain the idea, do not just
   restate the card.
4. **Ask for a rating** on this four-point scale:

   | Learner says | Meaning | `quality` |
   |---|---|---|
   | Again | Wrong or blank | 1 |
   | Hard | Right, but it took real effort | 3 |
   | Good | Right, with some hesitation | 4 |
   | Easy | Right, immediately and fully | 5 |

   The learner has the final say on the rating. If their typed answer is clearly
   wrong and they pick Easy, say so once and suggest Again. Then respect their call.
5. **Record it:**

   ```bash
   python3 scripts/srs.py review DECK CARD_ID QUALITY
   ```

   Do this after each card, not in a batch at the end, so an interrupted session
   still keeps its progress.

## Teach before you quiz when it is new

A card that `due` lists as `new` has not been taught yet. Unless the learner says
they already know that topic, teach it before asking: a brief explanation of 3 to 5
lines and a worked example if one fits, then the question. A beginner always gets
this step. A single flashcard is not enough to learn something from scratch. Mark the card as
"Again" or "Hard" only if the learner's own answer shows the gap, not because they
were given the explanation first.

## Finish the session

1. Stop when the cap is reached, the learner stops, or the queue is empty.
2. Run `python3 scripts/srs.py stats DECK` and report:
   - cards reviewed this session, and how many were Again
   - cards still due today
   - the next module or weak area to look at
   - how many cards come due this week, from `python3 scripts/srs.py forecast DECK`
     (one line, such as "12 cards over the next 7 days, most on Thursday")
3. Keep the summary to a few lines. Do not list every card.

## Rules

- Do not show the back of a card before the learner has tried it.
- Do not invent cards mid-session. If the learner wants new cards, send them to
  `build-curriculum` or add them with `srs.py add`.
- Do not store the learner's answers outside the deck, unless they ask.
- If `srs.py` returns an error, show the error text. Do not record a review you
  did not save. Fix the cause, for example a bad quality value or a missing file,
  then retry.
- If the learner wants the cards in Anki or on their phone, run `export` and tell
  them to use File > Import in Anki. The cards start as new there.
- If the deck file is damaged, run `python3 scripts/srs.py check DECK` and report what
  it says. Do not repair the file by hand without asking.

## Command reference

| Command | Purpose |
|---|---|
| `srs.py import DECK SEED` | Add cards from a seed file. Existing ids are kept as they are. |
| `srs.py add DECK ID FRONT BACK [--tags a,b]` | Add one card. Creates the deck if needed. |
| `srs.py due DECK [--limit N]` | List cards due today or earlier, oldest first. |
| `srs.py review DECK ID QUALITY` | Record one review (0 to 5) and reschedule the card. |
| `srs.py stats DECK` | Total, due, new, learning and mature counts. |
| `srs.py forecast DECK [--days N]` | Cards coming due each day, starting today (default 7 days). |
| `srs.py export DECK OUT.txt` | Write the cards as a text file Anki 2.1.54+ can import. Review history does not carry over; say so. |
| `srs.py check FILE` | Validate a deck or seed file without changing it. |

Every command except `check` accepts `--today YYYY-MM-DD` to test scheduling for another date.
