"""Offline coverage for the shell selected by each platform and its user-facing entry points."""
from __future__ import annotations

import json
import os
import queue
import shlex
import shutil
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.windows

from freehand.runtime import shell as command_shell
from freehand.runtime import osutil
from freehand.runtime.agent import tool_specs
from freehand import session
from freehand.inputs import FileIndex


def _ps_quote(value: str | Path) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _run(command: str, cwd: Path, env: dict[str, str] | None = None) -> tuple[int, str]:
    proc = command_shell.start(command, cwd=str(cwd), env=env or dict(os.environ),
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        output = proc.communicate(timeout=15)[0].decode("utf-8", "replace")
        return proc.returncode, output
    finally:
        if proc.poll() is None:
            command_shell.stop_process_tree(proc)
        command_shell.release(proc)


def _windows_pid_exists(pid: int) -> bool:
    tasklist = shutil.which("tasklist.exe") or shutil.which("tasklist")
    assert tasklist
    output = subprocess.run([tasklist, "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
                            capture_output=True, text=True, timeout=5).stdout
    return f'"{pid}"' in output


def _wait_for_windows_pid(pid: int, expected: bool, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _windows_pid_exists(pid) is expected:
            return True
        time.sleep(0.1)
    return _windows_pid_exists(pid) is expected


def test_atomic_write_retries_while_a_reader_blocks_replacement(tmp_path, monkeypatch):
    import ctypes
    from ctypes import wintypes

    target = tmp_path / "state.json"
    target.write_bytes(b"previous")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.CreateFileW(str(target), 0x80000000, 0x00000001, None, 3, 0x80, None)
    invalid_handle = wintypes.HANDLE(-1).value
    handle_value = handle.value if hasattr(handle, "value") else handle
    assert handle_value != invalid_handle, ctypes.WinError(ctypes.get_last_error())

    blocked = threading.Event()
    released = threading.Event()
    errors = []
    real_replace = osutil.os.replace

    def observe_replace(src, dst):
        try:
            return real_replace(src, dst)
        except OSError as exc:
            errors.append(getattr(exc, "winerror", None))
            blocked.set()
            raise

    def release_reader():
        blocked.wait()
        time.sleep(0.1)
        kernel.CloseHandle(handle)
        released.set()

    monkeypatch.setattr(osutil.os, "replace", observe_replace)
    reader = threading.Thread(target=release_reader, daemon=True)
    reader.start()
    try:
        osutil.atomic_write_bytes(target, b"replacement")
    finally:
        blocked.set()
        reader.join(timeout=2)
        if not released.is_set():
            kernel.CloseHandle(handle)

    assert not reader.is_alive()
    assert len(errors) >= 2 and set(errors) <= {5, 32}
    assert target.read_bytes() == b"replacement"


def test_atomic_write_preserves_existing_file_after_write_error(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    target.write_bytes(b"previous")

    def fail_fsync(_fd):
        raise OSError(28, "disk full")

    monkeypatch.setattr(osutil.os, "fsync", fail_fsync)
    with pytest.raises(OSError, match="disk full"):
        osutil.atomic_write_bytes(target, b"replacement", fsync=True)

    assert target.read_bytes() == b"previous"


def test_atomic_write_removes_temporary_file_after_replace_error(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    target.write_bytes(b"previous")

    def fail_replace(_src, _dst):
        raise OSError("replacement denied")

    monkeypatch.setattr(osutil, "replace_file", fail_replace)
    with pytest.raises(OSError, match="replacement denied"):
        osutil.atomic_write_bytes(target, b"replacement")

    assert target.read_bytes() == b"previous"
    assert not list(tmp_path.glob(f".{target.name}.*.tmp"))


def test_model_gets_the_host_shell_tool():
    expected = "powershell" if os.name == "nt" else "bash"
    assert command_shell.prompt() == ("PS> " if os.name == "nt" else "$ ")
    assert command_shell.display_name() == ("PowerShell" if os.name == "nt" else "Bash")
    assert command_shell.tool_name() == expected
    assert [tool["name"] for tool in tool_specs("tester")] == [expected]
    assert expected in tool_specs("tester")[0]["description"].lower()


def test_windows_doctor_does_not_apply_posix_mode_checks_to_credentials(tmp_path, monkeypatch, capsys):
    from argparse import Namespace

    from freehand import cli, session
    from freehand.runtime import auth

    (tmp_path / "auth.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(cli.command_shell, "is_windows", lambda: True)
    monkeypatch.setattr(cli.command_shell, "executable", lambda: "powershell.exe")
    monkeypatch.setattr(cli.shutil, "which", lambda _name: None)
    monkeypatch.setattr(auth, "home", lambda: tmp_path)
    monkeypatch.setattr(session, "new_config", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(session, "credentials_problem", lambda _cfg: None)
    monkeypatch.setattr(cli, "_dir_bytes", lambda _path: 0)

    assert cli.cmd_doctor(Namespace()) == 0
    output = capsys.readouterr().out
    assert "WARN auth.json" in output
    assert "Windows ACL permissions are not checked" in output
    assert "chmod 600" not in output


def test_windows_clipboard_copy_rejects_invalid_owner_before_emptying(monkeypatch):
    import ctypes
    from types import SimpleNamespace

    from freehand import tui

    emptied = []

    class Api:
        def __init__(self, result):
            self.result = result

        def __call__(self, *args):
            return self.result(*args) if callable(self.result) else self.result

    kernel = SimpleNamespace(GetConsoleWindow=Api(123), GlobalAlloc=Api(1), GlobalLock=Api(1),
                             GlobalUnlock=Api(1), GlobalFree=Api(1))
    user = SimpleNamespace(OpenClipboard=Api(1), IsWindow=Api(0), EmptyClipboard=Api(lambda: emptied.append(1)),
                           SetClipboardData=Api(1), CloseClipboard=Api(1))
    monkeypatch.setattr(tui.os, "name", "nt")
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, **_kwargs: {"kernel32": kernel, "user32": user}[name],
                        raising=False)

    assert not tui._copy_windows_clipboard("keep existing clipboard")
    assert not emptied


def test_windows_installer_checks_the_requested_version_and_falls_back_to_path_python():
    installer = (Path(__file__).resolve().parents[1] / "install.ps1").read_text(encoding="utf-8-sig")
    assert '"-$PythonVersion", "-c", $versionProbe' in installer
    assert "function Get-PythonVersionOutput" in installer
    assert '$candidateVersion = Get-PythonVersionOutput -Executable $python.Source' in installer
    assert "$selectedVersion -ne $PythonVersion" in installer
    assert "$python = Get-Command python.exe -ErrorAction SilentlyContinue" in installer
    assert "if (-not $usesLauncher)" in installer


def test_windows_installer_adds_clone_launcher_to_user_path_without_duplicates():
    installer = (Path(__file__).resolve().parents[1] / "install.ps1").read_text(encoding="utf-8-sig")
    assert '$commandDir = Join-Path $root "scripts\\windows"' in installer
    assert '[Environment]::GetEnvironmentVariable("Path", "User")' in installer
    assert "function Get-NormalizedPathEntry" in installer
    assert "StringComparison]::OrdinalIgnoreCase" in installer
    assert "Test-PathEntryPresent -Entries $userEntries -Target $commandDir" in installer
    assert '[Environment]::SetEnvironmentVariable("Path", $updatedUserPath, "User")' in installer
    assert 'Write-Host "Open a new PowerShell window, then run: freehand"' in installer
    launcher = (Path(__file__).resolve().parents[1] / "scripts" / "windows" / "freehand.cmd").read_text()
    assert '"%~dp0..\\..\\.venv\\Scripts\\freehand.exe" %*' in launcher


def test_windows_uninstaller_only_removes_the_clone_launcher_and_managed_environment():
    uninstall = (Path(__file__).resolve().parents[1] / "uninstall.ps1").read_text(encoding="utf-8-sig")
    assert '$commandDir = Join-Path $root "scripts\\windows"' in uninstall
    assert '$venv = [IO.Path]::GetFullPath((Join-Path $root ".venv"))' in uninstall
    assert "[IO.FileAttributes]::ReparsePoint" in uninstall
    assert "Remove-Item -LiteralPath $venv -Recurse -Force" in uninstall
    assert "param(\n    [switch]$KeepEnvironment" in uninstall
    assert "user data in ~/.freehand were left in place" in uninstall


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell 5.1")
def test_shell_falls_back_to_windows_powershell_51(tmp_path, monkeypatch):
    monkeypatch.setattr(command_shell, "_powershell7_executable", lambda: None)
    assert Path(command_shell.executable()).name.lower() == "powershell.exe"
    rc, output = _run("Write-Output $PSVersionTable.PSVersion.Major", tmp_path)
    assert rc == 0, output
    assert "5" in output


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt" or command_shell._powershell7_executable() is None,
                    reason="PowerShell 7 is not installed")
def test_shell_prefers_powershell_7_when_available(tmp_path):
    assert Path(command_shell.executable()).name.lower() in ("pwsh", "pwsh.exe")
    rc, output = _run("$PSVersionTable.PSVersion.Major", tmp_path)
    assert rc == 0, output
    assert "7" in output


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell executable selection")
def test_shell_ignores_a_windowsapps_powershell_alias(monkeypatch):
    alias = r"C:\Users\test\AppData\Local\Microsoft\WindowsApps\pwsh.exe"
    powershell = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"

    def fake_which(name, *args, **kwargs):
        return alias if name.lower() in ("pwsh", "pwsh.exe") else powershell

    monkeypatch.setattr(shutil, "which", fake_which)
    monkeypatch.setattr(os.path, "isfile", lambda path: str(path).lower() == powershell.lower())
    monkeypatch.setenv("ProgramFiles", r"C:\no-powershell")
    monkeypatch.setenv("ProgramW6432", r"C:\no-powershell")
    monkeypatch.setenv("ProgramFiles(x86)", r"C:\no-powershell-x86")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\test\AppData\Local")
    monkeypatch.setenv("PATH", r"C:\Users\test\AppData\Local\Microsoft\WindowsApps")
    assert command_shell.executable() == powershell


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt", reason="Windows package-scoped App Execution Alias")
def test_shell_accepts_package_scoped_windowsapps_powershell_alias(monkeypatch):
    package_dir = r"C:\Users\test\AppData\Local\Microsoft\WindowsApps\Microsoft.PowerShell_8wekyb3d8bbwe"
    alias = package_dir + r"\pwsh.exe"
    monkeypatch.setenv("PATH", package_dir)

    def fake_which(name, path=None):
        return alias if name.lower() in ("pwsh", "pwsh.exe") and path == package_dir else None

    monkeypatch.setattr(shutil, "which", fake_which)
    assert not command_shell._windows_apps_alias(alias)
    assert command_shell._powershell7_executable() == alias


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt", reason="Windows App Execution Alias fallback")
def test_packaged_powershell_alias_uses_windows_powershell_51(tmp_path):
    alias = shutil.which("pwsh.exe") or shutil.which("pwsh")
    if not alias or not command_shell._windows_apps_alias(alias):
        pytest.skip("PowerShell 7 is not exposed through a WindowsApps alias")
    if command_shell._powershell7_executable():
        pytest.skip("A launchable PowerShell 7 executable is also installed")

    assert Path(command_shell.executable()).name.lower() == "powershell.exe"
    rc, output = _run("Write-Output $PSVersionTable.PSVersion.Major", tmp_path)
    assert rc == 0, output
    assert output.strip() == "5"


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object process startup")
def test_shell_is_assigned_to_its_job_before_the_command_runs(tmp_path, monkeypatch):
    from freehand.runtime import win32

    marker = tmp_path / "command started.txt"
    assign = win32.assign_process
    observed = []

    def assign_before_resume(job, pid):
        assert not marker.exists(), "PowerShell ran before Job Object assignment"
        observed.append(pid)
        return assign(job, pid)

    monkeypatch.setattr(win32, "assign_process", assign_before_resume)
    command = f"[IO.File]::WriteAllText({_ps_quote(marker)}, 'ready')"
    rc, output = _run(command, tmp_path)
    assert rc == 0, output
    assert observed and marker.read_text(encoding="utf-8") == "ready"


def test_shell_round_trips_utf8_paths_and_environment(tmp_path):
    cwd = tmp_path / "рабочая папка"
    cwd.mkdir()
    path = cwd / "résultat 世界.txt"
    env = dict(os.environ)
    env["FREEHAND_WINDOWS_TEST"] = "значение-🌍"
    if os.name == "nt":
        command = (f"$encoding = New-Object System.Text.UTF8Encoding($false); "
                   f"[IO.File]::WriteAllText({_ps_quote(path)}, 'Привет 🌍', $encoding); "
                   f"Write-Output ([IO.File]::ReadAllText({_ps_quote(path)}, [Text.Encoding]::UTF8)); "
                   "Write-Output $env:FREEHAND_WINDOWS_TEST; "
                   f"& {_ps_quote(sys.executable)} -X utf8 -c \"print('native-Привет 🌍')\"")
    else:
        command = (f"printf '%s' 'Привет 🌍' > {shlex.quote(str(path))}; "
                   f"cat {shlex.quote(str(path))}; printf '%s' \"$FREEHAND_WINDOWS_TEST\"")
    rc, output = _run(command, cwd, env)
    assert rc == 0, output
    assert "Привет 🌍" in output and "значение-🌍" in output and "native-Привет 🌍" in output
    assert path.read_text(encoding="utf-8") == "Привет 🌍"


@pytest.mark.skipif(os.name != "nt", reason="Windows console code pages")
def test_shell_does_not_change_the_host_console_code_pages(tmp_path):
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_input_cp, get_output_cp = kernel32.GetConsoleCP, kernel32.GetConsoleOutputCP
    get_input_cp.restype = get_output_cp.restype = ctypes.c_uint
    set_input_cp, set_output_cp = kernel32.SetConsoleCP, kernel32.SetConsoleOutputCP
    set_input_cp.argtypes = set_output_cp.argtypes = [ctypes.c_uint]
    before = (get_input_cp(), get_output_cp())
    flags = command_shell.process_group_kwargs()["creationflags"]
    assert flags & subprocess.CREATE_NO_WINDOW
    assert flags & subprocess.CREATE_NEW_PROCESS_GROUP

    try:
        rc, output = _run("Write-Output 'Привет 🌍'", tmp_path)
        after = (get_input_cp(), get_output_cp())
    finally:
        if before[0] and get_input_cp() != before[0]:
            set_input_cp(before[0])
        if before[1] and get_output_cp() != before[1]:
            set_output_cp(before[1])

    assert rc == 0 and "Привет 🌍" in output
    assert after == before


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell command-line length")
def test_shell_accepts_commands_longer_than_the_windows_command_line_limit(tmp_path):
    payload = "x" * 40000
    rc, output = _run(f"Write-Output {_ps_quote(payload)}", tmp_path)
    assert rc == 0 and output.rstrip("\r\n") == payload


def test_shell_timeout_stops_a_process_tree(tmp_path):
    pid_file = tmp_path / "child pid.txt"
    if os.name == "nt":
        child_args = "-NoProfile -Command Start-Sleep -Seconds 30"
        command = (f"$child = Start-Process -FilePath {_ps_quote(command_shell.executable())} "
                   f"-ArgumentList {_ps_quote(child_args)} -PassThru; "
                   f"[IO.File]::WriteAllText({_ps_quote(pid_file)}, [string]$child.Id); "
                   "Start-Sleep -Seconds 30")
    else:
        command = "sleep 30"
    proc = command_shell.start(command, cwd=str(tmp_path), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        if os.name == "nt":
            assert getattr(proc, "_freehand_process_job", None), "PowerShell was not assigned to a Win32 Job Object"
        deadline = time.monotonic() + 10
        while os.name == "nt" and not pid_file.exists() and time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            time.sleep(0.05)
        if os.name == "nt":
            assert pid_file.exists(), "PowerShell did not start the child process"
            child_pid = int(pid_file.read_text(encoding="utf-8"))
        with pytest.raises(subprocess.TimeoutExpired):
            proc.wait(timeout=0.2)
        command_shell.stop_process_tree(proc, grace_s=0.1)
        assert proc.poll() is not None
        if os.name == "nt":
            tasklist = shutil.which("tasklist.exe") or shutil.which("tasklist")
            assert tasklist
            out = subprocess.run([tasklist, "/FI", f"PID eq {child_pid}", "/NH", "/FO", "CSV"],
                                 capture_output=True, text=True, timeout=5).stdout
            assert f'"{child_pid}"' not in out
    finally:
        if proc.poll() is None:
            command_shell.stop_process_tree(proc)
        command_shell.release(proc)


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object parent crash behavior")
def test_active_command_job_stops_descendants_when_owner_crashes(tmp_path):
    state_file = tmp_path / "active command pids.txt"
    helper_code = textwrap.dedent("""\
        import subprocess
        import sys
        import time
        from pathlib import Path
        from freehand.runtime import shell

        def quote(value):
            return "'" + value.replace("'", "''") + "'"

        state_file = Path(sys.argv[1])
        child_file = state_file.with_suffix('.child')
        child_args = '-NoLogo -NoProfile -Command Start-Sleep -Seconds 60'
        command = (f"$child = Start-Process -FilePath {quote(shell.executable())} "
                   f"-ArgumentList {quote(child_args)} -PassThru -WindowStyle Hidden; "
                   f"[IO.File]::WriteAllText({quote(str(child_file))}, [string]$child.Id); "
                   'Start-Sleep -Seconds 60')
        proc = shell.start(command, cwd=str(state_file.parent), stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 20
        while not child_file.exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if not child_file.exists():
            raise SystemExit('command did not start its child')
        state_file.write_text(f'{proc.pid} {child_file.read_text()}', encoding='ascii')
        while True:
            time.sleep(1)
    """)
    env = dict(os.environ)
    source = str(Path(__file__).resolve().parents[1] / "src")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (source, env.get("PYTHONPATH"))))
    owner = subprocess.Popen([sys.executable, "-c", helper_code, str(state_file)], cwd=str(tmp_path), env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pids: list[int] = []
    try:
        deadline = time.monotonic() + 25
        while not state_file.exists() and owner.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert state_file.exists(), "isolated owner did not start the command and its descendant"
        pids = [int(value) for value in state_file.read_text(encoding="ascii").split()]

        owner.kill()
        owner.wait(timeout=5)
        assert all(_wait_for_windows_pid(pid, False) for pid in pids), \
            "an active command or its Start-Process descendant survived owner termination"
    finally:
        if owner.poll() is None:
            owner.kill()
            owner.wait(timeout=5)
        taskkill = shutil.which("taskkill.exe") or shutil.which("taskkill")
        if taskkill:
            for pid in pids:
                if _windows_pid_exists(pid):
                    subprocess.run([taskkill, "/PID", str(pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False)


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object background-process behavior")
def test_completed_command_preserves_intentional_background_process(tmp_path):
    pid_file = tmp_path / "background child pid.txt"
    child_args = "-NoLogo -NoProfile -Command Start-Sleep -Seconds 30"
    command = (f"$child = Start-Process -FilePath {_ps_quote(command_shell.executable())} "
               f"-ArgumentList {_ps_quote(child_args)} -PassThru -WindowStyle Hidden; "
               f"[IO.File]::WriteAllText({_ps_quote(pid_file)}, [string]$child.Id)")
    proc = command_shell.start(command, cwd=str(tmp_path), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    child_pid = None
    try:
        proc.communicate(timeout=20)
        assert proc.returncode == 0
        child_pid = int(pid_file.read_text(encoding="utf-8"))
        assert not getattr(proc, "_freehand_kill_on_close", True), \
            "the command job remained armed after its root process exited"
        command_shell.release(proc)
        assert _wait_for_windows_pid(child_pid, True), "the background child did not survive normal command exit"
    finally:
        if proc.poll() is None:
            command_shell.stop_process_tree(proc)
        command_shell.release(proc)
        taskkill = shutil.which("taskkill.exe") or shutil.which("taskkill")
        if child_pid and taskkill and _windows_pid_exists(child_pid):
            subprocess.run([taskkill, "/PID", str(child_pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False)


def test_shell_preserves_native_exit_codes(tmp_path):
    command = "& $env:ComSpec /d /c exit 17" if os.name == "nt" else "exit 17"
    rc, _ = _run(command, tmp_path)
    assert rc == 17


def test_shell_uses_the_final_command_status_after_native_failure(tmp_path):
    command = ("& $env:ComSpec /d /c exit 17; Write-Output success" if os.name == "nt"
               else "false; printf success")
    rc, output = _run(command, tmp_path)
    assert rc == 0
    assert "success" in output


def test_git_helpers_keep_unicode_paths(tmp_path):
    git = shutil.which("git")
    if not git:
        pytest.skip("Git is not installed")
    repo = tmp_path / "рабочая папка 世界"
    repo.mkdir()
    subprocess.run([git, "init", "-q", str(repo)], check=True, capture_output=True)
    name = "résultat 世界.txt"
    (repo / name).write_text("hello", encoding="utf-8")
    subprocess.run([git, "-C", str(repo), "add", "--", name], check=True, capture_output=True)
    assert session.git_root(repo) == repo.resolve()
    assert name in FileIndex(repo)._scan()


@pytest.mark.skipif(os.name != "nt", reason="Windows batch entry point")
def test_mcp_batch_entry_point_runs_through_powershell(tmp_path):
    entry = tmp_path / "tool with spaces.cmd"
    entry.write_text("@echo off\r\necho ARG=%1\r\nexit /b 7\r\n", encoding="ascii")
    proc = command_shell.start_program([str(entry), "argument with spaces"], cwd=str(tmp_path),
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        out = proc.communicate(timeout=15)[0].decode("utf-8", "replace")
        assert proc.returncode == 7
        assert 'ARG="argument with spaces"' in out
    finally:
        command_shell.release(proc)


def test_web_controller_runs_the_host_shell(tmp_path):
    from fakes import FakeResponses, call, say
    from freehand import control, session

    work = tmp_path / "web project"
    work.mkdir()
    path = work / "browser session.txt"
    if os.name == "nt":
        command = f"Set-Content -LiteralPath {_ps_quote(path)} -Value 'from-web'; "
        command += f"Get-Content -Raw -LiteralPath {_ps_quote(path)}"
    else:
        command = f"printf from-web > {shlex.quote(str(path))}; cat {shlex.quote(str(path))}"
    tool = command_shell.tool_name()
    server = FakeResponses([[call(tool, 1, command=command)], [say("Saved from the web session.")]])
    try:
        session_dir = session.create(
            work, interactive=True,
            overrides={"api_base": server.url + "/v1", "model": "fake", "api_key_env": None, "auth": "none"},
        )
        controller = control.Controller(session_dir, work)
        events = []
        controller.listeners.append(events.append)
        assert controller.send("write the requested file") == "started"
        deadline = time.monotonic() + 30
        while controller.busy and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not controller.busy, "the browser session did not finish"
        assert path.read_text(encoding="utf-8").strip() == "from-web"
        assert any(event.get("name") == tool for event in events if event.get("type") == "tool_start")
    finally:
        server.close()


@pytest.mark.skipif(os.name != "nt", reason="Windows ConPTY")
def test_web_terminal_uses_native_conpty(tmp_path):
    from freehand.terminals import Terminal

    cwd = tmp_path / "рабочая папка"
    cwd.mkdir()
    terminal = Terminal(cwd, "test")
    try:
        terminal.resize(35, 110)
        deadline = time.monotonic() + 10
        while "PS " not in terminal.read()["output"] and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(0.2)
        # Enter and return Unicode through the real ConPTY byte stream.
        terminal.write("Write-Output 'П'\r")
        deadline = time.monotonic() + 10
        output = ""
        while time.monotonic() < deadline:
            output = terminal.read()["output"]
            if output.count("П") >= 2:
                break
            time.sleep(0.05)
        assert output.count("П") >= 2, repr(output)
    finally:
        terminal.close()


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell TUI shutdown")
def test_interactive_tui_quits_cleanly_inside_native_powershell_conpty(tmp_path, monkeypatch):
    from freehand.conpty import PseudoConsole

    monkeypatch.setenv("FREEHAND_HOME", str(tmp_path / ".freehand"))
    session.set_trust(tmp_path, True)
    previous = session.create(tmp_path, interactive=True)
    marker, answer = "FreeHandExitMarker-2026", "FreeHandExitAnswer-2026"
    (previous / "log").mkdir()
    now = time.time() - 5
    entries = [{"ts": now, "kind": "user", "text": marker},
               {"ts": now + 1, "kind": "assistant", "text": answer}]
    (previous / "log" / "journal.jsonl").write_text(
        "".join(json.dumps(entry) + "\n" for entry in entries), encoding="utf-8")
    (previous / "transcript.json").write_text(
        json.dumps({"items": [{"role": "user", "content": marker}, {"role": "assistant", "content": answer}]}),
        encoding="utf-8")
    (previous / ".state").mkdir()
    (previous / ".state" / "meta.json").write_text(json.dumps({"turn": 1, "status": "idle"}), encoding="utf-8")
    console = PseudoConsole(str(tmp_path))
    chunks: queue.Queue[bytes] = queue.Queue()
    output: list[str] = []

    def read_output() -> None:
        while data := console.read():
            chunks.put(data)

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()

    def wait_for(marker: str, timeout: float = 20.0, after: int = 0) -> str:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            current = "".join(output)
            observed = current[after:]
            if marker in observed or marker in observed.replace("\r\n", "").replace("\n", ""):
                return current
            try:
                output.append(chunks.get(timeout=0.1).decode("utf-8", "replace"))
            except queue.Empty:
                if console.poll() is not None:
                    break
        raise AssertionError(f"Timed out waiting for {marker!r}; output: {''.join(output)!r}")

    def drain_until_quiet(quiet_s: float = 0.35) -> str:
        drained = []
        deadline = time.monotonic() + quiet_s
        while time.monotonic() < deadline:
            try:
                drained.append(chunks.get(timeout=deadline - time.monotonic()).decode("utf-8", "replace"))
                deadline = time.monotonic() + quiet_s
            except queue.Empty:
                break
        return "".join(drained)

    try:
        command = f"& {_ps_quote(sys.executable)} -m freehand -c"
        console.write((command + "\r").encode("utf-8"))
        wait_for("Set up Freehand")
        console.write(b"\x1b")
        current = wait_for("Ask anything")
        assert marker in current and answer in current, "the test did not resume its seeded conversation"
        console.write(b"/quit\r")
        current = wait_for("Session saved", after=len(current))
        after = current.index("Session saved") + len("Session saved")
        current = wait_for(f"PS {tmp_path}>", timeout=10.0, after=after)
        shutdown_output = current[after:] + drain_until_quiet()
        assert marker not in shutdown_output and answer not in shutdown_output, \
            "the TUI left previous conversation text after returning to the PowerShell prompt"
        console.write(b"exit\r")
        console.wait(timeout=10.0)
        assert console.returncode != 0xC0000005, "PowerShell crashed after the interactive TUI exited"
    finally:
        console.close()
        reader.join(timeout=2.0)


@pytest.mark.skipif(os.name != "nt", reason="Windows ConPTY output drain and Job Object cleanup")
def test_conpty_close_drains_unread_output_and_stops_child_process(tmp_path):
    from freehand.conpty import PseudoConsole

    pid_file = tmp_path / "conpty child pid.txt"
    child_args = "-NoProfile -Command Start-Sleep -Seconds 30"
    command = (f"$child = Start-Process -FilePath {_ps_quote(command_shell.executable())} "
               f"-ArgumentList {_ps_quote(child_args)} -PassThru; "
               f"[IO.File]::WriteAllText({_ps_quote(pid_file)}, [string]$child.Id); "
               "1..20000 | ForEach-Object { 'line-' + $_ }")
    console = PseudoConsole(str(tmp_path), cols=200)
    startup_reader = None
    try:
        assert console.job is not None, "ConPTY PowerShell was not assigned to a Win32 Job Object"
        prompt = f"PS {tmp_path}>".encode("utf-8")
        startup = bytearray()

        def read_startup_prompt():
            while prompt not in startup:
                data = console.read()
                if not data:
                    return
                startup.extend(data)

        startup_reader = threading.Thread(target=read_startup_prompt, daemon=True)
        startup_reader.start()
        startup_started = time.monotonic()
        startup_reader.join(timeout=30.0)
        startup_elapsed = time.monotonic() - startup_started
        exit_code = console.poll()
        if startup_reader.is_alive():
            assert False, ("PowerShell did not produce its ready prompt within 30 seconds "
                           f"(pid={console.pid}, exit_code={exit_code!r}, startup_bytes={len(startup)}, "
                           f"elapsed={startup_elapsed:.2f}s)")
        assert prompt in startup, ("PowerShell exited before its ready prompt "
                                   f"(pid={console.pid}, exit_code={exit_code!r}, "
                                   f"startup_bytes={len(startup)}, elapsed={startup_elapsed:.2f}s)")

        console.write((command + "\r").encode("utf-8"))
        deadline = time.monotonic() + 15
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert pid_file.exists(), "PowerShell did not start its child process"
        child_pid = int(pid_file.read_text(encoding="utf-8"))
        time.sleep(0.25)

        started = time.monotonic()
        console.close()
        assert time.monotonic() - started < 8.0, "ConPTY close hung with unread output"
        assert console.poll() is not None
        assert console.returncode != 0xC0000005, "PowerShell crashed during ConPTY shutdown"
        tasklist = shutil.which("tasklist.exe") or shutil.which("tasklist")
        assert tasklist
        output = subprocess.run([tasklist, "/FI", f"PID eq {child_pid}", "/NH", "/FO", "CSV"],
                                 capture_output=True, text=True, timeout=5).stdout
        assert f'"{child_pid}"' not in output
    finally:
        console.close()
        if startup_reader is not None:
            startup_reader.join(timeout=2.0)


@pytest.mark.skipif(os.name != "nt", reason="Windows ConPTY without Job Object support")
def test_conpty_close_stops_child_when_job_assignment_is_unavailable(tmp_path, monkeypatch):
    from freehand.conpty import PseudoConsole

    monkeypatch.setattr(command_shell.win32, "create_process_job", lambda: None)
    pid_file = tmp_path / "conpty fallback child pid.txt"
    child_args = "-NoProfile -Command Start-Sleep -Seconds 30"
    command = (f"$child = Start-Process -FilePath {_ps_quote(command_shell.executable())} "
               f"-ArgumentList {_ps_quote(child_args)} -PassThru; "
               f"[IO.File]::WriteAllText({_ps_quote(pid_file)}, [string]$child.Id); "
               "Start-Sleep -Seconds 30")
    console = PseudoConsole(str(tmp_path))
    try:
        assert console.job is None
        console.write((command + "\r").encode("utf-8"))
        deadline = time.monotonic() + 15
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert pid_file.exists(), "PowerShell did not start the child process"
        child_pid = int(pid_file.read_text(encoding="utf-8"))

        console.close()
        assert console.poll() is not None
        tasklist = shutil.which("tasklist.exe") or shutil.which("tasklist")
        assert tasklist
        output = subprocess.run([tasklist, "/FI", f"PID eq {child_pid}", "/NH", "/FO", "CSV"],
                                capture_output=True, text=True, timeout=5).stdout
        assert f'"{child_pid}"' not in output
    finally:
        console.close()


@pytest.mark.parametrize("frozen", [False, True])
@pytest.mark.parametrize("other", [False, True])
def test_mcp_command_stays_with_own_installation(tmp_path, monkeypatch, frozen, other):
    exe = tmp_path / "O'Brien проект" / ("freehand.exe" if frozen else "python.exe")
    foreign = tmp_path / "other" / "freehand.exe"
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(command_shell, "is_windows", lambda: True)
    monkeypatch.setattr(shutil, "which", lambda name: str(foreign) if other else None)
    quoted = str(exe).replace("'", "''")
    assert session.own_command() == f"& '{quoted}'" + ("" if frozen else " -m freehand")
