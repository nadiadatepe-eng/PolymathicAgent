# Collect every document in the project

Do this before `find-decisions.md`. Know the whole project before you say anything about it: read
every document that can hold a decision or a reason, in every folder, not only the root and `docs/`.

## 1. List all documents
List the files in the whole project folder, all levels, hidden folders such as `.github/` included.
Do not rely on Git alone: documents can be untracked or ignored. A document is any file written to be
read: `.md`, `.txt`, `.rst`, `.adoc`, `.org`, `.pdf`, `.docx`, `.odt`, `.ipynb`, written `.html`, and
files such as `README` or `CHANGELOG` with no extension. Contracts and notes inside code and test
folders count.

Do not go into installed packages, build output, caches or `.git`. Name those folders in the list.
Do not follow links out of the project folder.

## 2. Sort the list
Give every document one of these. If in doubt, read it.
- **Read:** everything the project wrote about itself: contracts, plans, decisions, research,
  proposals, reports, logs, notes, guides and module documents.
- **Skipped, with the reason:** only these:
  - test data, examples and templates that are not about the project
  - generated copies of a source that is read, or an app's own pages
  - other checkouts of the project inside itself, such as Git worktrees. First check that no document
    exists only there; read one that does
  - third-party text and standard texts, such as licences
  - secrets, private conversations and agent session files
  - files that the project's own rules say must not be opened. Leave them closed.

Open the start of a file before you call it test data or generated. A folder name is not enough.
A document you skip for its content can be grouped by folder, with the number of files.

## 3. Read them
Order: README, AGENTS (or CLAUDE), DECISIONS and TODO in the project root, then all the rest by path.
`find-decisions.md` uses the same order. Read each from the first line to the last, in parts
if it is long. Length is not a reason to skip. If you run out of room, stop and name what is unread;
do not skim. Several readers may share the documents, but each candidate must then be searched for
in all of them.

A document may describe another project or a proposal. Only choices this project has made count as
its decisions, but such a document can still hold support or alternatives.

## 4. Account for them
Write a table with every document: path, lines, and `read in full`, `read in part` (which lines) or
`skipped` (why). Give the totals: "[n] documents: [r] read in full, [p] in part, [s] skipped."
The three numbers must add up to [n].

Say that a reason or an alternative is missing only when every document marked for reading has been
read. Otherwise write "not found in the documents read" and name the unread ones.
