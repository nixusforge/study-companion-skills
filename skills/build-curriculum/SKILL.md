---
name: build-curriculum
description: "Use for broad learning goals, deciding where to start, choosing what to study next and finding the best order to learn topics. Trigger even without an explicit request for a plan, as in 'I want to learn Python', 'How do I get better at maths?', 'I'd like to learn French from scratch' or a complete beginner who has no idea how to begin. Includes learning roadmaps, syllabi, study schedules, revision timetables, getting ready for a new job, choosing what to study for an exam and preparing over weeks or months. Leave requests to practise together, be tested, memorize material or review flashcards now to study-session. Exclude standalone questions, explanations, summaries, resource recommendations, homework solutions and troubleshooting."
---

# Build a curriculum

Create a practical learning plan and starter flashcards. Give the learner something useful to do immediately.

## Understand the goal

Use what the learner has already told you.

- Identify what they want to be able to do.
- If the subject is clear, choose a reasonable beginner outcome and state your assumption.
- Ask one focused question only when the missing information would substantially change the plan.

Use these planning defaults when the learner gives no constraints.

| Input | Default |
|---|---|
| Experience | Beginner |
| Available time | 5 hours per week |
| Planning period | About 8 weeks |
| Depth | Practical working knowledge |

Label defaults and estimates clearly. Never present them as information supplied by the learner.

## Build the learning sequence

Write observable outcomes using verbs such as explain, solve, build or demonstrate.

Work backwards from those outcomes to identify prerequisites. Arrange the material so each module builds on earlier ones.

Aim for 3 to 8 modules when the goal warrants it. Keep smaller goals simple.

Include the following in each module.

| Section | What to include |
|---|---|
| Objectives | What the learner will be able to do |
| Concepts | Essential ideas in learning order |
| Introduction | A plain-language explanation and a worked example where useful |
| Practice | A specific task with a clear starting point |
| Checkpoint | An independent task and criteria for passing |
| Time | An estimated range of hours based on the work |

Teach the underlying idea before asking the learner to demonstrate it. Introduce unfamiliar terms before using them in exercises.

Use materials the learner supplied. When you cannot verify a resource, describe the kind of material to look for. Never fabricate titles, links, page numbers or facts.

## Create starter flashcards

Aim for 5 to 12 useful cards per module. Avoid padding the deck to meet a count.

- Cover one idea per card.
- Write a specific question and a short, checkable answer.
- Include only material introduced in the curriculum.
- Use unique, stable ids in the form `<module-slug>-NN`.
- Tag each card with its module slug.
- Preserve existing ids when updating a curriculum.

Use this JSON structure.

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

Leave scheduling fields to `srs.py`.

## Save and check

Write both files under `curriculum/<goal-slug>/` in the learner's working folder.

- `curriculum.md` contains the goal, assumptions, outcomes, modules, total estimated hours and weekly schedule.
- `seed-cards.json` contains the starter cards.

Check that prerequisites come first, every outcome has a checkpoint, and every module has relevant cards.

Add the module hour ranges to calculate the total. Compare the total with the available time. If the goal exceeds the budget, explain what could be deferred or how the schedule could change.

Validate the seed file using `scripts/srs.py` in the neighboring `study-session` skill. Replace `SRS` and `SEED` with their full paths.

```bash
python3 "SRS" check "SEED"
```

Fix validation errors and check again. If file access or execution is unavailable, provide the contents directly and say what remains unverified.

## Reply to the learner

Keep the reply short. Include the saved paths, the module sequence with estimated hours and any assumptions.

Finish with a brief introduction to the first concept and a concrete first activity. Explain that `study-session` can import the starter cards when the learner is ready to practise.
