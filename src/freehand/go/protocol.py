"""Task-only events carry observations, never authority to modify limits or accept work."""
EVENTS = {'task.progress': 'active', 'task.continue': 'active', 'task.blocked': 'blocked',
          'task.report': 'reported', 'task.error': 'paused'}
SPEC = {
    'type': 'function', 'name': 'task_event',
    'description': ('During /go, call alone to report concise user-visible progress or a verified result. '
                    'Progress and continue request another step. Blocked, error and report stop the run. '
                    'Do not include secrets or private reasoning.'),
    'parameters': {'type': 'object', 'additionalProperties': False,
                   'properties': {'event': {'type': 'string', 'enum': list(EVENTS)},
                                  'summary': {'type': 'string'}, 'next_action': {'type': 'string'}},
                   'required': ['event', 'summary', 'next_action']},
}


def parse(value):
    if not isinstance(value, dict) or set(value) != {'event', 'summary', 'next_action'}:
        return None
    if not all(isinstance(s, str) and len(s) <= 2000 for s in value.values()):
        return None
    if not value['summary'].strip():
        return None
    return EVENTS.get(value['event'])
