# Intent: measure and improve the factory that builds this product

Author: Alexandre Cela, writing as the person who directs the coding agents on this repo. Status: draft, awaiting correction by the author.
Source: no opportunity analysis. Two sources: Anthropic's AI-Native SDLC Playbook (six stages, pages 6, 7, 29, 42 to 44 and 48 to 51), and Zach Lloyd's talk "Engineer Your Coding Agents Like Any Other System" (AI Engineer channel, 18 minutes).
Evidence: this repo's git history, pull requests and drift logs. No other team was interviewed. No LP analyst has been interviewed, so the product-side pain is still inferred from public signals.

Vision: every side project is built by one factory that is written down as code, records every agent run, and gets cheaper and more correct each week because agents propose fixes to it and a person approves them.

Definition used here, from the talk: a software factory is a closed loop, defined in code, that keeps measuring and improving the coding agents that build the product. A set of skills, hooks and automations is not yet a factory. The loop and the measurement make it one.

## Problem

- This repo already runs the playbook's six stages: intent, spec, plan, build with tests, review with gates, and a monitoring check. That controls the product. Nothing measures the factory itself.
- We don't know what a change costs to build. We know the AI judge cost $1.97 for three live evaluation runs (`plans/ai-drift-tracking-drift.md`). We don't know the agent cost of any of the 21 pull requests merged between 2 November and 5 December 2026.
- Agent runs leave no record we can score. So a repeated agent mistake is found only when I read the output. One case: in 3 of 4 build steps of the drift-tracking plan, the agent changed two files the plan did not name, each time to update a test count. The drift log shows it. Nothing proposed a fix.
- Every agent run starts from a prompt I type on my own computer. So output is capped by my attention, and nothing runs while I'm away.
- When a new model or skill arrives, we can't tell if it's better for our work. We have no set of our own past tasks to replay.

## Proposed outcome

What goes in: an approved intent, or a signal from the monitoring check.
What comes out: a pull request, plus one record of the run that made it: cost, time, how many times a person stepped in, and scores from automatic checks.
What I gain: I can see cost and quality per change, compare two setups on our own tasks, and approve fixes to the factory instead of finding them myself.
What it can't do yet: run many agents in the cloud at once, or serve a second project.

What should change:

| Problem | Today | Hypothesis | Success metric (target) | Expected impact |
|---|---|---|---|---|
| Runs leave no record | 0 runs recorded (observed) | If every run writes one record, then cost and quality become visible, because the data already sits in the session files | Share of agent runs with a record: 100% | Every later step has data to work on |
| Cost per change unknown | Unobserved | If each record is tied to its pull request, then we can see which kinds of change cost most, because cost gets a unit | Agent cost per merged pull request: measured for 100% of merges. Value: unobserved, direction down | A budget per change can be set from data |
| Repeated mistakes found by hand | 1 known case, found by reading a log | If an agent scores each recorded run for one known mistake, then repeats show up in a day, because nobody has to read every run | Days from a mistake's second occurrence to a proposed fix: unobserved, direction down | Less review time spent on the same mistake |
| Fixes to the factory are manual | 0 fixes proposed by an agent (observed) | If the factory is defined in files, then an agent can open a pull request against it, because the fix is a code change | Factory fixes proposed by an agent and merged by a person: at least 1 | The factory improves without me diagnosing it |
| No way to compare setups | 0 past tasks can be replayed (observed) | If 5 to 10 past tasks are saved with their starting commit, then two setups can be compared, because the task and the checks are fixed | Setups compared on our own tasks, with cost and pass rate for each: at least 2 | Model and skill choices rest on our data |
| Agents run with my full access | Hooks block some agent tools. A shell command the agent starts can still read `.env` or reach any website (observed: no sandbox is set) | If agent commands run in a sandbox with a short list of allowed websites and no access to key files, then an unattended run can't leak a key or act outside the repo, because the operating system blocks it, not the agent's own rules | Probe commands blocked by the sandbox (read `.env`, read `~/.ssh`, reach a website off the list): 3 of 3 | Unattended runs become safe to allow, and replays start from the same state each time |
| Every run needs me at the keyboard | 0 changes built without a typed prompt (observed) | If one small intent can go to a pull request unattended under a spending cap, then output stops depending on my hours, because the gates already exist | Changes that reach a pull request with no prompt from me: at least 1 | First proof the loop runs on its own |

What must not get worse: `make test`, `make lint` and `make evals` pass on every merge. A person approves every merge and every production step. No session text, key or private detail enters git.

Not tackled:
- Many agents in the cloud at once. Missing: a spending baseline, and a sandbox proven on one run first.
- A live view of all agents. Missing: more than one person or one agent to watch.
- The same factory on a second side project. Missing: proof on this repo first.

## Affected users and systems

Users: me, as the one person directing and approving agent work. Later: any side project built with PM OS, and a small team that wants the same controls.
Systems: Claude Code session files on this computer, GitHub pull requests and CI (`.github/workflows/`), the factory's own files (`CLAUDE.md`, `REVIEW.md`, `.claude/skills/`, `.claude/agents/`, `.claude/hooks/`, `Makefile`, `evals/`), the plan drift logs in `plans/`, and a new git-ignored store for run records.
The product code in `erm/`, `app/` and `tracker/` is not changed by this intent.

## Constraints

- Session files hold everything typed in a session, including private matters. Raw session text stays on this computer, git-ignored. Only counts, costs and scores are committed.
- Keys live in `.env`. Never printed, never committed.
- The production gate stays as it is. Agents never run `make prod`, `make host-deploy` or anything that gets around the gate.
- An agent may propose a change to a hook, a gate or the review policy only as a pull request. A person merges it.
- Every unattended run has a spending cap set before it starts. A run that reaches the cap stops and reports.
- No unattended run and no benchmark replay starts outside the sandbox. If the sandbox can't start, the run doesn't start.
- Scores made by an AI are labelled as AI scores. Never described as human review.
- Public data only in every benchmark task. No employer, client or counterparty data.
- A number is reported only when it was measured. Anything else is written "unobserved".

## Open questions

- Session files hold token counts, the model, the git branch and a time for each step (checked on one file, 5 December 2026). They hold no dollar amount. So cost is estimated from tokens and a dated price list. Is an estimate good enough, or do we need billed cost from the Anthropic console?
- Which mistake do we score first: unplanned files (already logged), unneeded tests (the talk's example), or a failed first CI run? Pick the one with the most recorded cases.
- Does the factory definition live in this repo or in PM OS? Default: build it here, move the shared parts to PM OS only once a second project needs them.
- Is one person's volume enough to learn from? 21 merged pull requests in 33 days may be too few for a trend. If so, benchmarks on replayed tasks matter more than live scores.
- Unattended runs: a GitHub Action with a capped key, or a cloud session? Decide after the cost baseline exists.
- Would a platform such as the one shown in the talk do this faster than building it? Building is the point here, because the goal is to learn the method. Revisit if the goal changes.
