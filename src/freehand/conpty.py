"""A small stdlib ConPTY process wrapper for the web workbench on Windows 10 1809+."""
from __future__ import annotations

import ctypes
import base64
import os
import subprocess
import threading
from ctypes import wintypes
from typing import Any

from freehand.runtime import shell as command_shell

_EXTENDED_STARTUPINFO_PRESENT = 0x00080000
_STARTF_USESTDHANDLES = 0x00000100
_PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016
_HANDLE_FLAG_INHERIT = 0x00000001
_WAIT_OBJECT_0 = 0
_WAIT_TIMEOUT = 258
_STILL_ACTIVE = 259
_ERROR_BROKEN_PIPE = 109


class _Coord(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class _SecurityAttributes(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", wintypes.LPVOID),
                ("bInheritHandle", wintypes.BOOL)]


class _StartupInfo(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.POINTER(wintypes.BYTE)), ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class _StartupInfoEx(ctypes.Structure):
    _fields_ = [("StartupInfo", _StartupInfo), ("lpAttributeList", wintypes.LPVOID)]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


class PseudoConsole:
    """Run an interactive PowerShell instance attached to a Windows pseudoconsole."""

    def __init__(self, cwd: str, rows: int = 30, cols: int = 100):
        if os.name != "nt":
            raise OSError("ConPTY is only available on Windows 10 version 1809 and later.")
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._configure_api()
        self.lock = threading.RLock()
        self.input_write = wintypes.HANDLE()
        self.output_read = wintypes.HANDLE()
        self.pseudo = wintypes.HANDLE()
        self.process = wintypes.HANDLE()
        self.pid = 0
        self.returncode: int | None = None
        self.closed = False
        self.closing = False
        self._reading = threading.Event()
        self.job: int | None = None
        input_read, output_write = wintypes.HANDLE(), wintypes.HANDLE()
        thread_handle = wintypes.HANDLE()
        attr_buffer: Any = None
        attr_list = wintypes.LPVOID()
        try:
            security = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), None, False)
            if not self.kernel32.CreatePipe(ctypes.byref(input_read), ctypes.byref(self.input_write),
                                            ctypes.byref(security), 0):
                self._raise_last_error("CreatePipe")
            if not self.kernel32.CreatePipe(ctypes.byref(self.output_read), ctypes.byref(output_write),
                                            ctypes.byref(security), 0):
                self._raise_last_error("CreatePipe")
            self.kernel32.SetHandleInformation(self.input_write, _HANDLE_FLAG_INHERIT, 0)
            self.kernel32.SetHandleInformation(self.output_read, _HANDLE_FLAG_INHERIT, 0)
            result = self.kernel32.CreatePseudoConsole(_Coord(max(10, cols), max(2, rows)), input_read,
                                                       output_write, 0, ctypes.byref(self.pseudo))
            if ctypes.c_int32(result).value < 0:
                raise OSError(f"CreatePseudoConsole failed (HRESULT 0x{result & 0xFFFFFFFF:08x}).")
            required = ctypes.c_size_t()
            self.kernel32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(required))
            attr_buffer = ctypes.create_string_buffer(required.value)
            attr_list = ctypes.cast(attr_buffer, wintypes.LPVOID)
            if not self.kernel32.InitializeProcThreadAttributeList(attr_list, 1, 0, ctypes.byref(required)):
                self._raise_last_error("InitializeProcThreadAttributeList")
            if not self.kernel32.UpdateProcThreadAttribute(
                    attr_list, 0, _PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
                    self.pseudo, ctypes.sizeof(self.pseudo), None, None):
                self._raise_last_error("UpdateProcThreadAttribute")
            startup = _StartupInfoEx()
            startup.StartupInfo.cb = ctypes.sizeof(_StartupInfoEx)
            startup.StartupInfo.dwFlags = _STARTF_USESTDHANDLES
            startup.lpAttributeList = attr_list
            shell = command_shell.executable()
            encoding = ("$null = Add-Type -Name FreehandConsoleCodePage -Namespace Freehand "
                        "-MemberDefinition '[System.Runtime.InteropServices.DllImport(\"kernel32.dll\")] "
                        "public static extern bool SetConsoleCP(uint codePage); "
                        "[System.Runtime.InteropServices.DllImport(\"kernel32.dll\")] "
                        "public static extern bool SetConsoleOutputCP(uint codePage);'; "
                        "$null = [Freehand.FreehandConsoleCodePage]::SetConsoleCP(65001); "
                        "$null = [Freehand.FreehandConsoleCodePage]::SetConsoleOutputCP(65001); "
                        "$utf8 = [System.Text.UTF8Encoding]::new($false); "
                        "[Console]::InputEncoding = $utf8; [Console]::OutputEncoding = $utf8; $OutputEncoding = $utf8; "
                        "Import-Module PSReadLine -ErrorAction SilentlyContinue; "
                        "if (Get-Command Set-PSReadLineOption -ErrorAction SilentlyContinue) { "
                        "Set-PSReadLineOption -HistorySaveStyle SaveNothing; "
                        "if ($PSVersionTable.PSVersion.Major -lt 7) { Remove-Module PSReadLine -Force } }")
            encoded = base64.b64encode(encoding.encode("utf-16le")).decode("ascii")
            args = [shell, "-NoLogo", "-NoProfile", "-NoExit", "-EncodedCommand", encoded]
            command_line = ctypes.create_unicode_buffer(subprocess.list2cmdline(args))
            env_block = None
            info = _ProcessInformation()
            flags = _EXTENDED_STARTUPINFO_PRESENT | command_shell.win32.CREATE_SUSPENDED
            if not self.kernel32.CreateProcessW(None, command_line, None, None, False, flags, env_block, cwd,
                                                ctypes.byref(startup), ctypes.byref(info)):
                self._raise_last_error("CreateProcessW")
            thread_handle = info.hThread
            self._close_handle(input_read)
            self._close_handle(output_write)
            self.process, self.pid = info.hProcess, int(info.dwProcessId)
            self.job = command_shell.win32.create_process_job()
            if self.job and not command_shell.win32.assign_process_handle(self.job, self.process):
                command_shell.win32.close_process_job(self.job)
                self.job = None
            command_shell.win32.resume_process_thread(thread_handle)
            self._close_handle(thread_handle)
        except BaseException:
            self._close_handle(thread_handle)
            self._close_handle(input_read)
            self._close_handle(output_write)
            self.close()
            raise
        finally:
            if attr_list:
                self.kernel32.DeleteProcThreadAttributeList(attr_list)

    def _raise_last_error(self, operation: str) -> None:
        code = ctypes.get_last_error()
        raise OSError(code, f"{operation} failed: {ctypes.FormatError(code).strip()}")

    def _close_handle(self, handle: Any) -> None:
        value = handle.value if hasattr(handle, "value") else handle
        if value:
            self.kernel32.CloseHandle(handle)
            if hasattr(handle, "value"):
                handle.value = None

    def read(self, size: int = 16384) -> bytes:
        with self.lock:
            if self.closed or self.closing or not self.output_read:
                return b""
            handle = self.output_read
            self._reading.set()
        try:
            buffer = ctypes.create_string_buffer(size)
            received = wintypes.DWORD()
            if not self.kernel32.ReadFile(handle, buffer, size, ctypes.byref(received), None):
                code = ctypes.get_last_error()
                if code in (_ERROR_BROKEN_PIPE, 6):
                    return b""
                raise OSError(code, ctypes.FormatError(code).strip())
            return buffer.raw[:received.value]
        finally:
            self._reading.clear()

    def _drain_output(self, handle: Any) -> None:
        buffer = ctypes.create_string_buffer(4096)
        received = wintypes.DWORD()
        try:
            while self.kernel32.ReadFile(handle, buffer, len(buffer), ctypes.byref(received), None):
                if not received.value:
                    break
        except OSError:
            pass

    def write(self, data: bytes) -> None:
        with self.lock:
            if self.closed or self.closing or not self.input_write:
                raise BrokenPipeError("The terminal has closed.")
            self._write_handle(self.input_write, data)

    def _write_handle(self, handle: Any, data: bytes) -> None:
        view = memoryview(data)
        while view:
            written = wintypes.DWORD()
            chunk = bytes(view[:65536])
            buffer = ctypes.create_string_buffer(chunk)
            if not self.kernel32.WriteFile(handle, buffer, len(chunk), ctypes.byref(written), None):
                code = ctypes.get_last_error()
                raise OSError(code, ctypes.FormatError(code).strip())
            view = view[written.value:]

    def resize(self, rows: int, cols: int) -> None:
        if self.closed or self.closing or not self.pseudo:
            return
        result = self.kernel32.ResizePseudoConsole(self.pseudo, _Coord(max(10, cols), max(2, rows)))
        if ctypes.c_int32(result).value < 0:
            raise OSError(f"ResizePseudoConsole failed (HRESULT 0x{result & 0xFFFFFFFF:08x}).")

    def poll(self) -> int | None:
        if self.returncode is not None:
            return self.returncode
        code = wintypes.DWORD()
        if self.kernel32.GetExitCodeProcess(self.process, ctypes.byref(code)) and code.value != _STILL_ACTIVE:
            self.returncode = int(code.value)
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        milliseconds = 0xFFFFFFFF if timeout is None else max(0, min(int(timeout * 1000), 0xFFFFFFFE))
        result = self.kernel32.WaitForSingleObject(self.process, milliseconds)
        if result == _WAIT_TIMEOUT:
            raise subprocess.TimeoutExpired("powershell", timeout)
        if result != _WAIT_OBJECT_0:
            self._raise_last_error("WaitForSingleObject")
        return self.poll() or 0

    def close(self) -> None:
        with self.lock:
            if self.closed or self.closing:
                return
            self.closing = True
            pseudo, input_write, output_read = self.pseudo, self.input_write, self.output_read
            process, job = self.process, self.job

        drain = None
        if pseudo and output_read and not self._reading.is_set():
            drain = threading.Thread(target=self._drain_output, args=(output_read,), daemon=True,
                                     name="freehand-conpty-drain")
            drain.start()

        # ClosePseudoConsole broadcasts CTRL_CLOSE_EVENT to attached clients. Let
        # PowerShell leave normally and stop the remaining job before closing it.
        # If Job Object assignment failed, terminate while the root PowerShell
        # is still alive so taskkill can still discover and stop its children.
        # Letting it exit first would orphan those children.
        if process and job and self.poll() is None and input_write:
            for data, grace_ms in ((b"\x03", 100), (b"exit\r", 1500)):
                if self.poll() is not None:
                    break
                try:
                    self._write_handle(input_write, data)
                except (OSError, BrokenPipeError):
                    break
                self.kernel32.WaitForSingleObject(process, grace_ms)

        tree_stopped = bool(job and self.poll() is not None)
        if job:
            tree_stopped = command_shell.win32.wait_process_job(job, timeout=1.0)
            if not tree_stopped:
                command_shell.win32.terminate_process_job(job)
                tree_stopped = command_shell.win32.wait_process_job(job, timeout=5.0)

        if not tree_stopped and process:
            command_shell.win32.terminate_process_tree(self.pid, process, timeout=5.0)

        self._close_handle(input_write)
        if pseudo:
            self.kernel32.ClosePseudoConsole(pseudo)
            self.pseudo = wintypes.HANDLE()
        if process:
            if self.poll() is None:
                self.kernel32.WaitForSingleObject(process, 5000)
            code = wintypes.DWORD()
            if self.kernel32.GetExitCodeProcess(process, ctypes.byref(code)) and code.value != _STILL_ACTIVE:
                self.returncode = int(code.value)
            self._close_handle(process)
            self.process = wintypes.HANDLE()
        if drain is not None:
            drain.join(timeout=2.0)
            if drain.is_alive() and output_read:
                self.kernel32.CancelIoEx(output_read, None)
                drain.join(timeout=1.0)
        self._close_handle(output_read)
        self.output_read = wintypes.HANDLE()
        command_shell.win32.close_process_job(job)
        self.job = None
        with self.lock:
            self.closed = True

    def _configure_api(self) -> None:
        k = self.kernel32
        handle = wintypes.HANDLE
        lpvoid = wintypes.LPVOID
        size = ctypes.c_size_t
        k.CreatePipe.argtypes = [ctypes.POINTER(handle), ctypes.POINTER(handle),
                                 ctypes.POINTER(_SecurityAttributes), wintypes.DWORD]
        k.CreatePipe.restype = wintypes.BOOL
        k.SetHandleInformation.argtypes = [handle, wintypes.DWORD, wintypes.DWORD]
        k.SetHandleInformation.restype = wintypes.BOOL
        k.CreatePseudoConsole.argtypes = [_Coord, handle, handle, wintypes.DWORD, ctypes.POINTER(handle)]
        k.CreatePseudoConsole.restype = ctypes.c_long
        k.ClosePseudoConsole.argtypes = [handle]
        k.ClosePseudoConsole.restype = None
        k.InitializeProcThreadAttributeList.argtypes = [lpvoid, wintypes.DWORD, wintypes.DWORD,
                                                        ctypes.POINTER(size)]
        k.InitializeProcThreadAttributeList.restype = wintypes.BOOL
        k.UpdateProcThreadAttribute.argtypes = [lpvoid, wintypes.DWORD, size, lpvoid, size, lpvoid, lpvoid]
        k.UpdateProcThreadAttribute.restype = wintypes.BOOL
        k.DeleteProcThreadAttributeList.argtypes = [lpvoid]
        k.DeleteProcThreadAttributeList.restype = None
        k.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, lpvoid, lpvoid, wintypes.BOOL,
                                     wintypes.DWORD, lpvoid, wintypes.LPCWSTR,
                                     ctypes.POINTER(_StartupInfoEx), ctypes.POINTER(_ProcessInformation)]
        k.CreateProcessW.restype = wintypes.BOOL
        k.ReadFile.argtypes = [handle, lpvoid, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), lpvoid]
        k.ReadFile.restype = wintypes.BOOL
        k.WriteFile.argtypes = [handle, lpvoid, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), lpvoid]
        k.WriteFile.restype = wintypes.BOOL
        k.ResizePseudoConsole.argtypes = [handle, _Coord]
        k.ResizePseudoConsole.restype = ctypes.c_long
        k.GetExitCodeProcess.argtypes = [handle, ctypes.POINTER(wintypes.DWORD)]
        k.GetExitCodeProcess.restype = wintypes.BOOL
        k.WaitForSingleObject.argtypes = [handle, wintypes.DWORD]
        k.WaitForSingleObject.restype = wintypes.DWORD
        k.TerminateProcess.argtypes = [handle, wintypes.UINT]
        k.TerminateProcess.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [handle]
        k.CloseHandle.restype = wintypes.BOOL
        k.CancelIoEx.argtypes = [handle, lpvoid]
        k.CancelIoEx.restype = wintypes.BOOL
