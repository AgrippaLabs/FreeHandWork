# FreeHandWork: Windows integration

[English](../README.md) · [Русский](../README.ru.md) · [Windows](windows.md) · [Local results](windows10-validation.md)

FHW is an independent source fork of [Microsoft FreeHand](https://github.com/microsoft/FreeHand/tree/31462c9).
The Windows integration is in the same Python codebase. There is no additional agent, proxy or shell translator.
Use `git rev-parse HEAD` for a checkout. [Managed builds](updates.md) show the commit in `freehand --version`.

## Side-by-side use

To try the fork without changing your user PATH, open PowerShell in the extracted source directory. This variant
keeps login state and sessions separate for the current shell. Set the same `FREEHAND_HOME` next time.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
$fh = (Resolve-Path .\.venv\Scripts\freehand.exe).Path
$env:FREEHAND_HOME = Join-Path $env:LOCALAPPDATA 'FreeHandWork'
& $fh --version
```

Change to a trusted project directory. Run `& $fh login` and `& $fh`. Without the override both versions use
`~/.freehand`. Do not edit the same session simultaneously. To update a source installation, reinstall after pulling.
On macOS or Linux use `python3 -m venv .venv` and `.venv/bin/python -m pip install .`; the CLI is `.venv/bin/freehand`.
Do not use upstream download scripts to install this fork.

## Review map

| Boundary | Implementation | What to check |
| --- | --- | --- |
| Command selection | [shell.py](../src/freehand/runtime/shell.py) | PowerShell 7 or 5.1; Bash on POSIX |
| Process lifetime | [win32.py](../src/freehand/runtime/win32.py) | Assignment before resume; crash vs. normal exit |
| Web terminal | [conpty.py](../src/freehand/conpty.py) | Drain pending output while closing the console |
| Session writes | [osutil.py](../src/freehand/runtime/osutil.py) | Temporary reader locks; preservation on error |
| Acceptance | [Windows tests](../tests/test_windows_support.py) | Native commands, paste, cancellation and shutdown |

An active shell command uses a Windows Job Object when assignment succeeds. Normal observed exit disarms automatic
cleanup so deliberately detached work can continue. MCP servers and ConPTY have separate lifetimes. This is not a
sandbox. If the owner crashes **after creating a suspended child but before assigning the job**, that child may
remain suspended. The ordinary cancellation and post-assignment crash tests do not cover this interval.

## Reproduce the checks

From the repository root with Git, Python 3.12 and uv:

```powershell
uv sync --locked --extra dev --python 3.12
uv run --no-sync pyflakes src tests .github/scripts
uv run --no-sync pytest -q --suite=windows -rs
```

Use the [terminal check](windows.md#manual-terminal-smoke-check) in both console hosts. Do not use real model requests
for offline tests. For a change targeting upstream, keep Windows runtime, UI, Desktop and fork branding separate.
Compare only the relevant commits against the upstream base; the fork landing pages are not upstream changes.

## Distribution boundary

The source keeps the upstream `freehand-ai` package name, `freehand` command and Desktop application ID. Desktop
update metadata still references Microsoft, not FHW. A local [Desktop build](../desktop/README.md) is for evaluation,
not a separate update channel. Do not install it over an existing FreeHand desktop installation. Publish neither a
wheel under the upstream name nor a branded Desktop installer without separate package identity and update handling.
No hosted checks, signed binaries or performance claims are implied by the local validation report.
