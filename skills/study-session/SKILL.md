---
name: study-session
description: "Use whenever the learner asks you to test them, quiz them, ask them questions or help them remember or memorize material. Trigger on short timed check-ins on recent material, requests to help remember definitions or terms, and asking questions one at a time on a topic. No deck, notes, named topic or prior study history is required. Includes 'help me study for my biology test', revising for an exam now, practising vocabulary together, going over notes to check recall, teaching a beginner then quizzing them, resuming a previous session, reviewing flashcards and checking which cards are due. Leave broad learning goals, choosing what to study, topic order and study timetables to build-curriculum. Exclude standalone explanations, summaries, writing quizzes for others and unrelated reviews."
---

# Run a study session

Teach unfamiliar material first. Ask one question at a time and wait for the learner's answer.

## Choose the material

Use the subject, notes or deck already identified in the conversation. If the material is unclear, ask what the learner wants to study.

Choose the appropriate starting point.

- **Existing deck.** Use the learner's deck, usually `curriculum/<goal-slug>/deck.json`.
- **Starter cards.** If the deck does not exist, import the corresponding `seed-cards.json`.
- **No deck.** Practise in chat using the learner's notes or established facts about the requested subject. Explain that progress will remain unscheduled.

Never invent a deck, past answers, review history or knowledge of what the learner studied previously.

The scheduler is `scripts/srs.py` inside this skill. It requires Python 3.9+. Replace `SRS`, `DECK` and `SEED` below with full paths.

```bash
python3 "SRS" import "DECK" "SEED"
```

Use the scheduler for every deck change. Never overwrite an existing deck with a seed file.

## Start

For a scheduled session, check the queue.

```bash
python3 "SRS" stats "DECK"
python3 "SRS" due "DECK" --limit 20
```

Use the reported due count. Distinguish the full queue from the cards selected for this session.

If nothing is due, offer an unscheduled preview or a new lesson. Leave existing schedules unchanged.

Keep sessions to about 20 cards or 15 minutes unless the learner asks otherwise.

## Teach and practise

Follow this order for each question.

### 1. Introduce unfamiliar material

A card marked `new` has no recorded review. Assume it needs an introduction unless the learner says they already know the material.

Give beginners this introduction even when they ask to be quizzed.

- Explain the idea in plain language.
- Define unfamiliar terms.
- Show a small worked example when useful.
- Give the learner a chance to ask questions.

Use a related example that leaves something for the learner to recall or apply independently.

For familiar review material, proceed directly to the question.

### 2. Ask and wait

Show only the question. For a deck card, read the matching answer privately from the deck using its id.

Wait for the learner's attempt. Accept "I don't know" as an attempt. If they request a hint, give a small clue and let them try again.

### 3. Explain the answer

Reveal the answer after the attempt. Identify what the learner understood and explain any missing reasoning.

If they are struggling, teach the idea again using a different example before moving on.

### 4. Ask for a rating

For a scheduled card, let the learner choose their rating.

| Rating | Meaning | Quality |
|---|---|---|
| Again | Wrong or blank | 1 |
| Hard | Correct with serious effort | 3 |
| Good | Correct after hesitation | 4 |
| Easy | Immediate and complete recall | 5 |

Never assign a rating automatically or penalize the learner for receiving an introduction.

If the rating conflicts with the answer, explain the discrepancy once. Respect the learner's final choice.

### 5. Save the review

Replace `ID` and `QUALITY` with the actual card id and chosen quality.

```bash
python3 "SRS" review "DECK" "ID" QUALITY
```

Save each review immediately. Count it only after the command succeeds.

For unscheduled practice, skip the scheduler and continue with feedback.

## Finish

Stop when the learner asks, the session limit is reached or the queue is empty.

For scheduled practice, refresh the reports.

```bash
python3 "SRS" stats "DECK"
python3 "SRS" forecast "DECK"
```

Briefly report completed reviews, Again ratings, remaining due cards and the forecast for the next 7 days. Use actual session records and command output.

Suggest a topic to revisit only when the learner's answers support that suggestion.

For unscheduled practice, summarize what was covered and what to practise next.

## Handling problems

- If a command fails, report the error. Resolve the cause before retrying. Check whether a review was saved before repeating it.
- For a damaged deck, run `python3 "SRS" check "DECK"`. Explain the problem and obtain permission before repairing stored data.
- If the learner requests new saved cards, use `srs.py add` or import a validated seed file.
- For Anki, use `srs.py export DECK OUT.txt` and explain that File > Import transfers cards without review history.
- Keep the learner's answers private. Do not save them separately unless requested.
