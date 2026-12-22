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
        assert state["status"] == "reported" and state["steps"] == 2 and state["tokens"] > 0
        assert a.prompt == prompt and len(srv.requests) == 2
        go.command(owner(a), "confirm", None)
        state = go.load(a.h)
        assert state["status"] == "complete" and len(srv.requests) == 2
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
        if flag == "--tokens 1":
            assert launch(owner(a), "resume")[0] == "stopped_task_budget"
            assert len(srv.requests) == 1
            go.command(app, "budget --tokens 100000", None)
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
        assert "/go confirm" in messages[-1] and len(srv.requests) == 1
    finally:
        srv.close()


def test_failed_start_does_not_replace_state(tmp_path):
    from freehand.runtime.agent import Agent

    app = owner(Agent(tmp_path))

    def fail(_):
        raise ValueError("missing credentials")

    for previous in (None, dict(go.new_task("old"), status="complete")):
        if previous:
            go.write_json(tmp_path / ".state" / "go.json", previous)
        with pytest.raises(ValueError, match="missing credentials"):
            go.command(app, "new", fail)
        assert app.go_run is None and go.load(tmp_path) == previous


def test_status_with_and_without_live_session_lock(tmp_path):
    from freehand.control import Controller
    from freehand.runtime.agent import Agent

    app = owner(Agent(tmp_path))
    with app.agent._session_lock():
        go.write_json(tmp_path / ".state" / "go.json", dict(go.new_task("check"), status="active"))
        assert Controller.locked_elsewhere(app)
        assert "active" in go.command(app, "status", None)
    assert not Controller.locked_elsewhere(app)
    assert "paused" in go.command(app, "status", None)


def test_edit_updates_only_specified_limits(tmp_path):
    from freehand.runtime.agent import Agent

    app = owner(Agent(tmp_path))
    with app.agent._session_lock():
        data = go.new_task("--tokens 500 --steps 7 first")
        data.update(steps=2, tokens=260)
        go.write_json(tmp_path / ".state" / "go.json", data)
    go.command(app, "edit --steps 4 second", None)
    assert go.load(tmp_path)["step_limit"] == 4 and go.load(tmp_path)["token_limit"] == 500
    go.command(app, "edit --tokens 800 third", None)
    state = go.load(tmp_path)
    assert state["step_limit"] == 4 and state["token_limit"] == 800
    assert state["tokens"] == 260 and state["steps"] == 2
    with pytest.raises(ValueError):
        go.command(app, "confirm", None)
