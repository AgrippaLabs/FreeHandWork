import json
import math
import time
from pathlib import Path
from typing import Any

from freehand.runtime.agent import write_json
from .budget import DIMENSIONS, PROFILES
from .lifecycle import STATUSES, transition


def load(directory: Path) -> dict[str, Any] | None:
    try:
        data = json.loads((directory / ".state" / "go.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    return validate(data)


def validate(data):
    from .protocol import valid_choices
    if (not isinstance(data, dict) or not valid_choices(data.get("choices", []))
            or (data.get('status') == 'waiting' and not (data.get('progress') and data.get('run_id')))
            or not isinstance(data.get("objective"), str) or not isinstance(data.get("id"), str)
            or not isinstance(data.get("status"), str) or data["status"] not in STATUSES
            or not all(isinstance(data.get(k), int) for k in ("steps", "tokens"))
            or not isinstance(data.get("seconds"), (int, float))
            or not isinstance(data.get("token_limit"), (int, type(None))) or "token_limit" not in data):
        raise ValueError("Invalid task state. Use /go clear to reset it.")
    if data.get('schema_version', 1) == 1:
        data.update(schema_version=2, mode='manual', profile='balanced', total_steps=None, total_tokens=None,
                    total_seconds=None, revision=0, tool_calls=0, runs=0, reason=None, migrated=True)
    if (data['schema_version'] != 2 or not isinstance(data.get('profile'), str) or data['profile'] not in PROFILES
            or any(not isinstance(data.get(k, 0), (float, int)) or not math.isfinite(data.get(k, 0))
                   or data.get(k, 0) < 0 for k in ('max_usd', 'cost_usd'))
            or any(type(data.get(k, 0)) is not int or not 0 <= data.get(k, 0) <= 100 for k in
                   ('history_limit', 'reserve_percent', 'warning', 'critical'))
            or any(not isinstance(data.get(k) or '', str) for k in ('reason', 'progress', 'next_action', 'pending'))
            or data.get('mode') not in ('manual', 'auto', 'hybrid') or not data['objective'].strip()
            or not math.isfinite(data['seconds']) or data['seconds'] < 0
            or any(type(data.get(k)) is not int or data[k] < 0 for k in
                   ('revision', 'steps', 'tokens', 'runs', 'tool_calls'))
            or any(k not in data or (data[k] is not None and
                   (type(data[k]) is not int or not 1 <= data[k] <= (200 if k == 'step_limit' else 10**9)))
                   for k in ('step_limit', 'token_limit', 'total_steps', 'total_seconds', 'total_tokens'))
            or ((data.get('migrated') or data['mode'] == 'manual') and not data['step_limit'])
            or (not data.get('migrated') and not all(data[k] for k in
                                                     ('total_steps', 'total_seconds', 'total_tokens')))):
        raise ValueError('Invalid task limits. Check /go recover or /go clear.')
    if 'window_start' in data:
        start = data['window_start']
        # Older builds added uptime before subtracting it, losing precision at renewal.
        seconds = start.get('seconds') if isinstance(start, dict) else None
        if type(seconds) in (float, int) and 0 < seconds - data['seconds'] <= 1e-6:
            data['seconds'] = seconds
        if (not isinstance(start, dict) or set(start) != set(DIMENSIONS)
                or any(type(v) not in (int, float) or not 0 <= v <= data[k] for k, v in start.items())):
            raise ValueError('Invalid budget window.')
    forecast = data.get('forecast_tokens', 0)
    if type(forecast) not in (int, float) or not math.isfinite(forecast) or forecast < 0:
        raise ValueError('Invalid token forecast.')
    if 'working' in data:
        w = data['working']
        if (not isinstance(w, dict) or set(w) != set(DIMENSIONS) | {'reserve_percent'}
                or data['mode'] == 'manual' or any(type(v) is not int or v < 1 for v in w.values())
                or w['reserve_percent'] > 50 or any(w[k] > (data[cap] or 0) for k, cap in DIMENSIONS.items())):
            raise ValueError('Invalid working budget. Check /go recover.')
    if (type(data.get('estimate_updates', 0)) is not int or not isinstance(data.get('estimate_log', []), list)
            or len(data.get('estimate_log', [])) > 8):
        raise ValueError('Invalid budget history.')
    queue = data.get('queue', [])
    if not isinstance(queue, list):
        raise ValueError('Invalid task queue.')
    seen = {data['id']}
    for item in queue:
        if not isinstance(item, dict) or any(k in item for k in ('queue', 'pending')):
            raise ValueError('Invalid nested task.')
        validate(item)
        if (item['id'] in seen or item['status'] in ('active', 'complete', 'cancelled')
                or ('queued_goal' in item and not isinstance(item['queued_goal'], str))):
            raise ValueError('Invalid queued task.')
        seen.add(item['id'])
    if queue and queue[0].get('queued_goal') != data.get('pending'):
        raise ValueError('Inconsistent next task.')
    return data


def save(path, data):
    backup = path.parent / 'go' / 'recovery' / 'last-good.json'
    if data.get('migrated') and not data['revision']:
        write_json(backup.with_name('legacy.json'), json.loads(path.read_text('utf8')))
    data['updated'] = time.time()
    data['revision'] += 1
    write_json(path, data)
    write_json(backup, data)


def history(path):
    try:
        items = json.loads((path.parent / 'go' / 'history.json').read_text('utf8'))
    except FileNotFoundError:
        return []
    if not isinstance(items, list) or not all(isinstance(x, dict) and {'id', 'status', 'objective', 'tokens'}
                                              <= x.keys() for x in items):
        raise ValueError('Invalid task history')
    return items


def archive(path, data):
    limit = data.get('history_limit', 50)
    if not limit:
        return
    item = {key: data.get(key) for key in ('id', 'objective', 'status', 'reason', 'steps', 'tokens',
                                         'seconds', 'created', 'progress')}
    item['ended'] = time.time()
    items = [item] + [x for x in history(path) if x['id'] != item['id']]
    write_json(path.parent / 'go' / 'history.json', items[:limit])


def recover(path):
    try:
        current = load(path.parent.parent)
    except ValueError:
        current = None
    if current:
        raise ValueError('Current task is valid. Use /go status.')
    backup = path.parent / 'go' / 'recovery' / 'last-good.json'
    if not backup.is_file():
        raise ValueError('No task backup.')
    data = validate(json.loads(backup.read_text('utf8')))
    if data['status'] == 'active':
        transition(data, 'interrupted', 'Verify last action before /go resume')
    save(path, data)
    return data
