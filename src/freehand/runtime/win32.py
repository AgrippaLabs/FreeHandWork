"""Small standard-library Win32 process helpers shared by the runtime and ConPTY."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import time
from ctypes import wintypes
from typing import Any


if os.name == "nt":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    CREATE_SUSPENDED = 0x00000004
    _PROCESS_SET_QUOTA = 0x0100
    _PROCESS_TERMINATE = 0x0001
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    _SYNCHRONIZE = 0x00100000
    _STILL_ACTIVE = 259
    _THREAD_SUSPEND_RESUME = 0x0002
    _TH32CS_SNAPTHREAD = 0x00000004
    _JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION = 1
    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000

    class _ThreadEntry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ThreadID", wintypes.DWORD), ("th32OwnerProcessID", wintypes.DWORD),
                    ("tpBasePri", ctypes.c_long), ("tpDeltaPri", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD)]

    class _JobAccounting(ctypes.Structure):
        _fields_ = [("TotalUserTime", ctypes.c_longlong), ("TotalKernelTime", ctypes.c_longlong),
                    ("ThisPeriodTotalUserTime", ctypes.c_longlong),
                    ("ThisPeriodTotalKernelTime", ctypes.c_longlong),
                    ("TotalPageFaultCount", wintypes.DWORD), ("TotalProcesses", wintypes.DWORD),
                    ("ActiveProcesses", wintypes.DWORD), ("TotalTerminatedProcesses", wintypes.DWORD)]

    class _JobBasicLimitInformation(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class _IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in
                    ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount",
                     "WriteTransferCount", "OtherTransferCount")]

    class _JobExtendedLimitInformation(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _JobBasicLimitInformation), ("IoInfo", _IoCounters),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    _kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.TerminateJobObject.restype = wintypes.BOOL
    _kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    _kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.TerminateProcess.restype = wintypes.BOOL
    _kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _kernel32.WaitForSingleObject.restype = wintypes.DWORD
    _kernel32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID,
                                                    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.QueryInformationJobObject.restype = wintypes.BOOL
    _kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID,
                                                  wintypes.DWORD]
    _kernel32.SetInformationJobObject.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.Thread32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ThreadEntry)]
    _kernel32.Thread32First.restype = wintypes.BOOL
    _kernel32.Thread32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ThreadEntry)]
    _kernel32.Thread32Next.restype = wintypes.BOOL
    _kernel32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenThread.restype = wintypes.HANDLE
    _kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
    _kernel32.ResumeThread.restype = wintypes.DWORD
else:
    _kernel32 = None
    CREATE_SUSPENDED = 0


def set_process_job_kill_on_close(job: int | None, enabled: bool) -> bool:
    """Change only the job's kill-on-close flag, preserving any other configured limits."""
    if _kernel32 is None or not job:
        return False
    info = _JobExtendedLimitInformation()
    handle = wintypes.HANDLE(job)
    if not _kernel32.QueryInformationJobObject(handle, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                               ctypes.byref(info), ctypes.sizeof(info), None):
        return False
    flags = info.BasicLimitInformation.LimitFlags
    if enabled:
        flags |= _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    else:
        flags &= ~_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if flags == info.BasicLimitInformation.LimitFlags:
        return True
    info.BasicLimitInformation.LimitFlags = flags
    return bool(_kernel32.SetInformationJobObject(handle, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                                  ctypes.byref(info), ctypes.sizeof(info)))


def create_process_job(kill_on_close: bool = False) -> int | None:
    """Create a job, optionally cleaning up its active processes when its owner exits unexpectedly."""
    if _kernel32 is None:
        return None
    handle = _kernel32.CreateJobObjectW(None, None)
    if not handle:
        return None
    job = int(handle)
    if kill_on_close and not set_process_job_kill_on_close(job, True):
        close_process_job(job)
        return None
    return job


def assign_process_handle(job: int | None, process_handle: Any) -> bool:
    """Attach an already-open process handle to a job object."""
    if _kernel32 is None or not job or not process_handle:
        return False
    return bool(_kernel32.AssignProcessToJobObject(wintypes.HANDLE(job), process_handle))


def assign_process(job: int | None, pid: int) -> bool:
    """Attach a subprocess.Popen child to a job object."""
    if _kernel32 is None or not job:
        return False
    process = _kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid)
    if not process:
        return False
    try:
        return assign_process_handle(job, wintypes.HANDLE(process))
    finally:
        _kernel32.CloseHandle(wintypes.HANDLE(process))


def resume_suspended_process(pid: int) -> None:
    """Resume the primary thread after job assignment, before it can create children."""
    if _kernel32 is None:
        return
    snapshot = _kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPTHREAD, 0)
    snapshot_value = int(snapshot) if snapshot else 0
    if snapshot_value == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = _ThreadEntry()
        entry.dwSize = ctypes.sizeof(_ThreadEntry)
        found = _kernel32.Thread32First(wintypes.HANDLE(snapshot_value), ctypes.byref(entry))
        while found:
            if entry.th32OwnerProcessID == pid:
                thread = _kernel32.OpenThread(_THREAD_SUSPEND_RESUME, False, entry.th32ThreadID)
                if not thread:
                    raise ctypes.WinError(ctypes.get_last_error())
                try:
                    previous = _kernel32.ResumeThread(wintypes.HANDLE(thread))
                    if previous == 0xFFFFFFFF:
                        raise ctypes.WinError(ctypes.get_last_error())
                    if previous == 0:
                        raise RuntimeError("The suspended process thread was already running.")
                    return
                finally:
                    _kernel32.CloseHandle(wintypes.HANDLE(thread))
            found = _kernel32.Thread32Next(wintypes.HANDLE(snapshot_value), ctypes.byref(entry))
        raise ProcessLookupError(f"Could not find the suspended primary thread for process {pid}.")
    finally:
        _kernel32.CloseHandle(wintypes.HANDLE(snapshot_value))


def resume_process_thread(thread_handle: Any) -> None:
    """Resume a primary thread returned directly by CreateProcessW."""
    if _kernel32 is None:
        return
    previous = _kernel32.ResumeThread(thread_handle)
    if previous == 0xFFFFFFFF:
        raise ctypes.WinError(ctypes.get_last_error())
    if previous == 0:
        raise RuntimeError("The suspended process thread was already running.")


def terminate_process_job(job: int | None, exit_code: int = 1) -> bool:
    """Terminate every process still assigned to *job*."""
    return bool(_kernel32 and job and _kernel32.TerminateJobObject(wintypes.HANDLE(job), exit_code))


def terminate_process_tree(pid: int, process_handle: Any = None, timeout: float = 10.0) -> bool:
    """Use taskkill for descendants, then terminate and wait for the root process."""
    if _kernel32 is None or pid <= 0:
        return False

    taskkill = shutil.which("taskkill.exe") or shutil.which("taskkill")
    if not taskkill:
        candidate = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        if os.path.isfile(candidate):
            taskkill = candidate
    tree_killed = False
    if taskkill:
        try:
            result = subprocess.run([taskkill, "/PID", str(pid), "/T", "/F"],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=max(0.1, timeout), check=False,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            tree_killed = result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            pass

    owns_handle = not process_handle
    if owns_handle:
        handle = _kernel32.OpenProcess(_PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE,
                                       False, pid)
        if not handle:
            return tree_killed
    else:
        value = process_handle.value if hasattr(process_handle, "value") else process_handle
        if not value:
            return tree_killed
        handle = wintypes.HANDLE(value)

    try:
        code = wintypes.DWORD()
        if _kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != _STILL_ACTIVE:
            return True
        if _kernel32.TerminateProcess(handle, 1):
            waited = _kernel32.WaitForSingleObject(handle, int(max(0.0, timeout) * 1000))
            return waited == 0
        if _kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != _STILL_ACTIVE:
            return True
        return tree_killed
    finally:
        if owns_handle:
            _kernel32.CloseHandle(handle)


def wait_process_job(job: int | None, timeout: float = 5.0) -> bool:
    """Wait until every process in a terminated job has exited."""
    if _kernel32 is None or not job:
        return False
    deadline = time.monotonic() + max(0.0, timeout)
    info = _JobAccounting()
    while True:
        if not _kernel32.QueryInformationJobObject(wintypes.HANDLE(job), _JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION,
                                                   ctypes.byref(info), ctypes.sizeof(info), None):
            return False
        if info.ActiveProcesses == 0:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)


def close_process_job(job: int | None) -> None:
    """Close a job handle; Windows applies any active kill-on-close policy."""
    if _kernel32 is not None and job:
        _kernel32.CloseHandle(wintypes.HANDLE(job))
