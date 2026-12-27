# Find the decisions a project states

Work in three steps, in this order: find every decision, choose at most 20, then look for support
for those only. Report what is written. Do not judge whether a decision is good, and do not ask
anyone to explain their reasoning. The documents may be in more than one language. Use every document
marked for reading with `collect-documents.md`, in that order.

## Step 1: Find every decision
List file, line and quote for each. Write no alternatives and no support in this step.
1. Read each document from the first line to the last, with line numbers. Do not look for decisions
   by keyword: many decisions use no word like "decided" or "chosen".
2. Read every row of every table, whatever the columns are called. A row that states an adopted
   choice is a decision even under a heading like "Recommendation" when the document
   says the table was approved.
3. Read plain statements, headings, bullets and checklist items the same way. "Not a port." and
   "Standard library only." are both decisions.
4. Look inside status notes and fix reports. A choice can sit mid-paragraph.
5. When you reach the end, go through each document once more for missed ones.

### What counts
The project says that it did one of these:
- **Chose** something: "We went with SQLite for now". A tentative choice counts if the text says
  it was made. So does an approval of a specific proposal.
- **Rejected or ruled out** something: "No plugins in the first version".
- **Replaced** something, including a design changed because the old one failed: "Replace the
  polling loop with file events".
- **Set a standing limit or policy for itself**: "Backups never leave the EU".

### What does not count
- **Tasks**: work to do, or a choice still to be made ("Choose a storage format"). A checkbox, ticked or
  not, settles nothing; judge the text. A task line can still hold a decision, such as a named
  replacement.
- **Measurements and status**: test results, budgets, versions, progress.
- **Descriptions** of how something works, commands, and which file holds what.
- **Open options**: recommended, proposed or debated, with no sign of adoption ("Should it feed
  this, or do we fetch the data directly?").

If unsure, list it only if the text selects or excludes something, not if it describes or plans it.

### Counting
- Count a decision once per document, at the first line that states the selected or rejected option.
  Later recaps, reasons and continuations add nothing.
- The same decision stated in two documents gives one entry in each.
- One table row is one entry, even if it bundles several choices. Separate bullets that rule out
  different things are separate entries.
- An option rejected as the alternative to a listed choice belongs to that entry. A later reversal
  is a new entry.

## Step 2: Choose at most 20 candidates
Choose by marks that the text can show, not by your own opinion of what is important.

### Set aside the working rules
Ask of every entry: **if this were reversed, what would have to change?**
- The product: what it is, does or is made of, how it operates, whom it is for, a limit it must meet, or
  a result others rely on. Keep it.
- Only how people work: files, names, logs, reviews, commits, roles, formats. Set it aside.

If in doubt, keep it. Report how many you set aside.

### Mark what is kept
Give a mark only when the cited words show the connection to **this** decision, and you can finish the
sentence from them. The same topic is not enough.
- **Alternative:** "Instead of [the choice], the project could have [other option]." The option must meet
  the same need. A bare "no X" names no option. Two things that can exist together are not alternatives.
- **Rests on it:** "If this decision were reversed, [other decision, calculation or plan] would have to
  change." Repeating it, preserving it or coming after it is not enough.
- **Tension:** "This decision says [x], and the other text says [y]; both cannot hold as written." Also
  when the other text states that it replaces, narrows or reopens the decision, or when the decision
  names a condition that a text shows is not met. Planned, unfinished or postponed work is not tension.
  Mark the decision that is out of date or in doubt. If you cannot tell which, mark both.

Then argue against each mark once: could both texts be true without touching each other? If the words do
not settle it, the connection is **possible**, not a mark. Write it down for "Worth a look", with what
would settle it.

### Choose
- Count kinds, not connections: a decision has at most one mark of each kind, so at most three. Three
  alternatives are one mark. Join entries first, then count.
- Join entries that state the same choice, and list all their lines. Keep choices apart that could be
  reversed separately; a mark counts only for the part it concerns. The first line decides the document.
- Most marks first. For equal marks: tension first, then the order of the list from step 1.
- At most five from one document. If the limit keeps out a decision with tension, name it.
- Take only decisions with a mark. If there are fewer than 20, stop there and say so.

For each mark, write the file and line that shows it, the words copied from it, and the finished sentence.

### Known weakness: tell the person about it
On three projects, 58 of the 60 decisions chosen by this rule concerned the product, against 37 of 60 when
the first entries of each document were taken. The checker did not know which method had chosen which
decision. The first two projects were tested with an earlier wording. The third was not used to develop the
rule: 19 of 20, against 10. Only its current documents were read.

The marks are less certain. In the third project a second reader opened the sources, and **41 of 51 marks
held (80 %); the target was 90 %**. Alternative and rests on it combined held in 34 of 37 (92 %). **Tension
held in only 7 of 14.** All seven were earlier decisions that a later text had replaced; none was a conflict
between two texts that both still applied. The others were often texts about different variants, or a target
and a result. A stricter wording was tried afterwards on two projects. 5 of its 10 new tension marks held,
so it was not adopted. Marks were searched for only around the strongest decisions.

So treat a mark as a reason to look, not as a finding. Open its source again before you report it, and call
it **not checked** until then. For tension, let another agent open both texts too if one is available, and
ask it to look for the project's latest word on the subject. Put this note in the report in one sentence.

## Step 3: Search every document for support and alternatives
Do this for the candidates only, one at a time. Support often stands in another document.
1. Name the candidate's subject: the thing chosen, the need it meets and the options it excludes.
2. Search every document you were given for that subject, not only the decision's own wording. Try
   other names, the other language, file and component names, and identifiers. Look in audits,
   reports, plans, logs and test notes too.
3. Read the passage around each hit. It need not point back to the decision, but it must bear on
   this choice. The same topic alone is not support.
4. Write `argument only` or `neither` only after this search has covered every document. If you
   could not search one, name it in the support cell.

## What to write
First the full list from step 1 (file, line, quote), then the candidates in the order chosen, each
with its marks, and with all five columns:
- **File** and **line**: the line where the choice itself is stated, not its heading or its reason,
  counted from 1. For a candidate, give every line that states it.
- **Quote**: words copied exactly from one line (a candidate's first), long enough to recognise the
  choice. Keep the language, spelling and markup. Do not translate, shorten with "...", or join two
  lines.
- **Alternatives**: earlier, rejected or competing options the documents name for this choice, each
  with file and line. The decision's own line can name one. If there are none, write "none found in
  these documents". Add none of your own.
- **Support**, one of these, with the file and line where the support itself stands, also when that
  is another document. If there are several, give the strongest first:
  - `evidence`: an observation, measurement, test result or source that bears on the choice. It need
    not prove the choice was best.
  - `argument only`: a stated reason without such evidence.
  - `neither`: no support in any document. An approval or a commit reference alone is status, not
    support. No file and line is needed here.

Evidence for the choice is not the same as evidence that the chosen option works. A comparison, a
measured problem that the choice answers, or a failure of another option bears on the choice. A
passing test of what was built shows only that it works: alone, it does not make the support
`evidence`.

Example of a candidate (invented):

| File | Line | Quote | Alternatives | Support |
|---|---:|---|---|---|
| notes-app/TODO.md | 60 | "Conflicts: the newest edit wins" | ask the user each time, notes-app/TODO.md L61 | argument only, notes-app/TODO.md L60-61 |

Before you finish, open each listed line again and check that the quote is on it. List the documents
you read and searched, and name any you could not cover in full. End with: "Found: [n] entries.
Examined for support: [m] candidates, which cover [c] entries. The other [n - c] entries were not
examined; their support is unknown."
