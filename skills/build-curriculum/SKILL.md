---
name: build-curriculum
description: Plan how to learn a subject, skill, language or exam: a sequenced curriculum with modules, objectives, checkpoints, weekly time estimates and seed flashcards. Use when the user wants a study plan, learning plan, roadmap, syllabus or course outline, or asks a learning question such as how should I learn X, where do I start with Y, what order to learn topics in, or how to get good at or ramp up on a topic within a set time. Use it even when a quick answer seems possible, because the skill produces a structured, saved plan. Not for quizzing or reviewing existing flashcards (use study-session).
---

# Build curriculum

Turn a learning goal into a curriculum the learner can follow, plus the flashcards
that `study-session` uses for spaced review.

## 1. Pin down the goal

You need one thing to start: **what the learner must be able to do at the end**.
If it is missing and a wrong guess would waste the learner's time, ask one question.
Otherwise use the defaults below and say so in the output.

| Input | Default if not given |
|---|---|
| Target ability ("able to ...") | Required. Ask once if missing. |
| Starting level | Beginner, no prior exposure |
| Hours per week | 5 |
| Deadline | None; plan for about 8 weeks |
| Preferred depth | Practical working knowledge |

Write the target as a short list of "able to" statements. Keep 3 to 8 of them.
Each one must be checkable by a task, not only by recall.

## 2. Order the material

- Work backwards from the target statements. For each one, list the concepts and
  skills it needs.
- Arrange them as a dependency graph. Each module may depend only on earlier modules.
- Group into **3 to 8 modules**. Each module should take 1 to 3 weeks at the stated
  hours. Split any module that needs more; merge any that cannot be checked alone.
- Put the hardest, most load-bearing concept early enough that later modules can use it.

## 3. Write each module

For every module, include all of these:

- **Objectives:** 2 to 4 observable verbs ("derive", "explain why", "write a function that").
- **Core concepts:** the ideas the module must cover, in dependency order.
- **Practice:** one concrete task the learner does, with a rough time.
- **Checkpoint:** a task or question that proves the objectives are met. Say what a
  passing answer looks like.
- **Time estimate:** a range in hours, not a single number.

Do not invent resources, URLs, page numbers or book titles. If the user has named
materials, use those. Otherwise say what kind of resource to look for.

## 4. Write the seed flashcards

Create 5 to 12 cards per module. Rules:

- One idea per card. The front is a question or a cue; the back is a short answer
  (usually one to three sentences).
- The answer must be checkable. "Explain X" is fine if the back states the key points.
- Ids are `<module-slug>-NN`, lowercase, for example `linear-algebra-03`.
- Tag each card with its module slug.
- Use this exact shape, so `srs.py import` accepts it:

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

Leave out `due`, `ease`, `interval`, `reps` and `lapses`. The scheduler fills them in.

## 5. Save and validate

Write two files into `curriculum/<goal-slug>/` in the user's working folder:

- `curriculum.md`: the goal, the "able to" list, the module list with objectives,
  concepts, practice, checkpoint and hours, then a total hours estimate and a
  suggested weekly schedule.
- `seed-cards.json`: the flashcards above.

Then validate the seed file. The scheduler is `scripts/srs.py` in the `study-session`
skill folder, which sits beside this skill folder. Use its full path:

```bash
python3 <path-to-study-session>/scripts/srs.py check curriculum/<goal-slug>/seed-cards.json
```

Expect `ok: N cards`. If it fails, fix the file and check again.

## 6. Check before you report

- Every module has objectives, a practice task, a checkpoint and an hours range.
- The module hours add up to the total you state, and the total fits the stated
  hours per week and deadline. If it does not fit, say so and show the trade-off.
- Each "able to" statement is covered by at least one module's checkpoint.
- Card ids are unique and every module has at least one card.
- No resource, URL or fact was invented.

## 7. Report

Keep the reply short:

1. The two files, with their paths.
2. The modules in one line each, with hours.
3. Any assumption you made in place of a missing input.
4. The next step: "Run a study session with the `study-session` skill, starting with
   `srs.py import`."
