"""Windows FHW source releases. Only the explicitly promoted branch is an update channel."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from freehand import __version__
from freehand.runtime.filelock import lock_file
from freehand.runtime.osutil import atomic_write_bytes

CHANNEL = 'refs/heads/fhw-stable'
SHA = re.compile('[0-9a-f]{40}')
LAUNCHER = r'''@echo off
setlocal DisableDelayedExpansion
set "FHW_BUILD="
for /f "usebackq delims=" %%V in ("%~dp0..\active.txt") do if not defined FHW_BUILD set "FHW_BUILD=%%V"
if not defined FHW_BUILD exit /b 1
set "PATH=%~dp0..\releases\%FHW_BUILD%\.venv\Scripts;%PATH%"
"%~dp0..\releases\%FHW_BUILD%\.venv\Scripts\python.exe" -I -m freehand %*
exit /b %ERRORLEVEL%
'''


def installation() -> tuple[Path, str] | None:
    if getattr(sys, 'frozen', False):
        return None
    release = Path(sys.prefix).resolve().parent
    if release.parent.name == 'releases' and SHA.fullmatch(release.name):
        root = release.parent.parent
        if (root / 'channel.json').is_file():
            return root, release.name
    return None


def version() -> str:
    managed = installation()
    build = managed[1][:12] if managed else 'unmanaged'
    return f'FreeHandWork {__version__} (build {build})'


def state(root: Path) -> tuple[str, str]:
    lines = (root / 'active.txt').read_text('ascii').splitlines()
    if not 1 <= len(lines) <= 2 or not all(SHA.fullmatch(x) for x in lines):
        raise ValueError('Invalid FHW activation file; no changes made.')
    return lines[0], lines[1] if len(lines) == 2 else ''


def _run(args: list, cwd: Path, *, env=None, timeout=120) -> str:
    result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            check=True, timeout=timeout)
    return result.stdout.decode('utf-8', errors='replace').strip()


def _git(config: dict, root: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    env['GIT_TERMINAL_PROMPT'] = '0'
    return _run([config['git'], '-c', 'protocol.ext.allow=never', *args], root, env=env)


def _candidate(root: Path, config: dict) -> str:
    line = _git(config, root, 'ls-remote', '--exit-code', '--heads', config['source'], CHANNEL)
    sha, ref = line.split()
    if ref != CHANNEL or not SHA.fullmatch(sha):
        raise ValueError('Expected a single fhw-stable commit.')
    return sha


def _pointer(target: str, previous: str) -> bytes:
    lines = [target, previous] if previous else [target]
    return ('\r\n'.join(lines) + '\r\n').encode('ascii')


def _smoke(release: Path) -> None:
    # Exercise cmd.exe's two-line pointer parsing before the real bin/ launcher is switched.
    with tempfile.TemporaryDirectory(dir=release.parent.parent) as home:
        test_bin = Path(home)
        (test_bin / 'active.txt').write_bytes(_pointer(release.name, '0' * 40))
        launcher = LAUNCHER.replace(r'..\active.txt', 'active.txt')
        (test_bin / 'freehand.cmd').write_text(launcher, encoding='ascii')
        env = dict(os.environ, FREEHAND_HOME=home)
        cli = [os.environ['COMSPEC'], '/d', '/c', 'freehand.cmd']
        info = _run([*cli, '--version'], test_bin, env=env, timeout=45)
        if not info.startswith('FreeHandWork ') or f'(build {release.name[:12]})' not in info:
            raise ValueError('FHW build identity mismatch.')
        help_text = _run([*cli, 'update', '--help'], Path(home), env=env, timeout=45)
        if not all(flag in help_text for flag in ('--check', '--rollback')):
            raise ValueError('Missing FHW update commands.')


def _verify(release: Path) -> None:
    marker = release / '.fhw-ready'
    if not marker.is_file() or marker.read_text('ascii') != release.name:
        raise ValueError(f'Incomplete release: {release}. Inspect it before retrying.')
    _smoke(release)


def _prepare(root: Path, config: dict, sha: str) -> None:
    release = root / 'releases' / sha
    cache = root / 'channel.git'
    if not cache.exists():
        _git(config, root, 'init', '--bare', '--quiet', str(cache))
    # A non-forced heads ref rejects rewritten history. Do not build if the branch moved since discovery.
    _git(config, cache, 'fetch', '--quiet', '--no-tags', config['source'], CHANNEL + ':refs/heads/verified')
    if _git(config, cache, 'rev-parse', 'refs/heads/verified') != sha:
        raise ValueError('Channel changed during fetch. Check again.')
    if release.is_dir():
        _verify(release)
        return
    with tempfile.TemporaryDirectory(dir=root) as staging:
        archive = Path(staging) / 'source.zip'
        _git(config, cache, 'archive', '--format=zip', '--output=' + str(archive), sha)
        with zipfile.ZipFile(archive) as bundle:
            if 'src/freehand/fhw.py' not in bundle.namelist() or 'uv.lock' not in bundle.namelist():
                raise ValueError('Not a managed FHW release.')
            # Build in its final path: Windows venv launchers contain absolute paths.
            release.mkdir(parents=True, exist_ok=False)
            try:
                bundle.extractall(release)
                env = {k: v for k, v in os.environ.items() if k.upper() not in
                       ('VIRTUAL_ENV', 'UV_PROJECT_ENVIRONMENT', 'UV_WORKING_DIRECTORY', 'UV_PROJECT')}
                _run([config['uv'], 'sync', '--locked', '--no-dev', '--no-editable', '--python', config['python']],
                     release, env=env, timeout=900)
                _smoke(release)
                (release / '.fhw-ready').write_text(sha, encoding='ascii')
            except BaseException:
                shutil.rmtree(release, ignore_errors=True)
                raise


def _switch(root: Path, current: str, previous: str, *, check=False, rollback=False) -> None:
    if rollback:
        if not previous:
            raise ValueError('No previous FHW release available.')
        target = previous
        _verify(root / 'releases' / target)
    else:
        config = json.loads((root / 'channel.json').read_text('utf-8'))
        target = _candidate(root, config)
        if target == current:
            print(f'FHW stable: {current[:12]} (up to date)')
            return
        print(f'FHW stable: {current[:12] or "new"} -> {target[:12]}')
        if check:
            return
        _prepare(root, config, target)
    # The launcher reads only the first line. Keep the rollback pointer in the very same atomic write.
    atomic_write_bytes(root / 'active.txt', _pointer(target, current))
    print(f'Active FHW build: {target[:12]}. Restart FreeHand to use it.')


def _activate(root: Path, running: str | None = None, *, check=False, rollback=False) -> None:
    with (root / 'update.lock').open('a+') as stream, lock_file(stream, blocking=False):
        active, previous = state(root)
        if running is not None and running != active:
            raise ValueError('This build is no longer active. Run the command through the FHW launcher.')
        _switch(root, active, previous, check=check, rollback=rollback)


def update(args: argparse.Namespace) -> int:
    managed = installation()
    if not managed:
        print('Not a managed FreeHandWork installation. See docs/updates.md; no package was changed.', file=sys.stderr)
        return 2
    root, running = managed
    try:
        _activate(root, running, check=args.check, rollback=args.rollback)
        return 0
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile, KeyError) as error:
        print(f'FHW update failed: {error}', file=sys.stderr)
        return 1


def bootstrap(root: Path, source: str, git: str, uv: str) -> None:
    if not re.fullmatch(r'https://github\.com/[A-Za-z0-9-]+/FreeHandWork(?:\.git)?', source, re.I):
        source = str(Path(source).resolve(strict=True))
        if not (Path(source) / '.git').exists():
            raise ValueError('Use an FHW checkout or https://github.com/OWNER/FreeHandWork.git')
    config = dict(source=source, git=git, uv=uv, python=sys.executable)
    root.mkdir(parents=True, exist_ok=True)
    with (root / 'update.lock').open('a+') as stream, lock_file(stream, blocking=False):
        channel = root / 'channel.json'
        if channel.exists() and json.loads(channel.read_text('utf-8'))['source'] != source:
            raise ValueError('Source changed: use a separate installation root for a new trust source.')
        current, previous = state(root) if (root / 'active.txt').exists() else ('', '')
        atomic_write_bytes(channel, json.dumps(config).encode('utf-8'))
        _switch(root, current, previous)
        atomic_write_bytes(root / 'bin' / 'freehand.cmd', LAUNCHER.replace('\n', '\r\n').encode('ascii'))


def setup() -> int:
    root = Path(sys.argv[1]).resolve()
    try:
        if sys.argv[2:] == ['--rollback']:
            _activate(root, rollback=True)
        else:
            bootstrap(root, *sys.argv[2:])
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile, KeyError) as error:
        print(f'FHW setup failed: {error}', file=sys.stderr)
        return 1
    return 0
