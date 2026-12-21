"""Recognize direct user requests only, never expanded commands or assistant text."""
import re

_START = re.compile(
    r'(?:запусти|включи|начни)\s+режим\s+/?go\b|(?:start|enable)\s+/?go\s+mode\b', re.I)
_ACTIONS = {
    'поставь задачу на паузу': 'pause', 'приостанови задачу': 'pause', 'pause the task': 'pause',
    'продолжай выполнение задачи': 'resume', 'продолжи выполнение задачи': 'resume', 'resume the task': 'resume',
    'покажи бюджет задачи': 'budget', 'show task budget': 'budget',
    'покажи статус задачи': 'status', 'show task status': 'status',
}


def intent(text: str) -> str | None:
    if not text or text[0].isspace():
        return None
    if match := _START.match(text):
        suffix = text[match.end():]
        if not suffix.strip():
            return 'help'
        separator = re.match(r'(?:[ \t]*[:,—\-\n][ \t]*|\s+)(?:(?:и|and)\s+)?', suffix, re.I)
        if not separator or text.rstrip().endswith('?'):
            return None
        goal = suffix[separator.end():].strip()
        # Never interpret a natural-language objective as a control command or a budget override.
        return '-- ' + goal if goal else 'help'
    return _ACTIONS.get(' '.join(text.rstrip().rstrip('.!').casefold().split()))
