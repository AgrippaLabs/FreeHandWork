"""FHW release selection is independent of the development branch and user sessions."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess

import pytest

from freehand import fhw

pytestmark = pytest.mark.windows
OLD, NEW = 'a' * 40, 'b' * 40


@pytest.fixture
def active(tmp_path, monkeypatch):
    root = tmp_path / 'FHW test runtime'
    root.mkdir()
    (root / 'channel.json').write_text('{}')
    (root / 'active.txt').write_text(OLD + '\n')
    monkeypatch.setattr(fhw, 'installation', lambda: (root, fhw.state(root)[0]))
    return root


def command(*, check=False, rollback=False):
    return fhw.update(argparse.Namespace(check=check, rollback=rollback))


def test_check_install_and_offline_rollback(active, monkeypatch):
    built = []
    monkeypatch.setattr(fhw, '_candidate', lambda *_: NEW)
    monkeypatch.setattr(fhw, '_prepare', lambda root, config, sha: built.append(sha))
    assert command(check=True) == 0 and not built and fhw.state(active) == (OLD, '')
    assert command(rollback=True) == 1
    assert command() == 0 and fhw.state(active) == (NEW, OLD)
    assert command() == 0 and built == [NEW]
    monkeypatch.setattr(fhw, '_candidate', lambda *_: pytest.fail('rollback contacted the channel'))
    monkeypatch.setattr(fhw, '_verify', lambda path: built.append(path.name))
    assert command(rollback=True) == 0 and fhw.state(active) == (OLD, NEW)
    assert built == [NEW, OLD]


def test_failures_do_not_move_the_active_build(active, monkeypatch):
    def fail(*args):
        raise OSError('simulated failure')

    monkeypatch.setattr(fhw, '_candidate', lambda *_: NEW)
    monkeypatch.setattr(fhw, '_prepare', fail)
    assert command() == 1 and fhw.state(active) == (OLD, '')
    monkeypatch.setattr(fhw, '_prepare', lambda *_: None)
    monkeypatch.setattr(fhw, 'atomic_write_bytes', fail)
    assert command() == 1 and fhw.state(active) == (OLD, '')
    (active / 'active.txt').write_text(OLD + '\n' + NEW + '\n')
    monkeypatch.setattr(fhw, '_verify', fail)
    assert command(rollback=True) == 1 and fhw.state(active) == (OLD, NEW)


def test_busy_or_stale_launcher_cannot_update(active, monkeypatch):
    monkeypatch.setattr(fhw, '_candidate', lambda *_: pytest.fail('unexpected channel lookup'))
    with (active / 'update.lock').open('a+') as stream, fhw.lock_file(stream):
        assert command() == 1
    monkeypatch.setattr(fhw, 'installation', lambda: (active, NEW))
    assert command() == 1
    (active / 'active.txt').write_text('../outside\n')
    assert command(rollback=True) == 1


def test_local_channel_follows_only_stable_and_rejects_rewind(active, tmp_path, monkeypatch):
    repo = tmp_path / 'development'
    repo.mkdir()
    git = shutil.which('git')
    if not git:
        pytest.skip('Git unavailable')

    def run(*args):
        return subprocess.check_output([git, '-c', 'user.name=FHW', '-c', 'user.email=test@example.invalid',
                                        *args], cwd=repo, text=True).strip()

    run('init', '-q', '-b', 'main')
    src = repo / 'src/freehand'
    src.mkdir(parents=True)
    (src / 'fhw.py').touch()
    (repo / 'uv.lock').touch()
    run('add', '.')
    run('commit', '-qm', 'first')
    run('branch', 'fhw-stable')
    first = run('rev-parse', 'HEAD')
    run('commit', '--allow-empty', '-qm', 'development only')
    second = run('rev-parse', 'HEAD')
    config = dict(git=git, source=str(repo), uv='mock-uv', python='unused')
    (active / 'channel.json').write_text(json.dumps(config))
    real_run = fhw._run
    monkeypatch.setattr(fhw, '_run', lambda args, *a, **kw: '' if args[0] == 'mock-uv' else real_run(args, *a, **kw))
    monkeypatch.setattr(fhw, '_smoke', lambda path: None)
    assert command() == 0 and fhw.state(active)[0] == first
    run('branch', '-f', 'fhw-stable', second)
    assert command() == 0 and fhw.state(active) == (second, first)
    run('branch', '-f', 'fhw-stable', first)
    assert command() == 1 and fhw.state(active) == (second, first)


def test_source_change_and_incomplete_rollback_are_rejected(active, tmp_path):
    source = tmp_path / 'another'
    (source / '.git').mkdir(parents=True)
    config = active / 'channel.json'
    config.write_text(json.dumps({'source': 'pinned'}))
    with pytest.raises(ValueError, match='Source changed'):
        fhw.bootstrap(active, str(source), 'git', 'uv')
    assert json.loads(config.read_text())['source'] == 'pinned'
    (active / 'active.txt').write_text(NEW + '\n' + OLD + '\n')
    (active / 'releases' / OLD).mkdir(parents=True)
    assert command(rollback=True) == 1 and fhw.state(active) == (NEW, OLD)


@pytest.mark.skipif(os.name != 'nt', reason='cmd.exe launcher')
@pytest.mark.parametrize('ending', ['\n', '\r\n'])
def test_launcher_uses_only_first_build_when_rollback_is_available(active, ending):
    (active / 'active.txt').write_bytes((OLD + ending + NEW + ending).encode('ascii'))
    directory = active / 'bin'
    directory.mkdir()
    launcher = directory / 'freehand.cmd'
    # Exercise the actual cmd parser, substituting an echo for the Python executable only.
    script = fhw.LAUNCHER.splitlines()
    assert 'python.exe' in script[-2]
    script[-2] = 'echo %FHW_BUILD%'
    launcher.write_text('\n'.join(script) + '\n', encoding='ascii')
    output = subprocess.check_output(['cmd.exe', '/d', '/c', 'freehand.cmd'], cwd=directory, text=True)
    assert output.strip() == OLD
