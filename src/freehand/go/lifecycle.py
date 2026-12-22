"""A task can be accepted by the user only after an explicit report."""
TERMINAL = frozenset({'complete', 'cancelled'})
WAITING = frozenset({'waiting', 'paused', 'reported', 'blocked', 'usage_limited', 'budget_limited',
                     'context_limited', 'interrupted', 'failed'})
STATUSES = WAITING | TERMINAL | {'active'}
TRANSITIONS = {state: {'active', 'paused', 'cancelled'} for state in WAITING}
TRANSITIONS['reported'].add('complete')
TRANSITIONS['active'] = WAITING | {'cancelled'}


def transition(data, target, reason=None):
    current = data['status']
    if target not in TRANSITIONS.get(current, ()):
        raise ValueError(f'Cannot change task from {current} to {target}. Check /go status.')
    data.update(status=target, reason=reason)


def actions(data, active, busy, limited):
    if active:
        return ['pause']
    if busy:
        return []
    if data['status'] in TERMINAL:
        return ['start-next', 'discard-next'] if data.get('pending') else []
    result = []
    if data.get('requested_source') and data['status'] == 'blocked':
        result.append('accept-source')
    if data['status'] == 'reported':
        result.append('confirm')
    if data.get('pending'):
        if data['status'] == 'reported':
            result.append('accept-next')
        result.extend(['replace', 'discard-next'])
    if not limited and not data.get('usage_unknown'):
        result.append('answer' if data['status'] == 'waiting' else 'resume')
    return result + ['edit', 'budget', 'history', 'cancel']
