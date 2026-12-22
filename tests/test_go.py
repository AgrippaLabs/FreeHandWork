"""Task mode must be opt-in, bounded and local to one session."""
from types import SimpleNamespace

import pytest

from fake_providers import FakeAnthropic, FakeChat, text
from fakes import FakeResponses, call, say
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
        assert go.load(a.h)['pending'] == 'another task'
        go.command(app, 'discard-next', None)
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


@pytest.mark.parametrize('choices,command,answer', [
    (['One', '/go cancel'], 'pick 2', '/go cancel'),
    ([], 'answer My own response', 'My own response'),
])
def test_waiting_restores_question_without_polling(tmp_path, choices, command, answer):
    event = call('task_event', 1, event='task.waiting', summary='Which build?', choices=choices, next_action='')
    srv = FakeResponses([[event], [say('Verified\n[go:complete]')]])
    try:
        a = agent(tmp_path, srv)
        events = []
        a.observer = lambda kind, data: events.append(data['result']) if kind == 'tool_end' else None
        assert 'Which build?' in launch(owner(a), 'verify build')[1]
        assert events[0].startswith('[waiting]') and '/go answer' in events[0]
        state = go.load(a.h)
        assert state['status'] == 'waiting'
        app = owner(a)
        panel = go.card(app)
        assert panel['choices'] == choices and 'answer' in panel['actions']
        assert 'Which build?' in go.command(app, 'status', None)
        with pytest.raises(ValueError, match='Question changed'):
            go.command(app, 'answer stale', None, question_id='previous')
        for invalid in ['resume', 'answer', 'pick 0', 'pick 1 stale']:
            with pytest.raises(ValueError):
                launch(app, invalid)
        assert len(srv.requests) == 1 and go.load(a.h) == state
        launch(app, command)
        assert len(srv.requests) == 2
        users = [i for i in srv.requests[-1]['input'] if i.get('role') == 'user']
        assert answer in users[-1]['content'][0]['text']
        final = go.load(a.h)
        assert final['status'] == 'reported' and final['objective'] == 'verify build'
        assert 'choices' not in final and final['steps'] == 2
    finally:
        srv.close()


@pytest.mark.parametrize('tokens', [420000, 750001])
def test_waiting_with_estimate_preserves_answer_path(tmp_path, tokens):
    plan = dict(steps=5, tokens=tokens, seconds=180, reserve_percent=20)
    event = call('task_event', 1, event='task.waiting', summary='Which archive?', choices=['ZIP', 'TAR'],
                 next_action='Verify', estimate=plan)
    srv = FakeResponses([[event], [say('Verified\n[go:complete]')]])
    try:
        a = agent(tmp_path, srv)
        status, message = launch(owner(a), 'verify release')
        data = go.load(a.h)
        assert status == 'replied' and data['status'] == 'waiting'
        assert 'Which archive?' in message and '2. TAR' in message and len(srv.requests) == 1
        assert data['total_tokens'] == 750000 and data['choices'] == ['ZIP', 'TAR']
        if tokens > data['total_tokens']:
            assert 'Estimate ignored: Working estimate exceeds hard limit: tokens' in message
            assert not data.get('working')
        else:
            assert data['working'] == plan and 'ignored' not in message
        launch(owner(a), 'pick 1')
        assert go.load(a.h)['status'] == 'reported' and len(srv.requests) == 2
    finally:
        srv.close()
