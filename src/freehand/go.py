"""Explicit, session-local tasks for the interactive clients. Never start work on session load."""
from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any
import uuid

from freehand.runtime.agent import SessionBusy, write_json

HELP = "/go [--steps N] [--tokens N] <task> | /go status | pause | resume | confirm | edit <task> | clear"
DEFAULT_STEPS = 20
STATUSES = {"paused", "active", "complete", "reported", "blocked", "usage_limited", "budget_limited"}
INSTRUCTIONS = """
This request is a /go task. Work toward the full objective in the user's message. Verify the result before claiming
success. Use tools as usual. When replying without a tool call, explain the result or remaining work, then end with
one separate line: [go:complete] if verified, [go:continue] to continue automatically, or [go:blocked] if progress
requires the user or a change outside your control. Stop and ask rather than guessing permissions. Do not use these
markers for ordinary conversations. Only the current request is in task mode.
"""


def load(directory: Path) -> dict[str, Any] | None:
    try:
        data = json.loads((directory / ".state" / "go.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if (not isinstance(data, dict) or not isinstance(data.get("objective"), str) or not data.get("id")
            or not isinstance(data.get("status"), str) or data["status"] not in STATUSES
            or not all(isinstance(data.get(k), int) for k in ("steps", "tokens", "step_limit"))
            or not 1 <= data["step_limit"] <= 200 or not isinstance(data.get("seconds"), (int, float))
            or not isinstance(data.get("token_limit"), (int, type(None))) or "token_limit" not in data):
        raise ValueError("Invalid task state. Use /go clear to reset it.")
    return data


def describe(data: dict[str, Any] | None, *, running: bool = False) -> str:
    if not data:
        return HELP
    status = data["status"]
    if status == "active" and not running:
        status = "paused"
    if status == "reported":
        status = "model reported completion · /go confirm or /go resume"
    return (f"/go · {status} · {data['steps']} steps · {data['tokens']:,} tokens · {int(data['seconds'])}s"
            f" · per run: {data['step_limit']} steps, {data['token_limit'] or 'unlimited'} tokens"
            f" · {data['objective']}")


def new_task(arg: str, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    options = {"--steps": previous["step_limit"] if previous else DEFAULT_STEPS,
               "--tokens": previous["token_limit"] if previous else None}
    while arg.startswith("--"):
        option, _, arg = arg.partition(" ")
        if option == "--":
            break
        value, _, arg = arg.lstrip().partition(" ")
        if option not in options or not value.isascii() or not value.isdecimal() or not 0 < int(value) <= 10**9:
            raise ValueError(HELP)
        options[option] = int(value)
        arg = arg.strip()
    if not arg.strip() or len(arg) > 16000 or options["--steps"] > 200:
        raise ValueError("Use a task of 1–16000 characters and 1–200 steps. " + HELP)
    return dict(id=uuid.uuid4().hex, objective=arg.strip(), status="paused", steps=0, tokens=0, seconds=0,
                step_limit=options["--steps"], token_limit=options["--tokens"])


def command(owner: Any, arg: str, start: Any) -> str:
    """Both clients use the same commands; no text from history can start a task."""
    arg = arg.strip()
    run = getattr(owner, "go_run", None)
    if arg in ("", "status"):
        if run is not None:
            return describe(run.data, running=True)
        current = load(owner.dir)
        if current and current["status"] == "active" and not owner.busy:
            try:
                with owner.agent._session_lock():
                    return describe(load(owner.dir))
            except SessionBusy:
                return describe(load(owner.dir), running=True)
        return describe(current)
    if owner.busy:
        if arg == "pause" and run is not None:
            owner.interrupt()
            return "Pausing /go…"
        raise ValueError("Wait for the current turn to finish or stop it first.")
    path = owner.dir / ".state" / "go.json"
    try:
        with owner.agent._session_lock():
            if arg == "clear":
                path.unlink(missing_ok=True)
                return "Task cleared. Conversation kept."
            data = load(owner.dir)
            expected = data.copy() if data else None
            if arg == "confirm":
                if not data or data["status"] != "reported":
                    raise ValueError("Only a task reported finished can be confirmed.")
                data["status"] = "complete"
                write_json(path, data)
                return describe(data)
            if arg == "pause":
                if data and data["status"] == "active":
                    data["status"] = "paused"
                    write_json(path, data)
                return describe(data)
            if arg == "resume":
                if not data or data["status"] == "complete":
                    raise ValueError("No unfinished task to resume. " + HELP)
            elif arg == "edit" or arg.startswith("edit "):
                if not data or not arg[4:].strip():
                    raise ValueError("Use /go edit <task> on an existing task.")
                edited = new_task(arg[4:].strip(), data)
                data.update(id=edited["id"], objective=edited["objective"], status="paused",
                            step_limit=edited["step_limit"], token_limit=edited["token_limit"])
                write_json(path, data)
                return describe(data) + " · /go resume"
            else:
                if data and data["status"] != "complete":
                    raise ValueError("Task already exists. Use /go resume, /go edit <task> or /go clear.")
                data = new_task(arg)
    except SessionBusy as exc:
        raise ValueError(str(exc)) from None
    owner.go_run = Run(path, data, expected)
    try:
        start(data["objective"])
    except BaseException:
        owner.go_run = None
        raise
    return ""


class Run:
    instructions = INSTRUCTIONS

    def __init__(self, path: Path, data: dict[str, Any], expected: dict[str, Any] | None):
        self.expected = expected
        self.path = path
        self.data = data
        self.initial = dict(data)
        self.started = 0.0
        self.tokens = 0
        self.status = "paused"

    @staticmethod
    def usage(agent: Any) -> int:
        return agent.meta["input_tokens"] + agent.meta["output_tokens"]

    def begin(self, agent: Any) -> None:
        # A second window can edit the task between the command and the worker taking the session lock.
        if load(agent.h) != self.expected:
            raise SessionBusy("Task changed in another window. Check /go status.")
        self.started = time.monotonic()
        self.tokens = self.usage(agent)
        self.data["status"] = "active"
        write_json(self.path, self.data)

    def account(self, agent: Any) -> None:
        self.data["tokens"] = self.initial["tokens"] + max(0, self.usage(agent) - self.tokens)
        self.data["seconds"] = self.initial["seconds"] + time.monotonic() - self.started

    def step(self, agent: Any) -> bool:
        self.account(agent)
        limit = self.data["token_limit"]
        if (self.data["steps"] - self.initial["steps"] >= self.data["step_limit"] or
                (limit and self.data["tokens"] - self.initial["tokens"] >= limit)):
            self.status = "budget_limited"
            return False
        self.data["steps"] += 1
        write_json(self.path, self.data)
        return True

    def reply(self, text: str) -> bool:
        marker = text.rstrip().split("\n")[-1].strip()
        if marker == "[go:continue]":
            return True
        if marker in ("[go:complete]", "[go:blocked]"):
            self.status = "reported" if marker == "[go:complete]" else "blocked"
        return False

    def finish(self, agent: Any) -> None:
        self.account(agent)
        self.data["status"] = self.status
        write_json(self.path, self.data)
