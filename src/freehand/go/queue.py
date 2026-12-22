"""Keep the selected task and its siblings in one session-locked state file."""
from .lifecycle import TERMINAL, transition


def attach(data, items):
    data.pop('pending', None)
    data.pop('queue', None)
    if items:
        data['queue'] = items
        # Legacy next commands must never discard an already-started task.
        if 'queued_goal' in items[0]:
            data['pending'] = items[0]['queued_goal']
    return data


def siblings(data, create):
    if not data:
        return []
    if data.get('pending') and not data.get('queue'):
        goal = data['pending']
        return [dict(create(goal), queued_goal=goal)]
    return [item.copy() for item in data.get('queue', [])]


def move(data, action, identity):
    items = list(data.get('queue', []))
    selected = next((item for item in items if item['id'] == identity), None)
    if not selected:
        raise ValueError('Task not found. Check /go queue.')
    items.remove(selected)
    if action == 'prioritize':
        return attach(data, [selected] + items)
    if data['status'] not in TERMINAL:
        if data['status'] == 'active':
            transition(data, 'interrupted', 'Verify last action before /go resume')
        items.append(attach(data, []))
    selected.pop('queued_goal', None)
    return attach(selected, items)


def entries(data):
    for item in data.get('queue', []):
        state = 'queued' if 'queued_goal' in item else item['status']
        yield item['id'], f"[{state}] {item['objective'][:80]}"
