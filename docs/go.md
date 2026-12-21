# /go — Задача (persistent task)

In the interactive terminal or web client, start a task in the current conversation:

```text
/go --steps 12 --tokens 80000 Run the failing tests, fix the regression and verify the result.
```

- `/go` or `/go status` shows the objective, status, steps, token count and active time.
- `/go pause` or the normal stop control interrupts a running task. Already executed commands are not undone.
- `/go resume` starts another bounded run of the saved objective. It can incur additional charges.
- `/go edit [--steps N] [--tokens N] <objective>` changes the objective and any specified limits while idle.
  Omitted limits and accumulated counters are preserved. Review the changes before resuming.
- `/go confirm` marks a model-reported result complete after you check it. It makes no model request.
- `/go clear` removes the task, not the conversation. To replace an unfinished task, clear it first.
- `/go -- <objective>` treats a reserved word such as `pause` as part of the task.

Each run allows 20 model steps by default (`--steps 1` through `--steps 200`). The optional `--tokens` allowance
counts reported input and output tokens. Limits are checked between steps, not inside an in-flight call. A single
step may exceed the token allowance. The session's normal cost and turn limits still apply. Counters accumulate
across resumes; each explicit resume grants another run with the same per-run limits.

Only start tasks in trusted projects. The agent has the same command permissions as an ordinary turn. The model
can request another step with a final `[go:continue]` line, report `[go:blocked]` or finish with `[go:complete]`.
An unmarked reply pauses the task. A completion marker stops automatic work in `reported` state. It is not proof:
review the result and use `/go confirm` to accept it, or `/go resume` to continue.

State lives in `.state/go.json` in the session directory. Starting FreeHand, reopening the conversation, and sending
ordinary messages never start another task run. Tasks do not run as a background service after the client exits.
