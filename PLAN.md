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
| `srs.py` (SM-2 scheduler and CLI) | Done | 30 unit and CLI tests pass with `python3 -m unittest discover -s tests -v`. pyflakes is clean. An end-to-end run on a temporary deck gave the expected intervals, ease changes and error exits. |
| `skills/study-session/SKILL.md` | Drafted | Reviewed against the scheduler's actual command names and exit codes. Not yet run by an agent in a live session. |
| `skills/build-curriculum/SKILL.md` | Drafted | Reviewed against the seed format. The example seed file is validated by a test. Not yet run by an agent in a live session. |
| `examples/seed-cards.example.json` | Done | Validated by `srs.py check` in the test suite. |
| `README.md`, `LICENSE` (MIT), `.gitignore` | Done | Commands in the README were run against the real CLI. |
| Public GitHub repository | Not started | Blocked on the new account (see open items). |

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

1. **Create the public repository.** It should be named `study-companion-skills` on
   the new personal GitHub account. The session is currently signed in as `sager26`,
   so nothing has been created. Needed: the new account's username, and a way to push
   as that account (for example, creating the repo through the offer-repository form
   so the owner signs in themselves).
2. **Starting drafts not found.** The drafts from Claude Duet ("Find in-demand app
   ideas for a dev portfolio") are not in this environment, and I have no access to
   that workspace. The pack was built from the spec instead. If the drafts exist,
   compare them with these files before publishing and merge anything useful.
3. **Copyright name.** `LICENSE` reads "Copyright (c) 2026 Moh". Confirm the name to use.
4. **Live skill test.** The two SKILL.md files have not been loaded and run by an
   agent in a real session. Do one dry run (build a small curriculum, then study
   five cards) before calling them finished.

## Next steps

1. Confirm the account, copyright name and draft comparison (open items 1 to 3).
2. Dry-run both skills end to end (open item 4), and fix anything the dry run shows.
3. Create the public repository and push `main`.
4. Possible later work: FSRS option, a `stats` view by tag, and a `--json` output mode
   for the CLI.
