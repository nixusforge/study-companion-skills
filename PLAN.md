# PLAN: study-companion-skills

## Goal

A small, public, MIT-licensed pack of agent skills for structured learning:

1. `build-curriculum`: turns a learning goal into sequenced modules, checkpoints and
   seed flashcards.
2. `study-session`: runs active-recall sessions over a flashcard deck.
3. `srs.py`: a stdlib-only spaced-repetition scheduler (SM-2) that both skills rely on.

## Status

| Item | Status | How it was checked |
|---|---|---|
| `srs.py` (SM-2 scheduler and CLI) | Done | 42 tests pass with `python3 -m unittest discover -s tests -v`, including long-run simulations and a run as a separate process. pyflakes is clean. CI runs them on every push. |
| `forecast` and Anki `export` | Done | Export format checked against Anki's text import docs (headers need Anki 2.1.54+). Not yet imported into a real Anki install. |
| `skills/study-session/SKILL.md` | Drafted | Reviewed against the scheduler's actual command names and exit codes. Not yet run by an agent in a live session. |
| `skills/build-curriculum/SKILL.md` | Drafted | Reviewed against the seed format. The example seed file is validated by a test. Not yet run by an agent in a live session. |
| Trigger tests (`triggers.toml` per skill) | Done | Run live with triggerproof on Claude Code (Haiku). `study-session` passed 8 of 8 prompts in its first run and 7 of 8 in its second; `build-curriculum` passes 12 of 13 after two description fixes. |
| `examples/seed-cards.example.json` | Done | Validated by `srs.py check` in the test suite. |
| `README.md`, `LICENSE` (MIT), `.gitignore` | Done | Commands in the README were run against the real CLI. |
| Live dry run with an agent | Done | Claude Code (Haiku), 2026-12-17, fresh folder with both skills installed. Asked for a 2-week SQL plan as a beginner: got a 3-module plan sized to 6 hours with stated assumptions, and a seed file that passed `srs.py check`. Then "quiz me": the deck was imported to the right path and only the front was shown. The first run skipped the teach-first step for a new card; the rule was made concrete and a rerun from scratch taught before asking. An answer rated Good was saved with the correct SM-2 interval (1 day, ease 2.5). |
| Public GitHub repository | Done | Published at github.com/nixusforge/study-companion-skills. |

## Decisions

- **SM-2, not FSRS.** SM-2 is simple, well documented and easy to test by hand.
  FSRS may give better scheduling later. It would be a separate change.
- **Standard library only.** No install step, and the scheduler runs anywhere Python 3.9+ does.
- **Plain JSON decks, written atomically.** The deck is a file the learner can read and
  back up. A failed save cannot leave a half-written deck.
- **Quality on a 0-5 scale, with four buttons in the session.** Again 1, Hard 3, Good 4,
  Easy 5. The learner has the last word on each rating.
- **Learner data stays out of the repo.** `curriculum/` and `decks/` are ignored, so
  a learner's notes and progress are never committed.

## Open items

None blocking. See next steps.

## Next steps

1. Import an exported file into a real Anki install to confirm the format end to end.
2. Possible later work: an FSRS option, a `stats` view by tag, and a `--json` output
   mode for the CLI.
