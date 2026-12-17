# Windows

> Setup checks Python, plus Git and uv for managed installs. If anything is missing, it offers to install
> the listed packages via WinGet. Type `y` to agree or press Enter to cancel. Without WinGet, install them
> manually and reopen PowerShell. Windows may request elevation for individual packages.

[Managed CLI updates and rollback](updates.md) · Separate from the checkout installer below.

Freehand's CLI and web workbench run natively on Windows 10 version 1809 or later and Windows 11. The model's command
tool runs in PowerShell; Linux and macOS continue to use Bash. Windows does not need WSL, Git Bash, or `bash.exe`.
The integrated web terminal uses Windows ConPTY, available starting with Windows 10 version 1809.
The TUI keeps its Braille logo when the output encoding and terminal font support it. On classic Windows Console,
Freehand checks the active font and uses a text header if it lacks the logo's glyphs. To show the logo in classic
PowerShell, set the console font to **Cascadia Mono**. In Windows Terminal, set the PowerShell profile's font face to
**Cascadia Mono** under **Settings → PowerShell → Appearance**. This avoids replacement-square glyphs without changing
PowerShell's machine-wide code page or font settings.

## Install

Install Python 3.12. Clone **this fork** using the URL in the Code menu or download and extract its ZIP.
Open PowerShell in the directory containing `install.ps1`. For an isolated setup without PATH changes, see
[side-by-side use](fhw.md#side-by-side-use). Do not install the upstream PyPI package to get FreeHandWork.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

The script creates a local `.venv`, installs Freehand there, and adds this clone's `scripts\windows` launcher folder to
the current user's `PATH` (not the machine-wide `PATH`). Re-running it updates the installation without adding duplicate
PATH entries. The launcher resolves the `.venv` relative to the clone, so Python and pip in other shells keep their
usual resolution. Open a new PowerShell window after installation to run `freehand` from any directory. In the window
that ran the installer, use the activation command it prints, then run `freehand`. If you move the clone, run the
installer again. The installed command can also be run directly:

```powershell
.\.venv\Scripts\freehand.exe --version
.\.venv\Scripts\freehand.exe login
.\.venv\Scripts\freehand.exe
```

To remove this clone's launcher from the user `PATH` and delete its `.venv`, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
```

Pass `-KeepEnvironment` to leave `.venv` in place. The source checkout and user data in `%USERPROFILE%\.freehand` are
preserved. If you installed the desktop app, remove it through **Settings → Apps → Installed apps → Freehand**; this
also preserves your user data.

To add this clone's launcher to the current PowerShell window manually:

```powershell
$env:Path = "$PWD\scripts\windows;$env:Path"
freehand --version
```

Git is used for per-turn undo and tracked-file lookup. Freehand's shell execution does not require Git. The installer
requires Python 3.12 by default; pass `-PythonVersion 3.10` or a newer supported version to choose another Python.
It prefers `py.exe` for the requested version, then checks `python.exe` on `PATH` if the launcher cannot provide it.
The selected interpreter must match the requested version before the installer creates the virtual environment.

## Shell behavior

Freehand prefers a PowerShell 7 executable found on `PATH` or in its standard install locations, then uses Windows
PowerShell 5.1 (`powershell.exe`). It filters the generic WindowsApps alias at
`%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe`. A package-scoped alias directory such as
`%LOCALAPPDATA%\Microsoft\WindowsApps\Microsoft.PowerShell_8wekyb3d8bbwe` can be added to `PATH`; Freehand then
selects its `pwsh.exe` and uses the native Windows process-tree cleanup path. Without an eligible PowerShell 7 path,
it uses 5.1. The same selection applies to interactive sessions, headless prompts, web sessions, MCP command bridges,
and ACP prompts. The model receives a `powershell` tool and PowerShell syntax. On macOS and Linux it receives `bash`
and Bash syntax.

Commands run in the session's configured working directory, with its shell environment policy. Freehand writes
temporary UTF-8 PowerShell scripts, preserves paths containing spaces and Unicode, streams output into the session,
and returns the exit code. The configured command timeout applies to both shells. Ctrl+C and cancellation request
termination of the command tree. See [process lifetime and limits](fhw.md#review-map).

Windows `.cmd` and `.bat` MCP entry points are invoked through PowerShell. ACP uses UTF-8 JSON Lines over stdio; its
private ACP-to-MCP bridge uses an authenticated local loopback connection on Windows and does not open a public port.
MCP results stay scoped to the session as on other platforms.

The web workbench terminal starts PowerShell in ConPTY and carries UTF-8 input and output. It does not save
PSReadLine history to your profile; Windows PowerShell 5.1 uses the built-in line editor to preserve Unicode input.
The terminal requires Windows 10 version 1809 or later. PowerShell 5.1 ships with supported Windows versions;
PowerShell 7 is optional.

The TUI copies local selections through the Windows Unicode clipboard API. In SSH sessions it asks the terminal to
copy with OSC 52 instead; the terminal must support that sequence.

## CI

The Windows CI job runs shell, path, timeout and process-tree checks, plus ACP and MCP integration tests. A Windows
desktop build creates the self-contained CLI and an NSIS installer without Bash. The regular core and browser CI jobs
continue to run on macOS and Linux to protect Bash behavior.

## Manual terminal smoke check

Run this once in a Windows Terminal PowerShell 7 profile and once in classic Console Host with
Windows PowerShell 5.1. From the repository root, point the venv at the checked-out source and start a workspace with
spaces in its path:

```powershell
$repo = (Get-Location).Path
$env:PYTHONPATH = (Resolve-Path .\src).Path
$work = Join-Path $env:TEMP 'FreeHand smoke workspace'
New-Item -ItemType Directory -Force $work | Out-Null
Set-Location $work
& "$repo\.venv\Scripts\python.exe" -m freehand
```

In FreeHand, run `!Write-Output 'Проверка Unicode: ёжик'`, then paste a second Unicode command with Ctrl+V. Resize the
window. Run `!Start-Sleep -Seconds 30` and interrupt it with Ctrl+C. Finish with `/quit`. Confirm output stays readable,
the command stops, the prompt returns without a crash or leftover session text, and
the workspace path with spaces works. Accept the workspace trust prompt if FreeHand shows it.
