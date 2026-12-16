# FreeHandWork updates · Windows CLI

> Setup checks Python, plus Git and uv for managed installs. If anything is missing, it offers to install
> the listed packages via WinGet. Type `y` to agree or press Enter to cancel. Without WinGet, install them
> manually and reopen PowerShell. Windows may request elevation for individual packages.

[Русский](updates.ru.md) · [README](../README.md) · [Architecture](fhw.md)

```text
Microsoft FreeHand → review in FHW main → explicit promotion to fhw-stable → installed CLI
```

`main` is for development. Only the commit at `refs/heads/fhw-stable` in the selected repository is offered.
There is no automatic pull from Microsoft or PyPI, background polling, or automatic switch during a session.
This is a Git source channel, not GitHub Releases, a signature service or a Desktop updater.

## Install a managed copy

Use Windows, Python 3.12 with `py.exe`, Git, and [uv](https://docs.astral.sh/uv/). Run from a reviewed FHW checkout.
Choose a persistent, user-writable folder outside your checkout. Keep Python, Git and uv installed.

```powershell
$root = Join-Path $env:LOCALAPPDATA 'FreeHandWork-Runtime'
.\install-runtime.ps1 -Root $root -AddToPath
& "$root\bin\freehand.cmd" --version
```

By default the source is **the local checkout**. It must have a local `fhw-stable` branch, not just
`origin/fhw-stable`. Local installations see promotions only when the local branch advances. A source ZIP has no Git
refs. To follow a published fork directly, use the following **instead**, replacing `OWNER` with its trusted owner:

```powershell
.\install-runtime.ps1 -Root $root -Source 'https://github.com/OWNER/FreeHandWork.git' -AddToPath
```

Only use a source you trust to execute code as your account. A commit hash identifies contents, not the author.
No hosted FHW channel is implied by this example. Changing sources requires a different root. Use `-Uv` for a fixed
path to `uv.exe` if necessary. Re-run setup with the same source if Git, Python or uv moves. To avoid modifying PATH,
omit `-AddToPath` and use the full launcher path. If PowerShell blocks local scripts, review the installer before
running it with `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-runtime.ps1` and your options.

## Use and recover

Open a fresh terminal. If several installations exist, `Get-Command freehand -All` must show the intended launcher
first. An old upstream CLI may still install Microsoft code on `update`. Check `--version` **before** updating.

```powershell
freehand --version         # FreeHandWork, package version and 12-character Git build ID
freehand update --check    # query the stable ref only; no builds or activation
freehand update            # stage, verify and switch for new processes
freehand update --rollback # use the previous verified local build; no network needed
```

A managed install keeps an independent `.venv` per commit. Git fetch refuses a rewritten channel history.
`uv sync --locked --no-dev --no-editable` uses the committed lockfile. A temporary launcher checks the build ID and
update flags before replacing `active.txt` atomically. Only one updater may run at a time. The previous build is
retained. Repeating rollback swaps the last two selections; `update` returns to stable. No previous version exists
on the first install. Restart the CLI and any long-running web process to pick up changes.

- `build unmanaged` means a checkout, `install.ps1`, a regular package or Desktop. No in-place upgrade is attempted.
- The launcher is stable; keep `bin`, `channel.json`, `channel.git`, `active.txt` and `releases` together.
- If the current CLI cannot start, run `.\install-runtime.ps1 -Root $root -Rollback` from a working FHW checkout.
- Interrupted builds may leave an incomplete directory. Inspect the reported path before moving it aside. Never
  remove either release listed in `active.txt` or a release still used by a running process.
- `.\install-runtime.ps1 -Root $root -RemoveFromPath` unregisters only this launcher. It does not delete files.
- Selection changes do not migrate or roll back user data. Keep backups. Use a separate `FREEHAND_HOME` for testing.

## Maintainers: promote a tested commit

Run checks on the exact clean revision first. Keep the stable branch fast-forward only. For a **local** channel,
from the development clone, replace the example value with the full SHA that passed review:

```powershell
$approved = 'REVIEWED_FULL_COMMIT_SHA'
$target = git rev-parse --verify "$approved^{commit}"
if ($LASTEXITCODE -ne 0) { throw 'Unknown commit' }
git merge-base --is-ancestor $target main
if ($LASTEXITCODE -ne 0) { throw 'Commit is not on main' }
$old = git rev-parse --verify --quiet refs/heads/fhw-stable
if ($old) {
    git merge-base --is-ancestor $old $target
    if ($LASTEXITCODE -ne 0) { throw 'Non-fast-forward promotion' }
    git update-ref refs/heads/fhw-stable $target $old
} else {
    git branch fhw-stable $target
}
if ($LASTEXITCODE -ne 0) { throw 'Promotion failed' }
```

Publishing the branch is a separate, deliberate maintainer action. Protect it with required reviews and green CI
before offering a hosted channel. Ship a revert as a new commit instead of force-pushing an earlier release.
