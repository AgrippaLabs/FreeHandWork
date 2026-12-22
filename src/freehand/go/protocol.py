"""Task-only events carry observations, never authority to modify limits or accept work."""
EVENTS = {'task.waiting': 'waiting', 'task.progress': 'active',
          'task.continue': 'active', 'task.blocked': 'blocked',
          'task.report': 'reported', 'task.error': 'paused'}
SPEC = {
    'type': 'function', 'name': 'task_event',
    'description': ('During /go, call alone to report concise user-visible progress or a verified result. '
                    'Progress and continue request another step. Blocked, error and report stop the run. '
                    'For user input, task.waiting stops until answered. Put the question in summary, '
                    'optionally supply short choices; free text is always available. '
                    'Do not include secrets or private reasoning. For AUTO/HYBRID, include a soft estimate with '
                    'normal progress when useful; no separate planning turn. Set cumulative steps, tokens and '
                    'seconds for the objective, then revise only changed fields. Reserve is for verification.'),
    'parameters': {'type': 'object', 'additionalProperties': False,
                   'properties': {'choices': {'type': 'array', 'items': {'type': 'string'}},
                                  'estimate': {'type': 'object', 'additionalProperties': False,
                                               'properties': {key: {'type': 'integer'} for key in
                                                              ('steps', 'tokens', 'seconds', 'reserve_percent')}},
                                  'event': {'type': 'string', 'enum': list(EVENTS)},
                                  'summary': {'type': 'string'}, 'next_action': {'type': 'string'}},
                   'required': ['event', 'summary', 'next_action']},
}


def valid_choices(items):
    return (isinstance(items, list) and len(items) <= 20
            and all(isinstance(s, str) and s.strip() and len(s) <= 200 and s.isprintable() for s in items))


def parse(value):
    if not isinstance(value, dict):
        return None
    if set(value) - {'estimate', 'choices'} != {'event', 'summary', 'next_action'}:
        return None
    choices = value.get('choices', [])
    if not valid_choices(choices) or (choices and value['event'] != 'task.waiting'):
        return None
    if not all(isinstance(s, str) and len(s) <= 2000 for k, s in value.items()
               if k not in ('estimate', 'choices')):
        return None
    if not value['summary'].strip():
        return None
    return EVENTS.get(value['event'])
