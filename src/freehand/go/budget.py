"""Task policies: a grant is not permission to increase the lifetime ceiling."""
import re
import time
import uuid

HELP = ('/go [--profile economy|balanced|extended] [--budget auto|manual|hybrid] <task> | '
        'status, pause, resume, confirm, cancel, edit, budget, history, clear, help · '
        '--steps N --tokens N --total-steps N --total-tokens N --time 2h --max-usd 5.00')
PROFILES = {'economy': (5, 40, 150000, 1800), 'balanced': (10, 120, 750000, 7200),
            'extended': (20, 300, 3000000, 21600)}
LIMITS = {'--steps': 'step_limit', '--tokens': 'token_limit', '--total-steps': 'total_steps',
          '--total-tokens': 'total_tokens', '--time': 'total_seconds'}


def configure(d, options):
    profile = options.get('--profile', d.get('profile', 'balanced'))
    mode = options.get('--budget', d.get('mode', 'auto'))
    if not isinstance(profile, str) or profile not in PROFILES or mode not in ('manual', 'auto', 'hybrid'):
        raise ValueError(HELP)
    if '--profile' in options or 'profile' not in d:
        _, steps, tokens, seconds = PROFILES[profile]
        for key, value in [('total_steps', steps), ('total_tokens', tokens), ('total_seconds', seconds)]:
            d[key] = min(d.get(key) or value, value) if d.get('custom_' + key) else value
    d.update(profile=profile, mode=mode)
    for key, value in options.items():
        if key in ('--budget', '--profile'):
            continue
        if key == '--max-usd':
            if not re.fullmatch(r'[0-9]{1,8}(?:\.[0-9]{1,6})?', value) or float(value) <= 0:
                raise ValueError(HELP)
            d['max_usd'] = float(value)
            if mode == 'auto':
                d['mode'] = 'hybrid'
            continue
        match = re.fullmatch(r'([0-9]{1,10})([hms]?)', value)
        if not match or key not in LIMITS or (match[2] and key != '--time'):
            raise ValueError(HELP)
        n = int(match[1]) * {'': 1, 's': 1, 'm': 60, 'h': 3600}[match[2]]
        if not 0 < n <= (200 if key == '--steps' else 10**9):
            raise ValueError(HELP)
        d[LIMITS[key]] = n
        d['custom_' + LIMITS[key]] = True
        if mode == 'auto':
            d['mode'] = 'hybrid'
    if d['mode'] == 'manual' or ('--tokens' in options and '--steps' not in options):
        d['step_limit'] = d.get('step_limit') or 20


def new_task(arg, previous=None, *, defaults=None):
    defaults = defaults if defaults is not None and not previous else {}
    if not isinstance(defaults, dict):
        raise ValueError('go settings must be an object')
    options = {}
    while arg.startswith('--'):
        key, _, arg = arg.partition(' ')
        if key == '--':
            break
        value, _, arg = arg.lstrip().partition(' ')
        if key in options:
            raise ValueError(HELP)
        options[key] = value
        arg = arg.strip()
    if not 0 < len(arg.strip()) <= 16000:
        raise ValueError(HELP)
    d = dict(previous or dict(schema_version=2, id=uuid.uuid4().hex, revision=0, steps=0, tokens=0, seconds=0,
                              runs=0, step_limit=None, token_limit=None, tool_calls=0))
    if not previous:
        d.update(created=time.time(), history_limit=defaults.get('history_limit', 50),
                 reserve_percent=defaults.get('reserve_percent', 10),
                 warning=defaults.get('context_warning_percent', 80),
                 critical=defaults.get('context_critical_percent', 90))
        for key, low, high in [('history_limit', 0, 100), ('reserve_percent', 0, 50),
                               ('warning', 1, 99), ('critical', 1, 100)]:
            if type(d[key]) is not int or not low <= d[key] <= high:
                raise ValueError('Invalid go setting: ' + key)
        if d['warning'] >= d['critical']:
            raise ValueError('Context warning must precede critical threshold')
        if defaults.get('history_enabled') is False:
            d['history_limit'] = 0
        options.setdefault('--profile', defaults.get('profile', 'balanced'))
        options.setdefault('--budget', defaults.get('budget_mode', 'auto'))
    configure(d, options)
    if previous:
        from .lifecycle import transition
        transition(d, 'paused')
        for key in ('progress', 'next_action', 'requested_source'):
            d.pop(key, None)
    d.update(objective=arg.strip(), status='paused', reason=None)
    return d


def change_budget(d, arg):
    parts = arg.split()
    options = {}
    if parts and not parts[0].startswith('--'):
        options['--budget'] = parts.pop(0)
        if parts and not parts[0].startswith('--'):
            options['--profile'] = parts.pop(0)
    if len(parts) % 2:
        raise ValueError(HELP)
    options.update(zip(parts[::2], parts[1::2]))
    configure(d, options)


def exhausted(d):
    if d.get('max_usd') and d.get('cost_usd', 0) >= d['max_usd']:
        return 'cost_limit'
    for counter, limit in [('steps', 'total_steps'), ('tokens', 'total_tokens'), ('seconds', 'total_seconds')]:
        if d[limit] is not None and d[counter] >= d[limit]:
            return limit
    return None


def grant(d):
    width = PROFILES[d['profile']][0]
    for key, limit in [('steps', 'total_steps'), ('tokens', 'total_tokens'), ('seconds', 'total_seconds')]:
        if not d[limit]:
            continue
        left = d[limit] - d[key]
        avg = d[key] / max(1, d['steps'])
        if avg:
            width = min(width, max(1, int(left / avg)))
        if left <= d[limit] * d.get('reserve_percent', 10) / 100:
            return 1
        if left <= d[limit] * .30:
            width = min(width, 3)
    return width


def reserve(d):
    if d['mode'] == 'manual':
        return False
    fraction = 1 - d.get('reserve_percent', 10) / 100
    return any(d.get(limit) and d.get(key, 0) >= d[limit] * fraction for key, limit in
               [('steps', 'total_steps'), ('tokens', 'total_tokens'), ('seconds', 'total_seconds'),
                ('cost_usd', 'max_usd')])
