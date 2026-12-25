# Batches across accounts

Use [`run-batch.sh`](../scripts/run-batch.sh) for several outcomes, or when
one account reviews another. It hands out tasks, runs review rounds and exits
once. For one worker without a review, launch it from its client guide as a
background job.

```bash
~/.agents/skills/dotfiles/agent-delegate/scripts/run-batch.sh "$job" \
    agy+codex:4 agy:6 claude:1
```

Each argument is a slot, `<owner>[+<reviewer>]:<tasks>`. The number caps the
tasks that slot may take, carrying the [account balance](../SKILL.md#routes).
Two slots for one account share its cap. A slot closes when its owner fails,
for example on an expired login or exhausted limit, and other slots take what
is left.

## Prepare

Create a new private `$job` directory under `$TMPDIR` for each batch, because
the summary covers every task in it.

1. Write one [brief](../SKILL.md#handoff) per task in `$job/todo/`. Put it in
   `$job/todo/<account>/` if only that account fits.
2. Write an executable `$job/run-<account>` for each owner and a read-only
   `$job/review-<account>` for each reviewer from its guide. Both receive a
   directory with `brief.md`, a session ID as second argument when resuming,
   and stdin from `/dev/null`. They write `report.md` and `session` there and
   exit nonzero unless the report check passes.
3. For tasks that edit files, give each task or slot its own workspace and
   write an executable `$job/diff` printing the changes for a task directory.
   The reviewer sees them after the brief and report. If `$job/diff` exits
   nonzero, the task ends `UNREVIEWED` without starting the reviewer.
4. Add `-r` only when no worker can write. It returns a failed task to its
   origin queue once without overwriting an existing retry name. After a
   possible write, inspect partial changes first.

Set time limits in the launchers. Sessions must be saved for review rounds to
resume the owner. From Claude Code, start the batch outside its Bash sandbox
with native review.

## Correct work in time

- **At a point of no return.** Name it in the brief. The worker ends its turn
  with evidence and a line starting with `QUESTION:`. The result shows as
  `ASKS`.
- **While workers run.** Name `$job/board.md` in the brief and tell the worker
  to read it before each large step and follow `lead` lines. Add one with
  `echo "- lead to <task or all>: ..." >>"$job/board.md"`. Agy and Codex can
  read it with their guides' settings. Claude Code needs
  `--allowedTools 'Read(/<absolute-path>)'` for it. Never lift a read
  restriction for the board. Keep blind reviewers off it.
- **At once.** Stop the script with `TERM`; it stops its workers and their
  children, prints the summary and exits 130. Resume by ID with the
  correction. In Claude Code's `stream-json` input a message is read after the
  current tool step.

## Finish

The script prints one line per task: `DONE`, `ASKS`, `UNRESOLVED`,
`UNREVIEWED`, `FAILED` or `NO RESULT`, plus unstarted tasks. It exits 0 when
every claimed task has a result, and 1 if any has `NO RESULT`. Read only the
reports acceptance needs. Answer an `ASKS` by running the launcher with a new
directory inside the task's directory and the saved session. A question waits
until the batch ends, so keep long tasks out of a batch of short ones.

Verified 2026-12-26 on macOS with Claude Code 2.1.357, codex-cli 0.180.0 and
`agy 1.6.4`. All three followed a board line at the next milestone and kept
their context after a stop and resume.
