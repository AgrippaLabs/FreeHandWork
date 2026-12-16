"""Platform shell selection and process-tree control for model-issued commands.

This module uses only the standard library because the runtime is also copied into benchmark containers.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tempfile
from typing import Any

if __package__:
    from . import win32
else:  # The benchmark runtime imports these files as top-level modules.
    import win32


def is_windows() -> bool:
    return os.name == "nt"


def tool_name() -> str:
    return "powershell" if is_windows() else "bash"


def prompt(name: Any = None) -> str:
    """The prompt marker used when displaying a recorded command."""
    return "PS> " if (tool_name() if name is None else name) == "powershell" else "$ "


def display_name(name: Any = None) -> str:
    """A readable label for the shell in exported session history."""
    return "PowerShell" if (tool_name() if name is None else name) == "powershell" else "Bash"


def is_shell_tool(name: Any) -> bool:
    # Accept bash in old transcripts when a session moves from Unix to Windows.
    return name == tool_name() or name == "bash"


def description(user: str) -> str:
    if is_windows():
        return (f"Run a PowerShell command as {user} in the workdir from config.json. Supports Windows PowerShell 5.1 "
                "and PowerShell 7. Returns combined UTF-8 stdout+stderr and the exit code; the process tree is "
                "stopped after timeout_s seconds (default from config.json). Use PowerShell syntax and native "
                "Windows paths.")
    return (f"Run a bash command (bash -lc) as {user} in the workdir from config.json. Returns combined stdout+stderr "
            "and the exit code; the process group is killed after timeout_s seconds (default from config.json). "
            "For a job that should keep running, start it detached and log to a file: nohup CMD > LOG 2>&1 &  "
            "then read LOG later.")


def _windows_apps_alias(path: str) -> bool:
    """App Execution Alias stubs cannot be launched suspended for Job Object assignment."""
    parts = os.path.normcase(os.path.abspath(path)).replace("/", "\\").split("\\")
    return len(parts) >= 3 and parts[-2] == "windowsapps" and parts[-3] == "microsoft"


def _windows_powershell51_executable() -> str | None:
    shell = shutil.which("powershell.exe") or shutil.which("powershell")
    if shell and not _windows_apps_alias(shell):
        return shell
    candidate = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32",
                             "WindowsPowerShell", "v1.0", "powershell.exe")
    return candidate if os.path.isfile(candidate) else None


def _powershell7_executable() -> str | None:
    """Find PowerShell 7, skipping the zero-byte WindowsApps command alias."""
    path_entries = [entry for entry in os.environ.get("PATH", "").split(os.pathsep)
                    if not _windows_apps_alias(os.path.join(entry or os.curdir, "pwsh.exe"))]
    search_path = os.pathsep.join(path_entries)
    for name in ("pwsh.exe", "pwsh"):
        candidate = shutil.which(name, path=search_path)
        if candidate and not _windows_apps_alias(candidate):
            return candidate
    roots = (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"),
             os.environ.get("ProgramFiles(x86)"))
    for root in dict.fromkeys(value for value in roots if value):
        for version in ("7", "7-preview"):
            candidate = os.path.join(root, "PowerShell", version, "pwsh.exe")
            if os.path.isfile(candidate):
                return candidate
    local = os.environ.get("LOCALAPPDATA")
    if local:
        for version in ("7", "7-preview"):
            candidate = os.path.join(local, "Programs", "PowerShell", version, "pwsh.exe")
            if os.path.isfile(candidate):
                return candidate
    return None


def executable() -> str:
    if is_windows():
        shell = _powershell7_executable()
        if not shell:
            shell = _windows_powershell51_executable()
        if not shell:
            raise FileNotFoundError("PowerShell was not found. Install PowerShell 7 or enable Windows PowerShell 5.1.")
        return shell
    shell = shutil.which("bash") or shutil.which("sh")
    if not shell:
        raise FileNotFoundError("Neither bash nor sh was found on PATH.")
    return shell


def _powershell_script(command: str) -> str:
    return ("$utf8 = New-Object System.Text.UTF8Encoding($false)\n"
            "[Console]::InputEncoding = $utf8\n"
            "[Console]::OutputEncoding = $utf8\n"
            "$OutputEncoding = $utf8\n"
            "$ErrorActionPreference = 'Continue'\n"
            "$global:LASTEXITCODE = 0\n"
            "try {\n"
            "  & {\n" + command + "\n"
            "    $script:freehandSuccess = $?\n"
            "    $script:freehandNativeExit = $LASTEXITCODE\n"
            "  }\n"
            "  if (-not $script:freehandSuccess) {\n"
            "    if ($null -ne $script:freehandNativeExit -and $script:freehandNativeExit -ne 0) {\n"
            "      exit [int]$script:freehandNativeExit\n"
            "    }\n"
            "    exit 1\n"
            "  }\n"
            "  exit 0\n"
            "} catch {\n"
            "  [Console]::Error.WriteLine($_.ToString())\n"
            "  exit 1\n"
            "}\n")


def _powershell_file(script_text: str) -> str:
    fd, path = tempfile.mkstemp(prefix="freehand-", suffix=".ps1")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="\n") as script:
            script.write(script_text)
        return path
    except BaseException:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise


def _command_argv(command: str) -> tuple[list[str], str | None]:
    if is_windows():
        shell = executable()
        path = _powershell_file(_powershell_script(command))
        return ([shell, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", path], path)

    shell = executable()
    if os.path.basename(shell).lower() in ("bash", "bash.exe"):
        return [shell, "-lc", command], None
    return [shell, "-c", command], None


def process_group_kwargs() -> dict[str, Any]:
    if is_windows():
        # PowerShell's UTF-8 console encoding changes the code pages of an attached console.
        # Tool processes have redirected streams and must not mutate FreeHand's live terminal.
        flags = (getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) |
                 getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return {"creationflags": flags}
    return {"start_new_session": True}


class _JobAwarePopen(subprocess.Popen):
    def _disarm_job_after_exit(self, code: int | None) -> int | None:
        job = getattr(self, "_freehand_process_job", None)
        if code is not None and job and getattr(self, "_freehand_kill_on_close", False):
            if win32.set_process_job_kill_on_close(job, False):
                self._freehand_kill_on_close = False  # type: ignore[attr-defined]
        return code

    def poll(self) -> int | None:
        return self._disarm_job_after_exit(super().poll())

    def wait(self, timeout: float | None = None) -> int:
        return self._disarm_job_after_exit(super().wait(timeout=timeout))


def _popen(argv: list[str], options: dict[str, Any], script: str | None = None, *,
           kill_on_parent_exit: bool = False) -> subprocess.Popen:
    job = None
    if is_windows():
        job = win32.create_process_job(kill_on_close=True) if kill_on_parent_exit else win32.create_process_job()
    options = dict(options)
    if is_windows():
        options["creationflags"] = int(options.get("creationflags") or 0) | win32.CREATE_SUSPENDED
    try:
        popen_class = _JobAwarePopen if is_windows() and kill_on_parent_exit else subprocess.Popen
        proc = popen_class(argv, **options)
    except BaseException:
        win32.close_process_job(job)
        if script:
            try:
                os.unlink(script)
            except OSError:
                pass
        raise
    proc._freehand_process_job = job  # type: ignore[attr-defined]
    proc._freehand_kill_on_close = bool(job and kill_on_parent_exit)  # type: ignore[attr-defined]
    proc._freehand_script_path = script  # type: ignore[attr-defined]
    if is_windows():
        try:
            if job and not win32.assign_process(job, proc.pid):
                win32.close_process_job(job)
                job = None
                proc._freehand_process_job = None  # type: ignore[attr-defined]
            win32.resume_suspended_process(proc.pid)
        except BaseException:
            if job:
                win32.terminate_process_job(job)
                win32.wait_process_job(job, timeout=5.0)
                win32.close_process_job(job)
                proc._freehand_process_job = None  # type: ignore[attr-defined]
            try:
                proc.kill()
                proc.wait(timeout=5)
            except (OSError, subprocess.SubprocessError):
                pass
            if script:
                try:
                    os.unlink(script)
                except OSError:
                    pass
            raise
    return proc


def start(command: str, *, kill_on_parent_exit: bool = True, **kwargs: Any) -> subprocess.Popen:
    """Start a command in the selected shell and an isolated process group."""
    argv, script = _command_argv(command)
    options = process_group_kwargs()
    options.update(kwargs)
    return _popen(argv, options, script, kill_on_parent_exit=kill_on_parent_exit)


def start_program(argv: list[str], *, kill_on_parent_exit: bool = False, **kwargs: Any) -> subprocess.Popen:
    """Start a configured MCP program, using PowerShell to bridge Windows .cmd/.bat entry points."""
    if not argv:
        raise ValueError("An executable is required.")
    args = [str(arg) for arg in argv]
    if is_windows():
        resolved = shutil.which(args[0]) or args[0]
        if os.path.splitext(resolved)[1].lower() in (".cmd", ".bat"):
            command = "& " + " ".join("'" + arg.replace("'", "''") + "'" for arg in [resolved, *args[1:]])
            return start(command, kill_on_parent_exit=kill_on_parent_exit, **kwargs)
        args[0] = resolved
    options = process_group_kwargs()
    options.update(kwargs)
    return _popen(args, options, kill_on_parent_exit=kill_on_parent_exit)


def run_program(argv: list[str], *, timeout: float | None = None, check: bool = False,
                capture_output: bool = False, input: bytes | str | None = None,
                **kwargs: Any) -> subprocess.CompletedProcess:
    """Run a native program and stop its whole process tree on timeout or interruption."""
    if capture_output:
        if "stdout" in kwargs or "stderr" in kwargs:
            raise ValueError("stdout and stderr arguments may not be used with capture_output")
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if input is not None:
        if "stdin" in kwargs:
            raise ValueError("stdin and input arguments may not be used together")
        kwargs["stdin"] = subprocess.PIPE
    proc = start_program(argv, kill_on_parent_exit=True, **kwargs)
    try:
        try:
            stdout, stderr = proc.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_process_tree(proc, grace_s=0.1)
            stdout, stderr = proc.communicate()
            raise subprocess.TimeoutExpired(argv, timeout, output=stdout, stderr=stderr) from None
        except BaseException:
            if proc.poll() is None:
                stop_process_tree(proc, grace_s=0.1)
            raise
        result = subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)
        if check and proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, argv, stdout, stderr)
        return result
    finally:
        release(proc)


def release(proc: subprocess.Popen) -> None:
    job = getattr(proc, "_freehand_process_job", None)
    if job:
        if proc.poll() is not None:
            win32.set_process_job_kill_on_close(job, False)
        win32.close_process_job(job)
        proc._freehand_process_job = None  # type: ignore[attr-defined]
        proc._freehand_kill_on_close = False  # type: ignore[attr-defined]
    script = getattr(proc, "_freehand_script_path", None)
    if script:
        try:
            os.unlink(script)
        except OSError:
            pass
        proc._freehand_script_path = None  # type: ignore[attr-defined]


def stop_process_tree(proc: subprocess.Popen, grace_s: float = 1.0) -> None:
    """Stop a command and descendants, then reap the direct child."""
    if is_windows():
        job = getattr(proc, "_freehand_process_job", None)
        # Start-Process/ShellExecute descendants may be outside the Job Object. Kill the visible
        # process tree while its root is still alive, then terminate and drain any remaining job members.
        terminated = proc.poll() is not None
        if not terminated:
            terminated = win32.terminate_process_tree(proc.pid, timeout=10.0)
        job_terminated = bool(job and win32.terminate_process_job(job))
        if job_terminated:
            job_terminated = win32.wait_process_job(job, timeout=max(5.0, grace_s))
        terminated = terminated or job_terminated
        if not terminated:
            win32.terminate_process_tree(proc.pid, timeout=10.0)
        if proc.poll() is None:
            try:
                if terminated:
                    proc.wait(timeout=max(5.0, grace_s))
                else:
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                    proc.wait(timeout=max(0.0, grace_s))
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=max(0.0, grace_s))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    release(proc)
