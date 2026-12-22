"""Explicit, session-local tasks for the interactive clients. Never start work on session load."""
from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
import time
from typing import Any
import uuid

from freehand.runtime.agent import SessionBusy, write_json
from .budget import HELP, change_budget, estimate, exhausted, grant, new_task, reserve, working_label
from .budget import remaining_calls, renewal
from .protocol import SPEC, parse
from .lifecycle import TERMINAL, actions, transition
from .queue import attach, entries, move, siblings
from .storage import archive, history, load, save

INSTRUCTIONS = """
This request is a /go task. Work toward the full objective in the user's message. Verify the result before claiming
success. Use tools as usual. When replying without a tool call, explain the result or remaining work, then end with
one separate line: [go:complete] if verified, [go:continue] to continue automatically, or [go:blocked] if progress
requires the user or a change outside your control. Stop and ask rather than guessing permissions. Do not use these
markers for ordinary conversations. Only the current request is in task mode.
"""


class Conflict(ValueError):
    """The objective is safely staged; clients must not restore a duplicate draft."""


def question(data):
    options = [f'{i}. {label}' for i, label in enumerate(data.get('choices', []), 1)]
    hint = '/go pick N or ' if options else ''
    return '\n'.join([data['progress'], *options, hint + '/go answer <text>'])


def describe(data: dict[str, Any] | None, *, running: bool = False, limits_only: bool = False) -> str:
    if not data:
        return HELP
    status = data['status']
    if status == 'active' and not running:
        status = 'interrupted · paused · verify last action before /go resume'
    elif status == 'reported':
        status = 'model reported completion · /go confirm or /go resume'
    if not limits_only and data.get('pending'):
        choice = '/go accept-next or ' if data['status'] == 'reported' else ''
        action = 'start-next' if data['status'] in TERMINAL else 'replace'
        status += f" · next: {data['pending']} · {choice}/go {action} or /go discard-next"
    if not limits_only and data.get('queue'):
        status += f" · {len(data['queue'])} saved · /go queue"
    reason = data.get('reason') or ''
    if working_label(data):
        reason += ' · ' + working_label(data)
    if not limits_only and data.get('progress'):
        reason += ' · ' + (question(data) if status == 'waiting' else data['progress'])
    if not limits_only and data.get('next_action'):
        reason += ' · next action: ' + data['next_action']
    if data.get('estimated_calls') is not None:
        reason += f" · ~{data['estimated_calls']} calls left at current context"
    if data.get('usage_unknown'):
        reason += ' · usage unavailable; verify charges before /go cancel and starting a new task'
    if data.get('cost_known') and not data.get('usage_unknown'):
        reason += f" · estimated ${data.get('cost_usd', 0):.4f}"
    if not limits_only:
        reason += telemetry(data)
    if data.get('max_usd'):
        reason += f" · cost limit ${data['max_usd']}"
    if reserve(data):
        reason += ' · completion reserve'
    if exhausted(data):
        reason += ' · change /go budget before resuming'
    return (f"/go · {status} · {reason} · {data['mode'].upper()} {data['profile']}"
            f" · {data['steps']} steps / {data['total_steps'] or '-'} · {data['tool_calls']} tools"
            f" · {data['tokens']:,} tokens / {data['total_tokens'] or '-'} · {int(data['seconds'])}s"
            f" / {data['total_seconds'] or '-'}s · context {data.get('context', '?')}"
            f" · per run: {data['step_limit'] or 'auto'} steps, {data['token_limit'] or 'auto'} tokens"
            f" · {data.get('source', 'source not set')}" + ('' if limits_only else ' · ' + data['objective']))


def telemetry(data):
    total = data.get('input_tokens', 0)
    cached = data.get('cached_tokens', 0)
    text = f" · in {total:,} · out {data.get('output_tokens', 0):,}"
    if total:
        text += f" · cached {cached:,} ({cached / total:.1%}) · uncached {max(0, total - cached):,}"
    if 'window_start' in data:
        start = data['window_start']
        text += (f" · current window {data['steps'] - start['steps']} steps, "
                 f"{data['tokens'] - start['tokens']:,} tokens, {int(data['seconds'] - start['seconds'])}s")
    if 'payload_bytes' in data:
        text += f" · request bodies {data['payload_bytes']:,} B"
    if data.get('last_call'):
        last = data['last_call']
        text += f" · last {last['transport']}/{last['mode']}"
        if last['payload_bytes'] is not None:
            text += f" {last['payload_bytes']:,} B"
    if data.get('first_delta_ms') is not None:
        text += f" · first delta {data['first_delta_ms']} ms"
    if data.get('resume_call'):
        call = data['resume_call']
        text += f" · resume {call['ms']} ms, {call['tokens']:,} tokens"
    return text


def create(arg):
    from freehand.session import read_settings
    return new_task(arg, defaults=read_settings().get('go', {}))


def command(owner: Any, arg: str, start: Any, *, locked: bool = False,
            replacement: str | None = None, question_id: str | None = None) -> str:
    """Both clients use the same commands; no text from history can start a task."""
    answer = None
    arg = arg.strip()
    run = getattr(owner, "go_run", None)
    if arg == 'help':
        return HELP
    if arg in ('', 'status', 'budget'):
        if run is not None:
            return describe(run.data, running=True)
        current = load(owner.dir)
        if current and current["status"] == "active" and not owner.busy and not locked:
            try:
                with owner.agent._session_lock():
                    current = load(owner.dir)
                    if current and current['status'] == 'active':
                        transition(current, 'interrupted', 'paused · verify last action before /go resume')
                        save(owner.dir / '.state' / 'go.json', current)
                    return describe(current)
            except SessionBusy:
                return describe(load(owner.dir), running=True)
        return describe(current)
    if owner.busy and not locked:
        if arg == "pause" and run is not None:
            owner.interrupt()
            return "Pausing /go…"
        raise ValueError("Wait for the current turn to finish or stop it first.")
    path = owner.dir / ".state" / "go.json"
    try:
        with nullcontext() if locked else owner.agent._session_lock():
            if arg == "clear":
                try:
                    current = load(owner.dir)
                except ValueError:
                    current = None  # Clear remains available for an unreadable state file.
                if current and (current.get('queue') or current.get('pending')):
                    raise ValueError('Saved tasks remain. Select or finish them with /go queue before clearing.')
                for name in ('last-good.json', 'legacy.json'):
                    (path.parent / 'go' / 'recovery' / name).unlink(missing_ok=True)
                path.unlink(missing_ok=True)
                return "Task cleared. Conversation kept."
            if arg == 'history':
                return '\n'.join(f"{i}. {item['status']} · {item['tokens']} tokens · {item['objective']}"
                                 for i, item in enumerate(history(path), 1)) or 'No archived tasks.'
            if arg.startswith('history '):
                items = history(path)
                parts = arg.split()
                if len(parts) != 3 or not parts[2].isascii() or not parts[2].isdigit():
                    raise ValueError('Use /go history show|delete|copy N')
                n = int(parts[2])
                if not 1 <= n <= len(items):
                    raise ValueError('Unknown history entry')
                entry = items[n - 1]
                if parts[1] == 'delete':
                    items.pop(n - 1)
                    write_json(path.parent / 'go' / 'history.json', items)
                    return 'History entry removed.'
                if parts[1] == 'show':
                    return f"{entry['status']} · {entry['objective']} · {entry.get('progress') or ''}"
                if parts[1] != 'copy':
                    raise ValueError('Use /go history show|delete|copy N')
                arg = '-- ' + entry['objective']
            if arg == 'recover':
                from .storage import recover
                return describe(recover(path))
            data = load(owner.dir)
            expected = data.copy() if data else None
            verb, _, value = arg.partition(' ')
            if arg == 'queue':
                if not data:
                    return 'No tasks.'
                rows = [f"{data['id']} [selected: {data['status']}] {data['objective']}"]
                rows.extend(f'{key} {label}' for key, label in entries(data))
                if data.get('pending') and not data.get('queue'):
                    rows.append('Next: ' + data['pending'])
                return '\n'.join(rows)
            if verb in ('switch', 'prioritize'):
                if not data:
                    raise ValueError('No tasks.')
                data = move(data, verb, value.strip())
                save(path, data)
                return describe(data)
            if verb in ('answer', 'pick'):
                if not data or data['status'] != 'waiting':
                    raise ValueError('No question pending.')
                if question_id is not None and question_id != data['run_id']:
                    raise ValueError('Question changed. Check /go status.')
                answer = value.strip()
                if verb == 'pick':
                    choices = data.get('choices', [])
                    index, _, identity = answer.partition(' ')
                    if identity and identity != data['run_id']:
                        raise ValueError('Question changed. Check /go status.')
                    if not index.isdecimal() or len(index) > 2 or not 1 <= int(index) <= len(choices):
                        raise ValueError('Choose a listed number or use /go answer <text>.')
                    answer = choices[int(index) - 1]
                if not answer:
                    raise ValueError('Use /go answer <text>.')
                arg = 'resume'
            if arg == 'accept-source':
                if not data or not data.get('requested_source') or data['status'] != 'blocked':
                    raise ValueError('No source change to accept.')
                data['source'] = data.pop('requested_source')
                transition(data, 'paused')
                save(path, data)
                return describe(data) + ' · /go resume'
            if arg in ('confirm', 'cancel', 'pause', 'discard-next'):
                if not data or (data['status'] in TERMINAL and arg != 'discard-next'):
                    raise ValueError('No unfinished task.')
                if arg == 'confirm' and data['status'] != 'reported':
                    raise ValueError('Only a task reported finished can be confirmed.')
                if arg == 'discard-next':
                    if not data.get('pending'):
                        raise ValueError('No queued goal.')
                    attach(data, data.get('queue', [])[1:])
                elif arg != 'pause' or data['status'] == 'active':
                    transition(data, {'confirm': 'complete', 'cancel': 'cancelled', 'pause': 'paused'}[arg])
                    if data['status'] in TERMINAL:
                        archive(path, data)
                save(path, data)
                return describe(data)
            if arg == 'renew':
                limits = renewal(data) if data and not locked else None
                if not limits:
                    raise ValueError('AUTO renewal unavailable. Review /go budget.')
                data['window_start'] = {key: data[key] for key in ('steps', 'tokens', 'seconds')}
                data.update(limits)
                data.pop('working', None)
                data['estimated_calls'] = remaining_calls(data, data.get('forecast_tokens', 0))
                if data['status'] != 'budget_limited':
                    save(path, data)
                    return describe(data)
                arg = 'resume'
            if arg == 'resume' or arg.startswith(('edit ', 'budget ')) or arg == 'edit':
                if not data or data['status'] in TERMINAL:
                    raise ValueError('No unfinished task. ' + HELP)
                if arg != 'resume':
                    if arg.startswith('budget '):
                        change_budget(data, arg[7:])
                    else:
                        data = new_task(arg[4:].strip(), data)
                    save(path, data)
                    return describe(data) + ' · /go resume'
                if data['status'] == 'waiting' and answer is None:
                    raise ValueError(question(data))
                if data.get('usage_unknown') and (data['total_tokens'] or data['token_limit'] or data.get('max_usd')):
                    raise ValueError('Unknown prior usage. Review charges before cancelling or replacing the task.')
                if exhausted(data):
                    raise ValueError(f'{exhausted(data)} exhausted. Change /go budget explicitly.')
            elif arg in ('accept-next', 'replace', 'start-next'):
                if replacement is not None:
                    if arg != 'replace' or not data or data['status'] in TERMINAL:
                        raise ValueError('No unfinished task to replace.')
                    if data.get('pending') and data['pending'] != replacement:
                        raise ValueError('Different goal queued. Check /go status before replacing.')
                    data['pending'] = replacement
                if not data or not data.get('pending'):
                    raise ValueError('No pending objective.')
                if (arg == 'start-next') != (data['status'] in TERMINAL):
                    raise ValueError('Check /go status before starting the pending task.')
                if arg == 'accept-next' and data['status'] != 'reported':
                    raise ValueError('Only reported tasks can be accepted.')
                if replacement and not expected.get('pending'):
                    data = attach(create(replacement), siblings(expected, create))
                else:
                    items = siblings(data, create)
                    data = attach(items[0], items[1:])
                    data.pop('queued_goal', None)
                if arg != 'start-next':
                    data['previous_outcome'] = 'complete' if arg == 'accept-next' else 'cancelled'
            else:
                candidate = create(arg)
                if data and data['status'] not in TERMINAL:
                    items = siblings(data, create)
                    items.append(dict(candidate, queued_goal=arg))
                    attach(data, items)
                    save(path, data)
                    raise Conflict(describe(data) + ' · /go resume to keep working')
                data = attach(candidate, siblings(data, create))
    except SessionBusy as exc:
        if arg == 'pause':
            current = load(owner.dir)
            if current and current['status'] == 'active' and current.get('run_id'):
                write_json(path.parent / 'go' / 'pause.json', {'run_id': current['run_id']})
                return 'Pause requested at the next step boundary.'
        raise ValueError(str(exc)) from None
    owner.go_run = Run(path, data, expected)
    try:
        start(data["objective"] if answer is None else answer)
    except BaseException:
        owner.go_run = None
        raise
    return ""


class Run:
    @property
    def instructions(self):
        d = self.data
        if d['mode'] == 'manual':
            return INSTRUCTIONS
        remaining = ', '.join(f"{key}={max(0, int(d['total_' + key] - d[key]))}"
                              for key in ('steps', 'tokens', 'seconds'))
        return (INSTRUCTIONS + f"\nIntelligent {d['mode'].upper()}: at the start, assess the objective and manage "
                "your own working budget. Estimate cumulative steps, tokens (including repeated context), active "
                "seconds and a verification reserve_percent (1-50). Reuse and revise existing estimates on resume. "
                "Include estimate in your first normal task.progress or task.continue event; do not spend a call "
                "solely on planning. Adjust with progress as needs change. Never raise hard limits. "
                f"Remaining at start: {remaining}. Used: steps={d['steps']}, tokens={d['tokens']}, "
                f"seconds={int(d['seconds'])}. Context: {d.get('context', 'unknown')}. "
                f"Per-run steps={d['step_limit'] or '-'}, tokens={d['token_limit'] or '-'}. "
                f"Cost ceiling USD={d.get('max_usd', '-')}. {working_label(d)}\n")

    event_spec = SPEC
    event_stop = None

    def event(self, args):
        status = parse(args)
        estimate_error = None
        if status and args.get('estimate', {}) != {}:
            try:
                if status not in ('active', 'waiting'):
                    raise ValueError('Estimates require progress, continue or waiting.')
                action = 'budget_adjust' if self.data.get('working') else 'budget_request'
                estimate(self.data, action, args['estimate'])
                self.until = self.data['steps']
            except ValueError as exc:
                estimate_error = str(exc)
                if status not in ('active', 'waiting'):
                    status = None
        if status is None:
            self.status = 'paused'
            self.data['reason'] = 'protocol_invalid'
            self.event_stop = estimate_error or 'Invalid task event. Check /go status.'
        else:
            self.data['progress'] = args['summary']
            self.data['next_action'] = args['next_action']
            if status != 'active':
                self.status = status
                self.data['reason'] = args['event'] if status != 'reported' else None
                self.event_stop = args['summary']
                if status == 'waiting':
                    self.data['choices'] = args.get('choices', [])
                    self.event_stop = question(self.data)
                    if estimate_error:
                        self.event_stop += f'\nEstimate ignored: {estimate_error}'
        self.persist()
        if self.event_stop:
            return self.event_stop
        label = working_label(self.data) or 'Progress recorded.'
        if estimate_error:
            label += f' Estimate ignored: {estimate_error}'
        calls = self.data.get('estimated_calls')
        if calls is not None and calls <= 3:
            label += f' ~{calls} calls left; preserve progress and report before the limit.'
        return label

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
        if self.expected and self.expected['id'] != self.data['id'] and self.expected['status'] not in TERMINAL:
            old = self.expected.copy()
            transition(old, self.data.pop('previous_outcome'))
            archive(self.path, old)
        self.started = time.monotonic()
        self.tokens = self.usage(agent)
        self.baseline = agent.meta.copy()
        self.first_call = True
        self.tools = agent.meta.get('tool_calls', 0)
        self.data.pop('choices', None)
        self.data.pop('requested_source', None)
        if self.data['status'] == 'active':
            transition(self.data, 'interrupted')
        transition(self.data, 'active')
        self.data.update(runs=self.data['runs'] + 1, run_id=uuid.uuid4().hex)
        self.until = self.data['steps']
        self.account(agent)
        save(self.path, self.data)

    def persist(self):
        current = load(self.path.parent.parent)
        if not current or any(current.get(k) != self.data.get(k) for k in ('id', 'revision', 'run_id')):
            raise SessionBusy('Task changed during execution. Check /go status.')
        save(self.path, self.data)

    def authorize(self, provider, kind):
        source = f'{provider}/{kind}'
        if 'source' not in self.data:
            self.data['source'] = source
            self.persist()
        if source != self.data['source']:
            self.status = 'blocked'
            self.data['requested_source'] = source
            self.data['reason'] = f"{self.data['source']} -> {source} · review before /go accept-source"
            return False
        return True

    def stop_reason(self, status):
        if status == 'context_full':
            self.status = 'context_limited'
        if status not in ('done', 'replied') and not self.data.get('reason'):
            self.data['reason'] = status

    def checkpoint(self, agent, usage):
        size = getattr(agent, '_payload_bytes', None)
        if size is not None:
            self.data['payload_bytes'] = self.data.get('payload_bytes', 0) + size
        self.data['first_delta_ms'] = getattr(agent, '_first_delta_ms', None)
        self.data['last_call'] = dict(transport=getattr(agent, '_last_transport', 'unknown'),
                                      mode=getattr(agent, '_input_mode', 'unknown'), payload_bytes=size)
        if self.first_call and self.data['runs'] > 1:
            self.data['resume_call'] = dict(ms=round((time.monotonic() - self.started) * 1000),
                                            tokens=max(0, self.usage(agent) - self.tokens),
                                            **self.data['last_call'])
        self.first_call = False
        if not usage or not all(isinstance(usage.get(k), int) for k in ('input_tokens', 'output_tokens')):
            self.data['usage_unknown'] = True
        self.account(agent)
        self.persist()

    def account(self, agent: Any) -> None:
        d = self.data
        d['tokens'] = self.initial['tokens'] + max(0, self.usage(agent) - self.tokens)
        d['tool_calls'] = self.initial['tool_calls'] + max(0, agent.meta.get('tool_calls', 0) - self.tools)
        for key in ('input_tokens', 'output_tokens', 'cached_tokens', 'reasoning_tokens', 'cost_usd'):
            delta = max(0, agent.meta.get(key, 0) - self.baseline.get(key, 0))
            d[key] = self.initial.get(key, 0) + delta
        d['cost_known'] = self.initial.get('cost_known', True) and agent.meta.get('cost_known', False)
        d['seconds'] = self.initial['seconds'] + (time.monotonic() - self.started)
        window = int(agent.cfg.get('context_window') or 0)
        used = getattr(agent, 'context_est', None) or agent.meta.get('last_context_tokens') or 0
        self.full = bool(window and used >= window)
        d['estimated_calls'] = remaining_calls(d, used)
        self.context_used = used
        if window:
            percent = used * 100 / window
            level = ' warning' if percent >= d.get('warning', 80) else ''
            if percent >= d.get('critical', 90):
                level = ' critical'
            d['context'] = f'~{percent:.0f}%' + level
            if level:
                d['context'] += '; consider shortening history before continuing'
        else:
            d.pop('context', None)

    def step(self, agent: Any) -> bool:
        self.account(agent)
        d = self.data
        import json
        pause = self.path.parent / 'go' / 'pause.json'
        try:
            request = json.loads(pause.read_text('utf8'))
        except FileNotFoundError:
            request = None
        if request is not None:
            pause.unlink(missing_ok=True)
            if isinstance(request, dict) and request.get('run_id') == d['run_id']:
                self.status = 'paused'
                d['reason'] = 'user_pause'
                return False
        reason = exhausted(d)
        if d.get('max_usd') and (not d['cost_known'] or not agent._rates(0)):
            reason = 'cost_unknown'
        if d.get('usage_unknown') and (d['total_tokens'] or d['token_limit'] or d.get('max_usd')):
            reason = 'usage_unknown'
        forecast = max(self.context_used, d['tokens'] / max(1, d['steps']))
        d['forecast_tokens'] = forecast
        if not reason and d['total_tokens'] and d['tokens'] + forecast > d['total_tokens']:
            reason = 'insufficient_budget_for_context'
        if d['token_limit'] and d['tokens'] - self.initial['tokens'] + forecast > d['token_limit']:
            reason = reason or 'token_limit'
        for counter, limit in [('steps', 'step_limit'), ('tokens', 'token_limit')]:
            if d[limit] and d[counter] - self.initial[counter] >= d[limit]:
                reason = reason or limit
        if reason or self.full:
            self.status = 'budget_limited' if reason else 'context_limited'
            d['reason'] = reason or 'context_limit'
            return False
        if d.get('working') or self.until <= d['steps']:
            self.until = d['steps'] + (d['step_limit'] if d['mode'] == 'manual' else grant(d))
            d['grant_until'] = min(self.until, d['total_steps'] or self.until)
        d['steps'] += 1
        self.persist()
        return True

    def reply(self, text: str) -> bool:
        marker = text.rstrip().split("\n")[-1].strip()
        if marker == "[go:continue]":
            return True
        self.data['reason'] = 'protocol_missing' if marker not in ('[go:complete]', '[go:blocked]') else None
        if marker in ("[go:complete]", "[go:blocked]"):
            self.status = "reported" if marker == "[go:complete]" else "blocked"
        return False

    def finish(self, agent: Any) -> None:
        self.account(agent)
        if self.status == 'paused' and not self.data.get('reason'):
            self.data['reason'] = 'interrupted · verify last action'
        transition(self.data, self.status, self.data.get('reason'))
        self.persist()


def compact(data):
    cap = data['total_tokens']
    used = f"{data['tokens'] / cap:.0%}" if cap else f"{data['tokens']:,} tokens"
    soft = ' · ' + working_label(data) if working_label(data) else ''
    if data.get('estimated_calls') is not None:
        soft += f" · ~{data['estimated_calls']} calls left"
    return (f"/go {data['mode'].upper()} · {data['steps']} steps · budget {used}"
            f" · context {data.get('context', '?')} · {int(data['seconds'])}s{soft}")


DECISIONS = {
    'accept-next': 'Accept report and start queued task', 'replace': 'Replace current task with queued task',
    'discard-next': 'Discard queued task', 'start-next': 'Start queued task', 'confirm': 'Accept report',
    'resume': 'Resume current task', 'cancel': 'Cancel current task', 'edit': 'Edit goal',
    'budget': 'Adjust budget', 'history': 'Show history', 'answer': 'Write an answer',
    'accept-source': 'Accept requested source',
}


def card(owner):
    try:
        data = owner.go_run.data.copy() if owner.go_run else load(owner.dir)
    except (ValueError, OSError):
        return {'title': 'Invalid task state', 'detail': 'Check /go recover or /go clear.', 'actions': []}
    if not data or (data['status'] in TERMINAL and not data.get('pending') and not data.get('queue')):
        return None
    active = bool(owner.go_run or (getattr(owner, 'elsewhere', False) and data['status'] == 'active'))
    panel = dict(title=compact(data), detail=describe(data, running=active),
                 actions=actions(data, active, owner.busy, exhausted(data)))
    if not active and not owner.busy and data.get('queue'):
        panel['labels'] = {}
        for index, (identity, label) in enumerate(entries(data)):
            panel['labels']['switch ' + identity] = 'Select ' + label
            if index:
                panel['labels']['prioritize ' + identity] = 'Move first: ' + label
        panel['actions'].extend(panel['labels'])
    if panel['actions'] and not active:
        panel['decision'] = [data.get('run_id'), data['status'], data.get('pending')]
        if data.get('queue'):
            panel['decision'].append([data['id'], *[item['id'] for item in data['queue']]])
        labels = panel.setdefault('labels', {})
        limits = renewal(data)
        if limits:
            panel['actions'].insert(0, 'renew')
            title = 'Renew AUTO and resume' if data['status'] == 'budget_limited' else 'Renew AUTO only'
            labels['renew'] = (f"{title}: lifetime limits {limits['total_steps']} steps, "
                               f"{limits['total_tokens']:,} tokens, {limits['total_seconds']}s")
        labels.update({a: DECISIONS.get(a, a) for a in panel['actions'] if a not in labels})
    if 'answer' in panel['actions']:
        panel.update(choices=data.get('choices', []), question_id=data['run_id'], question=data['progress'])
    return panel
