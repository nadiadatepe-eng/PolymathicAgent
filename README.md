# Polymathic Agent

A skill for AI coding agents that starts a brainstorm around a project's decisions and checks.
It asks questions. It never gives a verdict.

## What it does

**1. Reviews decisions.** The agent reads every document in the project and lists the decisions it
finds. It examines up to 20 of them: is there evidence, were alternatives explored, could it be done
differently or better? It then asks the agents working on the project for a test, a source or a
proposed change, and checks their answers. You decide what changes.

**2. Checks the checks.** A small program asks whether a test or gate can ever fail, and whether it
fails for the reason it claims.

It is useful for finding things like an old plan that still builds on something a later decision
ruled out.

## Install

You need an agent that can use skills (`SKILL.md`), and Python 3.12 or newer for part 2. There is
nothing else to install.

Claude Code:

```bash
git clone https://github.com/nadiadatepe-eng/PolymathicAgent ~/.claude/skills/polymathic-agent
```

Codex and other agents that read `~/.agents/skills`:

```bash
git clone https://github.com/nadiadatepe-eng/PolymathicAgent ~/.agents/skills/polymathic-agent
```

AgentsRoom: open **Skills library**, create a skill, and use this address as the **Git source**.

## Use

Ask your agent, for example:

- "Review the decisions in this project."
- "Which of our decisions have no evidence behind them?"
- "Can this test ever fail?"

To run the program yourself, set the folder you installed it in. For Claude Code:

```bash
SKILL_DIR="$HOME/.claude/skills/polymathic-agent"
```

For Codex and other agents:

```bash
SKILL_DIR="$HOME/.agents/skills/polymathic-agent"
```

Then:

```bash
cd "${SKILL_DIR:?set it first}" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$SKILL_DIR/program/src" python3 -P -m polymathic grill /path/to/project
```

Check that `SKILL_DIR` is the folder you installed, and keep the line as it is. It stops if the folder
does not exist, so that a file with the same name in your current folder is not run instead.

The other modes are described in [SKILL.md](SKILL.md).

## Good to know

- The program only reads the project, and it does not use the network. The decision review is done
  by your own agent, so your agent's model provider sees what it reads.
- Text from the project is shown with control characters made visible, for example `\x1b`. Use `--json`
  for the exact text.
- "Nothing found" is not a pass. The output says what could not be checked.
- One review examines at most 20 decisions, and it says how many it left out.
- The agent can misread two texts as a contradiction. On the third project we tested,
  41 of 51 connections held when a second reader opened the sources. Of 14 possible contradictions only
  7 held, and all 7 were earlier decisions that a later text had replaced.
- In a decision review, each finding is labelled *shown*, *possible* or *not checked*, so you can see
  how sure it is. The program does not use these labels; it shows the line each question comes from, or
  says that it comes from the list of files.
- Questions can be wrong or already answered. Open the quoted line before you act on it.

## Authors

Created by Nadi Adatepe and Claude. Licence: [MIT](LICENSE).
