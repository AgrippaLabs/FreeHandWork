"""Task policies: a grant is not permission to increase the lifetime ceiling."""
import re
import time
import uuid

HELP = ('/go [--profile economy|balanced|extended] [--budget auto|manual|hybrid] <task> | '
        'status, pause, resume, answer <text>, pick N, confirm, cancel, edit, budget, history, clear, help · '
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
        d.pop('working', None)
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
    if d['mode'] == 'manual':
        d.pop('working', None)
    elif d.get('working'):
        for key, limit in DIMENSIONS.items():
            d['working'][key] = min(d['working'][key], d[limit])


def exhausted(d):
    if d.get('max_usd') and d.get('cost_usd', 0) >= d['max_usd']:
        return 'cost_limit'
    for counter, limit in [('steps', 'total_steps'), ('tokens', 'total_tokens'), ('seconds', 'total_seconds')]:
        if d[limit] is not None and d[counter] >= d[limit]:
            return limit
    return None


def window_size(d, counter, limit):
    start = d.get('window_start', {}).get(counter, 0)
    return d[limit] - start


def grant(d):
    width = PROFILES[d['profile']][0]
    w = d.get('working') if d['mode'] != 'manual' else None
    if w:
        for key in DIMENSIONS:
            remaining = w[key] - d[key]
            if remaining <= w[key] * w['reserve_percent'] / 100:
                return 1
            average = d[key] / max(1, d['steps'])
            if average:
                width = min(width, max(1, int(remaining / average)))
        width = min(width, w['steps'] - d['steps'])
    for key, limit in [('steps', 'total_steps'), ('tokens', 'total_tokens'), ('seconds', 'total_seconds')]:
        if not d[limit]:
            continue
        left = d[limit] - d[key]
        avg = d[key] / max(1, d['steps'])
        if avg:
            width = min(width, max(1, int(left / avg)))
        size = window_size(d, key, limit)
        if left <= size * d.get('reserve_percent', 10) / 100:
            return 1
        if left <= size * .30:
            width = min(width, 3)
    return width


def reserve(d):
    if d['mode'] == 'manual':
        return False
    fraction = d.get('reserve_percent', 10) / 100
    return any(d.get(limit) and d[limit] - d.get(key, 0) <= window_size(d, key, limit) * fraction
               for key, limit in
               [('steps', 'total_steps'), ('tokens', 'total_tokens'), ('seconds', 'total_seconds'),
                ('cost_usd', 'max_usd')])


# Working estimates are cumulative targets, not authorization to spend past a configured ceiling.
DIMENSIONS = {'steps': 'total_steps', 'tokens': 'total_tokens', 'seconds': 'total_seconds'}


def estimate(data, action, values):
    if data['mode'] == 'manual':
        raise ValueError('Manual budget is fixed.')
    if action not in ('budget_request', 'budget_adjust', 'budget_reserve') or not isinstance(values, dict):
        raise ValueError('Invalid estimate action or object.')
    old = data.get('working', {})
    if (action == 'budget_request') == bool(old):
        raise ValueError('Request once, then adjust.')
    if action == 'budget_reserve' and set(values) != {'reserve_percent'}:
        raise ValueError('Expected reserve_percent only.')
    if not values or set(values) - (set(DIMENSIONS) | {'reserve_percent'}):
        raise ValueError('Unknown working limit.')
    proposed = dict(old)
    for key, value in values.items():
        if type(value) is not int or not 1 <= value <= (50 if key == 'reserve_percent' else 10**9):
            raise ValueError('Expected positive integers, reserve 1 to 50%.')
        if key in DIMENSIONS:
            cap = data.get(DIMENSIONS[key])
            if not cap or value > cap:
                raise ValueError('Working estimate exceeds hard limit: ' + key)
        proposed[key] = value
    if not set(DIMENSIONS) <= proposed.keys():
        raise ValueError('Set steps, tokens and seconds on the first request.')
    proposed.setdefault('reserve_percent', data.get('reserve_percent', 10))
    data['working'] = proposed
    data['estimate_updates'] = data.get('estimate_updates', 0) + 1
    data['estimate_log'] = (data.get('estimate_log', []) + [dict(proposed, at_step=data['steps'])])[-8:]


def working_label(d):
    w = d.get('working')
    if not w or d['mode'] == 'manual':
        return ''
    fraction = max(d[key] / w[key] for key in DIMENSIONS)
    phase = 'review estimate' if fraction >= 1 else 'reserve' if fraction >= 1 - w['reserve_percent'] / 100 else 'work'
    return (f"soft {w['steps']} steps/{w['tokens']} tokens/{w['seconds']}s · reserve {w['reserve_percent']}%"
            f" · {phase}")


def remaining_calls(data, context):
    """Estimate using total input (including cached tokens), not the monetary cost."""
    if not data.get('total_tokens') or not context or context <= 0:
        return None
    cost = max(context, data['tokens'] / max(1, data['steps']))
    return max(0, int((data['total_tokens'] - data['tokens']) / cost))


def renewal(d):
    """Quote a fresh profile window without moving explicit lifetime ceilings."""
    from .lifecycle import WAITING
    if (d['status'] not in WAITING or d['mode'] == 'manual' or d.get('usage_unknown')
            or exhausted(d) == 'cost_limit'):
        return None
    forecast = max(d.get('forecast_tokens', 0), d['tokens'] / max(1, d['steps']))
    if not exhausted(d) and (not d['total_tokens'] or d['tokens'] + forecast <= d['total_tokens']):
        return None
    limits = {}
    for (counter, key), amount in zip(DIMENSIONS.items(), PROFILES[d['profile']][1:]):
        cap = d[key]
        if cap is None:
            return None
        if not d.get('custom_' + key):
            cap = min(10**9, int(d[counter]) + amount)
        if cap <= d[counter]:
            return None
        limits[key] = cap
    if d['tokens'] + forecast > limits['total_tokens']:
        return None
    if not any(value > d[key] for key, value in limits.items()):
        return None
    return limits
