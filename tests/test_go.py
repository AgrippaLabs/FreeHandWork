"""Task mode must be opt-in, bounded and local to one session."""
from types import SimpleNamespace

import pytest

from fake_providers import FakeAnthropic, FakeChat, text
from fakes import FakeResponses, say
from freehand import go
from test_progress_updates import agent


def owner(a):
    return SimpleNamespace(agent=a, dir=a.h, busy=False, go_run=None)


def launch(app, command):
    sent = []
    assert go.command(app, command, sent.append) == ""
    run, app.go_run = app.go_run, None
    return app.agent.submit(sent[0], task=run)


@pytest.mark.parametrize("provider", ["openai-responses", "openai-chat", "anthropic"])
def test_only_explicit_task_continues(tmp_path, provider):
    replies = ["Checking\n[go:continue]", "Verified\n[go:complete]", "Normal\n[go:continue]"]
    if provider == "openai-chat":
        srv = FakeChat([{"content": r} for r in replies])
    elif provider == "anthropic":
        srv = FakeAnthropic([[text(r)] for r in replies])
    else:
        srv = FakeResponses([[say(r)] for r in replies])
    try:
        a = agent(tmp_path, srv, provider)
        prompt = a.prompt
        assert launch(owner(a), "check it") == ("replied", replies[1])
        state = go.load(a.h)
        assert state["status"] == "complete" and state["steps"] == 2 and state["tokens"] > 0
        assert a.prompt == prompt and len(srv.requests) == 2
        assert a.submit("normal") == ("replied", replies[2])
        assert len(srv.requests) == 3 and go.load(a.h) == state
    finally:
        srv.close()


@pytest.mark.parametrize("flag", ["--steps 1", "--tokens 1"])
def test_budget_resume_edit_and_clear(tmp_path, flag):
    srv = FakeResponses([[say("Checking\n[go:continue]")], [say("Need input\n[go:blocked]")], [say("Unmarked")]])
    try:
        a = agent(tmp_path, srv)
        app = owner(a)
        assert launch(app, flag + " check")[0] == "stopped_task_budget"
        assert len(srv.requests) == 1 and go.load(a.h)["status"] == "budget_limited"
        with pytest.raises(ValueError):
            launch(app, "another task")
        assert launch(owner(a), "resume")[0] == "replied"
        assert "blocked" in go.command(app, "status", None)
        assert "updated" in go.command(app, "edit updated", None)
        launch(app, "resume")
        assert go.load(a.h)["status"] == "paused" and go.load(a.h)["steps"] == 3
        go.command(app, "clear", None)
        assert go.load(a.h) is None and (a.h / "transcript.json").exists()
    finally:
        srv.close()


def test_invalid_options_and_pause(tmp_path):
    for arg in ("--steps 201 x", "--tokens 0 x", "--bad test", "--steps 1"):
        with pytest.raises(ValueError):
            go.new_task(arg)
    stops = []
    app = SimpleNamespace(busy=True, dir=tmp_path, go_run=object(), interrupt=lambda: stops.append(True))
    go.command(app, "pause", None)
    assert stops == [True]
    app.go_run = None
    with pytest.raises(ValueError):
        go.command(app, "pause", None)
    assert stops == [True]


def test_go_terminal_command_dispatch(tmp_path):
    from freehand.ui import Interactive

    srv = FakeResponses([[say("Verified\n[go:complete]")]])
    try:
        a = agent(tmp_path, srv)
        app = owner(a)
        messages = []
        app.say = lambda msg, *args: messages.append(msg)
        app.renderer = SimpleNamespace(user=lambda *args: None)
        app.start_turn = lambda msg: a.submit(msg, task=app.go_run)
        Interactive.command(app, "/go check project")
        Interactive.command(app, "/go status")
        assert "complete" in messages[-1] and len(srv.requests) == 1
    finally:
        srv.close()
