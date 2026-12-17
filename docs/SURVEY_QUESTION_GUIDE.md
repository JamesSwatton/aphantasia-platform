# Survey Question Guide

A field-by-field walkthrough of the survey admin page, in the order the fields
appear on screen, plus the idiosyncrasies of each question type. For how survey
*responses* flow through to participants and results generally, see the "Survey
System Features" section of the main README.

## Survey Information

- **Title, Description, Instructions, Researcher, Domain, Is Active, Is Priority** —
  standard fields.
  - **Instructions** is optional survey-specific text shown in the sidebar before the
    standard how-to-answer points.
  - **Researcher** dropdown only lists staff users.
  - **Is Priority** pins the survey to the top of participant-facing lists.
- **Randomize Questions** — shuffles the question cards per participant. A visible
  group moves as one card with its questions shuffled inside it, and a conditional
  trigger moves with its branch (the branch's questions stay in order). The shuffle
  is seeded by participant and survey, so a participant always sees the same order if
  they return to the survey, but a different order on each survey.
- **Preview** — a link to preview the survey as it will appear to participants. Shows
  "Save survey first to generate preview link" until the survey has been saved once.
  The preview banner says whether the survey is randomised. After you submit test
  data, the results table's **Shown** column gives where each question appeared for
  you, the same number exported as `display_position`.

## Default Likert Scale

- **Min Value / Max Value** — the numeric range used by any Likert question in this
  survey that doesn't have its own Likert Scale assigned (see the Likert Scales
  inline below).
- **Scale Labels** — JSON mapping each value to a label, e.g.
  `{"1": "Strongly Disagree", "2": "Disagree", "3": "Neutral", "4": "Agree", "5": "Strongly Agree"}`.

This is a fallback only. If you assign a specific Likert Scale to a question, these
survey-level values are ignored for that question.

## Results Display Information

- **Result Aggregation** — Mean or Sum. How question scores are combined into a
  group/survey result.
- **Result Min / Result Max** — the two ends of the chart participants see. Scores
  aren't rescaled to this range, so set it to the lowest and highest scores the
  survey can actually produce (e.g. 12–60 for 12 questions on a 1–5 scale with Sum).
  Leave blank if you don't need a scored result at all.
- **Result Description** — short explanatory text shown to participants alongside
  their result (e.g. "Higher scores indicate greater vividness of mental imagery").

A survey only produces a scored result if either these two Result Min/Max fields are
both set, or at least one Question Group below has a Result Label set (see Question
Groups). **Only numeric answers count toward scoring** — free text, multiple choice,
and dropdown answers are stored as non-numeric strings and are silently excluded from
aggregation. In practice this means only Likert questions (after reverse
coding/scale factor are applied) feed into the result.

## Likert Scales (inline)

Lets you define named, reusable scales within this survey — useful when different
questions need different ranges or labels than the survey default (e.g. a 1–7 scale
for one set of items and 1–5 for another).

- **Name, Min Value, Max Value, Scale Labels** — same shape as the survey defaults
  above, just scoped to this named scale instead of the whole survey.
- A question picks up a specific scale via its own **Likert Scale** dropdown (see
  Questions inline below). If a question doesn't select one, it falls back to the
  survey's Default Likert Scale.
- This inline only shows rows for scales that already exist on this survey — it
  starts empty (aside from the one blank "add new" row) until you've added at least
  one. That's expected; most surveys that only need one scale never need to touch
  this section at all and can rely on the Default Likert Scale fields instead.

## Question Groups (inline)

A **Question Group** collects related questions together, either as a visible
section or a hidden subscale.

- **Title** — the participant-facing heading/prompt for the group (e.g. "Think of a
  relative or friend").
- **Show Title** — if checked, the Title is displayed to participants as a heading.
  If unchecked, the group has no visible presence at all — it exists purely to score
  its questions together as a named subscale. Use unchecked groups when you want a
  composite score for a set of questions without exposing the grouping in the survey
  itself.
- **Result Label** — fill this in to score the group as its own subscale, shown under
  this label in participants' results. Leave it blank if the group isn't a subscale.
  Once any group in the survey has a Result Label, the survey is scored by subscale:
  only labelled groups are scored, and unlabelled groups, ungrouped questions and an
  overall score are left out. For a short chart-axis label paired with a longer legend
  string, enter a JSON array of two strings: `["V", "Visual"]` — "V" appears on the
  axis, "Visual" in the legend.
- **Result Min / Result Max** — override the survey-level result range just for this
  subscale's display. Leave blank to inherit the survey's range.
- **Order** — display order of the group. Leave at 0 to auto-append to the end.

Notes:

- **Group Code isn't a field you can set here** — it's not shown in this inline
  because it's auto-derived from Order on every save (`group_code = str(order)`).
  Reordering a group changes its code, which in turn changes the identifiers of the
  questions inside it (see Question IDs below).
- Like the Likert Scales inline, this section only lists groups that already exist on
  this survey, so it starts empty until you add one. A survey with no groups at all
  is completely normal — questions just render top to bottom without any grouping or
  subscale scoring.

## Guidelines (inline)

A **Guideline** is guidance text shown to participants between question cards,
for example instructions that apply to the next few questions. It sits outside any
card, in the same serif type as the questions, so it reads as guidance rather than
a question. Use it instead of a question group when all you need is to show some
text: a group puts its questions into a matrix.

- **Text** — what participants see. Markdown works here as it does in question
  text: `**bold**`, a blank line for a new paragraph, `- ` for a bullet list.
- **Before Question** — the Order number of the question this guideline appears
  above. Leave it blank to put the guideline at the top of the survey, above the
  first question.

Notes:

- **It appears above the card that contains that question.** For an ungrouped
  question that's directly above it. For a question in a visible group, it's above
  the group's card, even if the question isn't the group's first. For a question
  inside a conditional branch, it's above the trigger question's card, so the
  guideline is always visible.
- **A number past the last question puts it at the end**, after the last question
  and before the submit button.
- **The number doesn't follow the question.** Adding, moving or deleting a question
  above it renumbers the questions (see [Order](#order)) but not the guideline, so
  check its Before Question after reordering.
- **On a randomised survey a guideline moves with its card**, so it stays above the
  same question, group or trigger wherever that card lands. One placed at the end
  stays at the end, and one left blank stays at the top. To show text above
  whichever question comes first, leave it blank rather than entering 1.
- Several guidelines with the same number appear one after another, in the order
  they were added.
- Guidelines aren't questions: they have no number, don't count towards progress,
  aren't filled by "Fill with random answers", and never appear in responses,
  exports or scoring.
- Guidelines show on regular and demographic surveys. Feedback and exit surveys
  don't have this section.

## Questions (inline)

Each row is one question. Fields, in the order they appear:

### Question Type

One of six types — see [Question Types](#question-types-in-detail) below for full
behavior of each.

### Text

The question text/label shown to participants. Can be left blank for
self-explanatory types like dropdowns.

Supports Markdown, so a longer question can be split up: leave a blank line
between paragraphs and use `**bold**` for prompts. The last paragraph is always
shown in the large question style, and everything before it is grouped in a
shaded box as normal body text, so put the question itself last:

```
**Starting position:** Sit upright with both feet on the floor.

**Action:** Slowly raise your right arm.

How clearly can you imagine this movement?
```

To add a footnote, start its paragraph with a backslash, an asterisk and a space
(`\* 1 standard drink is about one small glass of wine`). It is shown in small
text under the question, with the asterisk kept and the backslash removed, and
doesn't count as the last paragraph. Without the backslash, a line starting
`* ` becomes a bullet point.

Markdown is rendered on standalone questions and branch questions only. In
grouped matrix rows, exit surveys and feedback surveys the text is shown exactly
as typed, so symbols like `**` will appear literally there.

### Order

- **0 means "add to the end"** — auto-assigned the next available position.
- **Setting a specific number moves the question there** and shifts the others
  along. Moving question 6 to 1 makes the old 1–5 become 2–6; moving question 1
  to 4 makes the old 2–4 become 1–3. A new question given a number goes before
  the question already at that number.
- Every time you save the survey, all its questions are renumbered 1, 2, 3...,
  so deleting a question closes the gap it leaves. Responses are linked to
  questions by ID, not by order, so this doesn't affect already-recorded data. It
  will, however, change the `question_id` of any ungrouped questions (see below).
- Randomizing (via the survey's Randomize Questions checkbox) shuffles the
  participant-facing order but doesn't change the stored Order values.
- The **"Normalize question order"** action on the Surveys list does the same
  renumbering for several surveys at once, without opening each one.

### Group

Assigns the question to one of this survey's Question Groups. Only lists groups that
already exist on this survey (so this dropdown is empty until you've added at least
one group above — nothing to do with whether the survey itself has been saved).
Leave blank for an ungrouped question.

### Question ID (read-only)

Auto-generated, shown for reference only — you can't edit it directly.

- **Grouped questions** get a composite ID like `1_a`, `1_b`, `2_a` — the group's
  code, an underscore, then a letter sequence (a, b, ... z, aa, ab, ...) based on the
  question's position within the group. This is recalculated on every save, so
  reordering questions within a group changes their letters.
- **Ungrouped questions** just use their Order number as the ID (e.g. `"5"`). This
  means an ungrouped question's ID **changes whenever its position changes** —
  when it's moved, or a question above it is added, moved or deleted. If you need stable identifiers for a question across
  data exports over time, put it in a group — group membership changes far less
  often than raw order does.

### Likert Scale

Only relevant for `likert` type questions. Picks one of the scales defined in the
Likert Scales inline above; leave blank to use the survey's Default Likert Scale.
Only lists scales that exist on this survey (empty until you've added one above).

### Required

If checked and the participant leaves the question blank, submission is blocked.
Applies to every question type.

### Reverse Coded

Likert-only. Inverts the stored value using `(max + min) - answer`. Use this for
negatively-worded items so all items in a scale score in the same direction. This
only changes what's *stored* — participants still see and pick from the normal
scale.

### Scale Factor

Likert-only. Multiplies the answer before storing. Applied **after** reverse coding,
so the order is: raw answer → reverse-coded (if enabled) → × scale factor → stored.
Must be 1 or greater — 0 and negative values aren't allowed. Example: a factor of 2
turns a 1–5 scale into stored values of 2–10.

The value the participant actually picked is kept too, as `raw_answer` in the CSV
export, so you can apply reverse coding and weighting yourself if you prefer. This
matters if you change Reverse Coded or Scale Factor after responses have come in: the
export shows the question's *current* settings, which won't match how older answers
were stored, but `raw_answer` is always what the participant chose.

Note: range validation for Likert answers only happens when a participant actually
submits a response. The admin won't warn you if a question's assigned Likert Scale
conflicts with the survey defaults — check ranges manually when reviewing a survey.

### Options

Multiple-choice-only. JSON mapping option keys to labels:

```json
{"1": "Option A", "2": "Option B", "3": "Option C"}
```

- **Keys must be numeric strings** ("1", "2", ...) — they're sorted and compared as
  integers internally. A non-numeric key will error.
- **To show an option but make it unselectable** (e.g. a "coming soon" or
  context-only choice), use an array instead of a plain string:

  ```json
  {"1": "Option A", "2": ["Option B (disabled)"], "3": "Option C"}
  ```

  Disabled options remain visible to participants, just greyed out/unselectable. If a
  disabled value is force-submitted anyway (e.g. via browser devtools), it's silently
  dropped rather than raising a validation error.
- The same format is used for both `multiple_choice_single` and
  `multiple_choice_multi` — the type alone determines whether more than one
  selection is allowed. Selecting more than one option on a "select one" question is
  rejected.

### Other Option

Multiple-choice-only. For the common "Other (please specify)" pattern, enter the
**key** of the option that should reveal a text box, e.g. `4` for
`{"1": "Yes", "2": "No", "3": "Unsure", "4": "Other"}`. Leave it blank if the
question has no such option.

- When a participant chooses that option, a "Please describe" text box appears
  beneath it. Choosing something else hides it again.
- **The text box must be filled in whenever the option is chosen**, even if the
  question itself isn't required.
- It works the same for select one and select multiple questions.
- The key must be one of the question's selectable options. A key that doesn't
  exist, or belongs to a disabled option, is rejected when you save.
- The option's label can be anything ("Other", "Something else", ...). It's the
  key that matters, not the wording.
- The answer is still stored as the selected keys (e.g. `["4"]`). The typed text is
  stored separately and appears in the `other_text` column of the CSV export (see
  [Exporting data](#exporting-data)).

### Exclusive Options

Select-multiple-only. For options that can't sensibly be combined with any other,
such as "None of the above" or "Prefer not to say", enter their **keys**,
separated by commas, e.g. `3, 4` for
`{"1": "Aphantasia", "2": "Hyperphantasia", "3": "None of the above", "4": "Prefer not to say"}`.
Leave it blank if the question has none.

- Ticking an exclusive option unticks every other box on the question, and
  ticking any other box unticks the exclusive option. So a participant can't end
  up with "None of the above" and "Aphantasia" both ticked.
- If an exclusive option is somehow submitted together with others (e.g. with
  JavaScript turned off), the submission is rejected with a message on the
  question, and the participant's answers are kept.
- Every key must be one of the question's selectable options. A key that doesn't
  exist, or belongs to a disabled option, is rejected when you save. Entering
  exclusive options on any other question type is also rejected.
- As with the Other option, it's the key that matters, not the label's wording.

### Controls Next N Questions / Trigger Value

Together these set up conditional branching — see
[Conditional Questions](#conditional-questions-branching) below.

## Question Types in detail

| Type | What it renders |
|---|---|
| `likert` | Radio-button scale |
| `multiple_choice_single` | Radio buttons (select one) |
| `multiple_choice_multi` | Checkboxes (select multiple) |
| `free_text` | Open text box |
| `dropdown_year_month` | Two dropdowns: year + month |
| `dropdown_country` | One dropdown: country name |

**Likert Scale** — see Likert Scale/Reverse Coded/Scale Factor fields above; those
are the only settings that apply.

**Multiple Choice (Select One / Select Multiple)** — see the Options, Other Option
and Exclusive Options fields above. Answers are stored as a JSON-encoded list even for single-select.

**Free Text** — no type-specific settings beyond Required. The full text is stored
exactly as submitted; any truncation you might see in a preview/summary table is
purely a display convenience, not what's actually saved.

**Dropdown (Year + Month)** — renders two `<select>`s. Years list the last 100 years,
descending; months are a fixed January–December list. Both fields must be filled in
to count as answered — filling in only one is treated as blank, not flagged as a
partial-answer error. Stored as a single combined string, e.g. `2019-March`.

**Dropdown (Country)** — a single dropdown from a fixed, alphabetical list of ~190
countries. No configuration needed; the stored value is just the country name.

## Conditional Questions (branching)

Set on the *trigger* question, using the two fields at the end of its row:

- **Controls Next N Questions** — how many of the immediately-following questions
  this question gates. 0 means "not a trigger."
- **Trigger Value** — the exact answer string required to unlock those questions
  (e.g. `"2"` for a "Yes" option on a 1–2 Likert scale).

Important constraints:

- **Branching only works between ungrouped questions.** If the trigger or any of the
  questions it would control belong to a Question Group, the proximity logic won't
  pick them up — keep conditional blocks out of groups.
- Which questions get controlled is determined purely by **Order proximity** — the
  next N questions *by order number* after the trigger, not by any reference to
  specific question IDs. Reordering questions after setting up a branch can silently
  change which questions end up controlled.
- **If a participant's answer doesn't match the Trigger Value**, the controlled
  questions aren't simply left blank — they're automatically disabled and filled in
  on submission with the literal string `"NULL"`, whatever the question type.

  This guarantees a response row exists for every question regardless of which branch
  a participant took. These questions are **left out of the participant's score**. In
  analysis, a `"NULL"` means "skipped by branch logic" or an optional question left
  blank, not a genuine answer.

This is unrelated to the **demographic gateway** described below, which is a
survey-level setting, not a per-question one.

## Survey types: regular, feedback, exit, demographic

The main "Surveys" list in admin only shows ordinary surveys. Feedback, Exit, and
Demographic surveys are the same underlying model but managed under their own
sections in admin, hidden from the regular list:

- **Feedback Survey** — hidden from the participant dashboard; shown inline on the
  participant's account page after they've completed a set number of regular surveys
  (configurable, defaults to 2).
- **Exit Survey** — shown when a participant chooses to withdraw from the study.
- **Demographic Survey** — the gateway survey. Participants cannot access any other
  survey or task until they've submitted this one. **Only one survey should ever have
  this enabled** — the system doesn't enforce that for you.

All the field and question-type behavior described above applies identically inside
these — they're the same Survey/Question models underneath.

## Exporting data

The **Participant Responses** admin includes an "Export responses as CSV (with full
question metadata)" action. Each row already includes question type, group, required
flag, reverse-coding/scale-factor settings, and effective min/max/scale name, so you
generally don't need to cross-reference the survey structure separately when
analyzing exports. The `other_text` column holds what a participant typed after
choosing a multiple choice question's "Other" option, and is empty otherwise.

`participant_id` is the participant's anonymised ID (e.g. `PRH-2026-0042`); responses
from researcher or admin accounts show their username instead. To find the email
behind an ID, search for it in the **Users** admin.

`answer` is the stored value, with reverse coding and scale factor already applied
for Likert questions. `raw_answer` is what the participant actually selected, before
either was applied. For every other question type the two columns are the same.
`raw_answer` is blank for responses saved before this column was added.

`question_id` and `question_order` describe the question as set up in the survey, so
they're the same for every participant. `display_position` is where that participant
saw it: every question on their page counted top to bottom from 1, including rows in a
group and questions in a conditional branch. On a randomised survey this is the
shuffled position, so you can analyse order effects. It's blank for responses saved
before this column was added. Every export is logged for research-integrity auditing.
