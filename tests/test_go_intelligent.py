import pytest

from freehand import go
from freehand.go.budget import change_budget, estimate, exhausted, grant
from freehand.go.storage import validate
from test_go import launch, owner
from test_progress_updates import agent
from fakes import FakeResponses, call, say


PLAN = dict(steps=5, tokens=30000, seconds=100, reserve_percent=20)


def test_soft_vs_legacy_and_hard_bounds():
    d = go.new_task('fix')
    assert grant(d) == 10
    estimate(d, 'budget_request', PLAN)
    assert grant(d) == 5
    d['steps'] = 4
    assert grant(d) == 1 and not exhausted(d)
    estimate(d, 'budget_adjust', {'steps': 12})
    assert grant(d) == 8
    estimate(d, 'budget_reserve', {'reserve_percent': 25})
    assert d['reserve_percent'] == 10 and d['total_steps'] == 120
    change_budget(d, '--total-steps 4')
    assert exhausted(d) and validate(d)['working']['steps'] == 4


@pytest.mark.parametrize('bad', [{'steps': 121}, {'seconds': -1}, {'tokens': True}, {'total_steps': 1000},
                                 {'tokens': 750001}, {'reserve_percent': 51}, {'steps': 0}])
def test_estimates_cannot_change_caps(bad):
    d = go.new_task('test')
    with pytest.raises(ValueError):
        estimate(d, 'budget_request', {**PLAN, **bad})
    assert 'working' not in d and d['total_tokens'] == 750000


def test_manual_hybrid_and_persistence(tmp_path):
    with pytest.raises(ValueError):
        estimate(go.new_task('--budget manual test'), 'budget_request', PLAN)
    d = go.new_task('--total-steps 10 test')
    estimate(d, 'budget_request', PLAN)
    for i in range(10):
        estimate(d, 'budget_adjust', {'steps': i + 1})
    go.write_json(tmp_path / '.state' / 'go.json', d)
    assert go.load(tmp_path) == d and len(d['estimate_log']) == 8
    assert 'soft 10 steps' in go.compact(d) and 'soft 10 steps' in go.describe(d)
    assert 'working' not in go.new_task('different', d)


@pytest.mark.parametrize('extra,expected', [
    ({}, None), ({'estimate': PLAN}, PLAN), ({'choices': [], 'estimate': PLAN}, PLAN),
    ({'choices': [], 'estimate': {}}, None), ({'estimate': dict(PLAN, steps=10**9)}, None),
])
def test_same_calls_and_verified_result(tmp_path, extra, expected):
    srv = FakeResponses([[call('task_event', 1, event='task.progress', summary='Checked', next_action='verify',
                               **extra)], [say('Verified\n[go:complete]')]])
    try:
        a = agent(tmp_path, srv)
        launch(owner(a), 'verify')
        d = go.load(a.h)
        assert len(srv.requests) == d['steps'] == 2 and d['status'] == 'reported'
        assert d.get('working') == expected
    finally:
        srv.close()


def test_large_cached_context_does_not_authorize_another_expensive_call(tmp_path):
    srv = FakeResponses([[say('Work\n[go:continue]')] for _ in range(4)])
    try:
        a = agent(tmp_path, srv)
        app = owner(a)
        go.command(app, 'work', lambda _: None)
        run = app.go_run
        run.begin(a)
        a.context_est = 227000
        a.cfg['context_window'] = 272000
        for i in range(3):
            assert run.step(a)
            a.meta['input_tokens'] += 227000
            a.meta['cached_tokens'] += 220000
        assert not run.step(a)
        run.finish(a)
        d = go.load(a.h)
        assert d['estimated_calls'] == 0 and d['reason'] == 'insufficient_budget_for_context'
        assert d['tokens'] == 681000 and d['total_tokens'] == 750000
    finally:
        srv.close()


def test_user_accepts_report_and_starts_saved_goal_with_fresh_estimate(tmp_path):
    srv = FakeResponses([[say('Verified\n[go:complete]')], [say('Need input\n[go:blocked]')]])
    try:
        a = agent(tmp_path, srv)
        app = owner(a)
        launch(app, 'old')
        with pytest.raises(go.Conflict):
            launch(app, 'new goal')
        assert go.load(a.h)['pending'] == 'new goal'
        launch(app, 'accept-next')
        d = go.load(a.h)
        assert d['objective'] == 'new goal' and d['steps'] == 1 and d['mode'] == 'auto'
        assert 'complete' in go.command(app, 'history', None) and len(srv.requests) == 2
    finally:
        srv.close()


@pytest.mark.parametrize('prefix,mode', [('', 'AUTO'), ('--total-steps 42 ', 'HYBRID'), ('--budget manual ', '')])
def test_first_request_asks_model_to_manage_estimate(tmp_path, prefix, mode):
    srv = FakeResponses([[say('Verified\n[go:complete]')]])
    try:
        a = agent(tmp_path, srv)
        launch(owner(a), prefix + 'verify')
        instructions = srv.requests[0]['instructions']
        assert len(srv.requests) == 1
        if mode:
            assert 'Intelligent ' + mode in instructions and 'your own working budget' in instructions
            assert 'Remaining at start: steps=' + ('42' if mode == 'HYBRID' else '120') in instructions
            assert 'tokens=750000' in instructions and 'reserve_percent' in instructions
        else:
            assert 'your own working budget' not in instructions
    finally:
        srv.close()


@pytest.mark.parametrize('choices', [['unexpected'], None, {}, ''])
def test_progress_rejects_nonempty_or_mistyped_choices(choices):
    from freehand.go.protocol import parse
    assert parse(dict(event='task.progress', summary='Checked', next_action='verify', choices=choices)) is None
