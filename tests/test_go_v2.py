from types import SimpleNamespace

import pytest

from freehand import go
from freehand.go.budget import grant
from freehand.runtime.agent import Agent


@pytest.fixture
def app(tmp_path):
    return SimpleNamespace(agent=Agent(tmp_path), dir=tmp_path, busy=False, go_run=None)


def start(app, cmd):
    sent = []
    go.command(app, cmd, sent.append)
    run, app.go_run = app.go_run, None
    run.begin(app.agent)
    return run


def test_auto_grants_and_cumulative_budget(app):
    run = start(app, 'work')
    assert run.data['mode'] == 'auto' and run.data['profile'] == 'balanced'
    for _ in range(11):
        assert run.step(app.agent)
    assert run.data['grant_until'] == 20
    run.finish(app.agent)
    go.command(app, 'budget --total-steps 11', None)
    go.command(app, 'edit new goal', None)
    with pytest.raises(ValueError, match='exhausted'):
        start(app, 'resume')
    go.command(app, 'budget --total-steps 12', None)
    run = start(app, 'resume')
    assert run.step(app.agent) and not run.step(app.agent)
    assert run.status == 'budget_limited'


def test_report_and_replace(app):
    run = start(app, 'first')
    run.reply('checked\n[go:complete]')
    run.finish(app.agent)
    with pytest.raises(ValueError, match='accept-next'):
        start(app, 'second')
    assert go.load(app.dir)['pending'] == 'second'
    assert start(app, 'accept-next').data['objective'] == 'second'
    assert 'complete' in go.command(app, 'history', None)


def test_legacy_recovery(app):
    path = app.dir / '.state' / 'go.json'
    go.write_json(path, dict(id='old', objective='fix', status='paused', steps=1, seconds=4,
                             tokens=10, step_limit=2, token_limit=40))
    run = start(app, 'resume')
    assert run.data['mode'] == 'manual' and run.data['step_limit'] == 2
    path.write_text('{')
    assert 'interrupted' in go.command(app, 'recover', None)
    assert go.load(app.dir)['tokens'] == 10
    assert app.go_run is None
    go.command(app, 'clear', None)
    with pytest.raises(ValueError, match='No task backup'):
        go.command(app, 'recover', None)


def test_context_and_reserve(app):
    d = go.new_task('--profile extended --time 2h test')
    assert d['total_seconds'] == 7200 and d['mode'] == 'hybrid'
    assert grant(dict(d, tokens=2900000)) == 1
    run = start(app, 'work')
    app.agent.cfg['context_window'] = 100
    app.agent.context_est = 101
    assert not run.step(app.agent) and run.status == 'context_limited'


@pytest.mark.parametrize('bad', ['--budget bad', '--time 0', '--total-steps -1', '--profile custom', '--steps 201'])
def test_invalid_budget(bad):
    with pytest.raises(ValueError):
        go.new_task(bad + ' test')


def test_source_change_never_sends_second_request(tmp_path):
    from fakes import FakeResponses, say
    from test_go import launch, owner
    from test_progress_updates import agent

    srv = FakeResponses([[say('Checking\n[go:continue]')], [say('Normal reply')]])
    try:
        a = agent(tmp_path, srv)
        credentials = a.credentials
        sources = iter(['none', 'api_key'])
        a.credentials = lambda *args: (None, next(sources))
        launch(owner(a), 'check')
        assert len(srv.requests) == 1 and go.load(a.h)['status'] == 'blocked'
        assert 'api_key' in go.command(owner(a), 'accept-source', None)
        a.credentials = credentials
        assert a.submit('normal')[0] == 'replied'
        assert len(srv.requests) == 2
    finally:
        srv.close()


@pytest.mark.parametrize('bad', [True, False])
def test_event_scope_and_invalid_batch(tmp_path, bad):
    from fakes import FakeResponses, call, say
    from test_go import launch, owner
    from test_progress_updates import agent

    event = call('task_event', 1, event='task.report', summary='Verified', next_action='')
    calls = [event, call('bash', 2, command='echo must-not-run > unwanted')] if bad else [event]
    srv = FakeResponses([calls, [say('ordinary')]])
    try:
        a = agent(tmp_path, srv)
        launch(owner(a), 'check')
        d = go.load(a.h)
        assert d['status'] == ('paused' if bad else 'reported')
        assert not (tmp_path / 'unwanted').exists()
        assert any(t['name'] == 'task_event' for t in srv.requests[0]['tools'])
        assert a.submit('normal')[0] == 'replied'
        assert all(t['name'] != 'task_event' for t in srv.requests[1]['tools'])
    finally:
        srv.close()


def test_history_defaults_and_user_ceiling(app):
    d = go.new_task('--total-steps 3 first', defaults={'profile': 'economy', 'history_limit': 2})
    assert d['total_seconds'] == 1800 and d['history_limit'] == 2
    go.write_json(app.dir / '.state' / 'go.json', d)
    go.command(app, 'budget auto extended', None)
    assert go.load(app.dir)['total_steps'] == 3
    go.command(app, 'cancel', None)
    assert 'first' in go.command(app, 'history show 1', None)
    go.command(app, 'history delete 1', None)
    assert 'first' not in go.command(app, 'history', None)


def test_pause_from_another_client_and_stale_write(app):
    from freehand.runtime.agent import Agent, SessionBusy
    from test_go import owner
    run = start(app, 'work')
    other = owner(Agent(app.dir))
    with app.agent._session_lock():
        assert 'Pause requested' in go.command(other, 'pause', None)
    assert not run.step(app.agent) and run.data['reason'] == 'user_pause'
    go.write_json(run.path, go.new_task('different'))
    with pytest.raises(SessionBusy):
        run.finish(app.agent)
    assert go.load(app.dir)['objective'] == 'different'


def test_unknown_usage_and_price_stop_before_next_request(app):
    run = start(app, '--max-usd 3.25 fix')
    app.agent._rates = lambda n: {}
    assert not run.step(app.agent) and run.data['reason'] == 'cost_unknown'
    run.checkpoint(app.agent, {})
    assert not run.step(app.agent) and run.data['reason'] == 'usage_unknown'


@pytest.mark.parametrize('before,after', [('active', 'complete'), ('blocked', 'complete'),
                                          ('complete', 'active'), ('cancelled', 'reported')])
def test_invalid_transition(before, after):
    from freehand.go.lifecycle import transition
    data = dict(status=before)
    with pytest.raises(ValueError):
        transition(data, after)
    assert data == dict(status=before)


def test_terminal_task_menu_stages_edit(app):
    from freehand.ui import Interactive
    run = start(app, 'work')
    run.finish(app.agent)
    app.say = lambda *args: None
    app.select = lambda title, rows, **kw: rows.index(('/go edit', ''))
    Interactive.command(app, '/go')
    assert app.prefill == '/go edit '
    assert go.load(app.dir)['status'] == 'paused'


def test_pending_survives_separate_confirmation(app):
    run = start(app, 'first')
    run.reply('[go:complete]')
    run.finish(app.agent)
    with pytest.raises(go.Conflict):
        start(app, 'second')
    go.command(app, 'confirm', None)
    assert app.go_run is None
    assert go.card(app)['actions'] == ['start-next', 'discard-next']
    assert start(app, 'start-next').data['objective'] == 'second'


def test_migration_does_not_expand_run_budget(app):
    path = app.dir / '.state' / 'go.json'
    go.write_json(path, dict(id='before', objective='check', status='paused', steps=4, seconds=4,
                             tokens=10, step_limit=1, token_limit=40))
    run = start(app, 'resume')
    assert run.step(app.agent) and not run.step(app.agent)
    run.finish(app.agent)
    assert go.load(app.dir)['steps'] == 5
    assert (path.parent / 'go' / 'recovery' / 'legacy.json').exists()


def test_model_go_control_dynamic_start_and_resume(tmp_path):
    from fakes import FakeResponses, call, say
    from test_go import owner
    from test_progress_updates import agent

    def tool(n, action, arg=''):
        return [call('go_control', n, action=action, argument=arg)]

    srv = FakeResponses([[say('Ordinary')], tool(1, 'start', 'clear'), tool(2, 'pause'),
                         tool(3, 'resume'), [say('Verified\n[go:complete]')], tool(4, 'confirm'), [say('Accepted')]])
    try:
        a = agent(tmp_path, srv)
        app = owner(a)
        app.busy = True
        original = a.prompt
        results = []
        a.observer = lambda kind, data: results.append(data['result']) if kind == 'tool_end' else None
        for text, expected in [('Запусти режим go и проверь тесты', None), ('Take this on in go', 'paused'),
                               ('Carry on with my goal', 'reported'), ('I accept the result', 'complete')]:
            app.go_run = None
            a.go_control = go.Control(app)
            a.submit(text)
            assert a.prompt == original
            assert (go.load(a.h) or {}).get('status') == expected
        assert go.load(a.h)['objective'] == 'clear'
        assert go.load(a.h)['runs'] == 2
        assert len(results) == 4 and all(r.startswith('[success]') for r in results)
        assert all(any(t['name'] == 'go_control' for t in r['tools']) for r in srv.requests)
    finally:
        srv.close()


def test_control_uses_same_idle_commands(app):
    run = start(app, 'work')
    run.finish(app.agent)
    app.busy = True
    control = go.Control(app)

    def invoke(action, arg=''):
        return control.invoke(app.agent, dict(action=action, argument=arg))

    with app.agent._session_lock():
        assert 'AUTO' in invoke('status')
        invoke('budget', '--total-steps 35')
        invoke('edit', 'another objective')
        assert go.load(app.dir)['total_steps'] == 35
        assert 'another objective' not in invoke('budget')
        assert 'another objective' in invoke('status')
        with pytest.raises(ValueError):
            invoke('confirm')
        invoke('cancel')
        assert 'another objective' in invoke('history', 'show 1')
        invoke('history', 'delete 1')
        invoke('clear')
        assert go.load(app.dir) is None


def test_control_preserves_long_objective_without_echoing_it(app):
    goal = 'verify ' + 'x' * 15000 + ' final acceptance criteria'
    control = go.Control(app)
    with app.agent._session_lock():
        result = control.invoke(app.agent, dict(action='start', argument=goal))
        assert len(result) < 400 and goal not in result
        assert go.load(app.dir)['objective'] == goal
        assert goal in control.invoke(app.agent, dict(action='status', argument=''))
        control.run.finish(app.agent)
        app.go_run = None
        control = go.Control(app)
        assert goal in control.invoke(app.agent, dict(action='resume', argument=''))
        control.run.finish(app.agent)
        app.go_run = None
        control = go.Control(app)
        control.invoke(app.agent, dict(action='cancel', argument=''))
        assert len(control.invoke(app.agent, dict(action='history', argument=''))) < 200
        assert goal in control.invoke(app.agent, dict(action='history', argument='show 1'))


def test_mixed_control_batch_does_not_run_tools(tmp_path):
    from fakes import FakeResponses, call
    from test_go import owner
    from test_progress_updates import agent
    srv = FakeResponses([[call('go_control', 1, action='start', argument='work'),
                          call('bash', 2, command='echo no > unwanted')]])
    try:
        a = agent(tmp_path, srv)
        a.go_control = go.Control(owner(a))
        assert 'Invalid go_control' in a.submit('try')[1]
        assert go.load(a.h) is None and not (tmp_path / 'work' / 'unwanted').exists()
    finally:
        srv.close()


def test_control_replace_and_queue(app):
    start(app, 'old').finish(app.agent)
    control = go.Control(app)
    with app.agent._session_lock():
        def invoke(action, goal):
            return control.invoke(app.agent, dict(action=action, argument=goal))

        with pytest.raises(ValueError):
            invoke('replace', '--bad-option goal')
        assert go.load(app.dir)['objective'] == 'old'
        invoke('replace', 'second')
        assert go.load(app.dir)['objective'] == 'second'
        control.run.finish(app.agent)
        app.go_run = None
        control = go.Control(app)
        assert invoke('start', 'third').startswith('queued: ')
        control = go.Control(app)
        with pytest.raises(ValueError, match='Different goal'):
            invoke('replace', 'other')
        invoke('replace', '')
        assert go.load(app.dir)['objective'] == 'third'
        control.run.finish(app.agent)


@pytest.mark.parametrize('limit', ['total_tokens', 'token_limit'])
def test_first_call_forecast_and_warning(app, limit):
    run = start(app, 'work')
    app.agent.cfg['context_window'] = 100
    app.agent.context_est = 85
    run.data[limit] = 80
    assert not run.step(app.agent)
    assert run.status == 'budget_limited' and run.data['steps'] == 0
    assert 'shortening history' in go.describe(run.data)
    run.finish(app.agent)
