"""Run the installers without access to real packages or the user PATH."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.windows


@pytest.mark.skipif(os.name != 'nt', reason='Windows installers')
@pytest.mark.parametrize('shell', ['powershell.exe', 'pwsh.exe'])
@pytest.mark.parametrize('managed', [False, True])
@pytest.mark.parametrize('answer', ['unavailable', '', 'no', 'yes', 'failed'])
def test_missing_prerequisites(tmp_path, shell, managed, answer):
    if not shutil.which(shell):
        pytest.skip('shell not installed')
    script = 'install-runtime.ps1' if managed else 'install.ps1'
    log = tmp_path / 'calls'
    if answer != 'unavailable':
        (tmp_path / 'winget.cmd').write_text('@echo %*>>calls\nexit /b ' + ('1' if answer == 'failed' else '0'))
    command = r"""
    $env:Path = $pwd.Path
    function Read-Host($prompt) {
        Write-Host $prompt
        if ($env:ANSWER -eq 'failed') { return 'y' }
        return $env:ANSWER
    }
    function Get-Command($Name, $CommandType, $ErrorAction) {
        if ($Name -eq 'winget.exe' -and (Test-Path winget.cmd)) {
            return @{Source = (Resolve-Path winget.cmd).Path}
        }
    }
    try { & $env:INSTALLER } catch { Write-Host $_.Exception.Message; exit 42 }
    """
    result = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', command],
                            cwd=tmp_path, env=dict(os.environ, INSTALLER=str(ROOT / script), ANSWER=answer),
                            text=True, capture_output=True, timeout=20)
    assert result.returncode == 42, result.stderr
    packages = ['Python.Python.3.12'] + (['Git.Git', 'astral-sh.uv'] if managed else [])
    assert ', '.join(packages) in result.stdout
    if answer in ('yes', 'failed'):
        expected = packages[:1] if answer == 'failed' else packages
        assert log.read_text().splitlines() == [f'install --id {p} --exact --source winget' for p in expected]
        if answer == 'failed':
            assert 'WinGet failed' in result.stdout
        else:
            assert result.stdout.count('Install via WinGet') == 1
    else:
        assert not log.exists()
        assert ('WinGet unavailable' if answer == 'unavailable' else 'Setup cancelled') in result.stdout
