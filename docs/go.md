# /go 2.2 — persistent tasks

Start a goal in the terminal, Web or Desktop. A goal can include acceptance criteria on additional lines.
These defaults apply to new tasks. The model controls described below require a build with `go_control`.

```text
/go Run the failing tests, fix the regression and verify the result.
/go --profile economy Review the documentation
/go --total-tokens 500000 --time 30m Fix the build
/go --budget manual --steps 12 --tokens 80000 Check the release
```

## Queue, questions and renewal

- `/go queue` lists saved tasks. `/go switch ID` selects one without running it. `/go prioritize ID` moves it first.
- `/go answer TEXT` answers a pending question. `/go pick N` chooses a numbered option. Both resume the task.
- `/go renew` grants a fresh AUTO window when the remaining budget cannot cover the next call. It resumes a
  budget-limited task but preserves independent stops. Explicit lifetime limits and accumulated usage remain.
- `/go status` shows cached and uncached input, output and available transport metrics. Cached tokens still count.
- Running or resuming work may incur charges. Use `/go confirm` only after reviewing a reported result.

## Direct requests / Управление обычными фразами

There is no phrase matching. In interactive clients the model may use `go_control` for a specific user request
in any language. The following are examples, not keywords. Asking the model uses a model request and may incur
charges. For deterministic local actions such as inspecting a budget or accepting a report, use slash commands.

| Русский | English | Equivalent |
|---|---|---|
| Запусти режим go и проверь сборку | Start go mode: check the build | `/go -- <objective>` |
| Поставь задачу на паузу | Pause the task | `/go pause` |
| Продолжай выполнение задачи | Resume the task | `/go resume` |
| Покажи бюджет задачи | Show task budget | `/go budget` |
| Покажи статус задачи | Show task status | `/go status` |

The tool shares the slash-command handler, including task replacement, history and budget settings. Changes to a
running task require pausing first. Use the stop button or `/go pause` for immediate interruption; a model cannot
process a new instruction while waiting on a request. Use `/go -- pause` for a goal literally named `pause`.
The model gets short budget and archive summaries; status, resume and individual archive entries retain full goals.

## Intelligent AUTO 2.1

At startup AUTO and HYBRID ask the model to estimate the goal and manage its own working budget.
The first normal progress event carries the estimate without a planning-only turn.
The model may also use `budget_request`, `budget_adjust` and `budget_reserve` through `go_control` while active.
Estimates cover cumulative steps, tokens and active seconds, with a verification reserve. They guide grant size,
not permission to spend. The hard profile and user limits still apply. MANUAL keeps fixed limits.
The terminal and Web show soft estimates separately from usage. The last eight estimates persist across resumes.
If no estimate is supplied the existing allocator applies. Long cached prompts still count as input: the displayed
remaining calls are approximate. Work pauses if the estimated context alone exceeds the remaining token allowance.

## Budget

New tasks default to **AUTO / Balanced**. These are maximums, not predictions of cost or progress.

| Profile | Initial steps per grant | Total steps | Total tokens | Active time |
|---|---:|---:|---:|---:|
| economy | 5 | 40 | 150,000 | 30 min |
| balanced | 10 | 120 | 750,000 | 2 h |
| extended | 20 | 300 | 3,000,000 | 6 h |

AUTO renews internal grants as work continues without asking you to resume every 20 calls. Near the end it reduces
batch size to one step. The reserve is not a guarantee of a final response. A request can still exceed the remaining
budget. The engine checks between calls, not in the middle of commands. Normal session limits still apply.

- `/go budget` shows current usage, context and limits. Context occupancy is not cumulative token usage.
- `/go budget auto economy` changes the profile. A custom lower lifetime ceiling remains in force.
- `/go budget --total-steps 160 --total-tokens 900000 --time 3h` sets lifetime ceilings, not increments.
- `--time` accepts seconds or `s`, `m`, `h`. `--max-usd 2.50` uses the runtime price estimate; it is not a billing cap.
  Unknown pricing stops a cost-limited run. Missing token usage stops automatic continuation under a token limit.
- `--steps` (1–200) and `--tokens` still limit each explicit run. `--budget manual` uses 20 steps per run by default.
  Explicit limits in AUTO switch to hybrid. Profile changes do not discard per-run limits.
- Editing, resuming, reopening and changing the budget do not reset accumulated usage. A resume may incur charges.
  Old tasks retain their previous per-run limits without automatically granting a larger budget.

Optional user settings in the existing FreeHand settings file (not a project file):

```json
{
  "go": {
    "budget_mode": "auto", "profile": "balanced", "reserve_percent": 10,
    "history_enabled": true, "history_limit": 50,
    "context_warning_percent": 80, "context_critical_percent": 90
  }
}
```

## Lifecycle

- `/go` opens the terminal action menu. `/go status` displays details. Expand the Web card for actions.
- `/go pause` interrupts the task in its client. A request from a separate process is checked at a step boundary.
  Existing effects are not undone. Use `/go resume` to continue, never to silently increase lifetime limits.
- `/go edit <objective>` changes the objective while idle. Review the new goal before resuming.
- `/go confirm` accepts a reported result without making a model request. A report is not proof: review it first.
- `/go cancel` archives an idle task as cancelled. `/go clear` removes current state and backups, not chat or history.
- If you submit another objective while an unfinished task is idle, it is staged. `/go accept-next` accepts a
  reported result and starts the staged task. `/go replace` cancels the previous task and starts the new one.
  After a separate confirmation or cancellation, use `/go start-next` to start the saved objective.
  `/go discard-next` drops it. Starting a task may incur charges.
- `/go history` lists archived tasks, newest first. Use `/go history show N`, `/go history delete N` or
  `/go history copy N`. Copying explicitly starts a fresh task or stages it; it does not restore old counters.
- `/go recover` restores a valid local backup if the primary state is corrupt or missing. Check external effects
  before resuming after an interruption: the last command may have run even if its result was not saved.
- `/go help` lists the main commands. `/go` does not start a background service or resume automatically on reopen.

## Protocol, identity and local data

Only an active task exposes `task_event` to the model. A single event can report progress, request continuation,
report completion, block or pause on error. Invalid or mixed batches pause without executing commands in the batch.
The last-line markers `[go:continue]`, `[go:complete]` and `[go:blocked]` remain supported. An unmarked final reply
pauses. Request acceptance or a higher limit explicitly; neither is part of automatic continuation.

If the provider or credential **type** changes, the next request is blocked. Review the change and use
`/go accept-source`, then `/go resume` only if intended. This does not distinguish accounts of the same type.
Conversation history may be sent to a different account. Use trusted projects and never put secrets in objectives.

Session-local `.state/go.json` stores the goal, counters, last event and run identity. `.state/go/` holds recovery
copies and a bounded history. Deleting an archive entry does not erase the conversation. Work uses the same shell
permissions as a normal turn. No separate task service or third-party dependency is needed.
