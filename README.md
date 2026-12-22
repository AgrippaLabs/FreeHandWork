# FreeHandWork

[English](README.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) ·
[한국어](README.ko.md) · [Español](README.es.md) · [Français](README.fr.md)

![FreeHandWork — Windows, PowerShell and ConPTY](docs/assets/fhw.svg)

**[Download stable ZIP](https://github.com/AgrippaLabs/FreeHandWork/archive/refs/heads/fhw-stable.zip)**

[v0.1.6-fhw.4 · Windows Community Preview](docs/releases/0.1.6-fhw.4.md)

### `/go 2.1` · Intelligent AUTO

Start a task in the terminal or Web with `/go Check the build and fix failing tests` or simply type:

```text
Запусти режим go и проверь сборку
```

New tasks use **AUTO / Balanced** (120 steps, 750,000 reported tokens, 2 hours of active work).
Use `/go budget` or “Покажи бюджет задачи”, `/go pause`, `/go resume` and `/go confirm` after reviewing the result.
Resuming may incur charges. [Profiles, direct requests and recovery](docs/go.md).

**Intelligent AUTO** estimates steps, tokens and active time, reserving part of the budget for verification.
The model can revise its estimate but cannot raise hard limits on its own. Ask “How much budget is left?”
or “Pause this task”. Natural-language requests use the model and can incur charges. Use slash commands
for direct local control.

#### `/go` commands

```text
/go Check the build and fix errors
/go --profile economy Review the documentation
/go --budget manual --steps 12 --tokens 80000 Check the tests
```

| Command | Action |
|---|---|
| `/go` | Open the task menu in the terminal or show status |
| `/go status` | Show the goal, usage and stop reason |
| `/go budget` | Inspect limits and usage |
| `/go budget auto economy` | Switch to the economy profile |
| `/go budget --total-tokens 500000` | Set a cumulative ceiling, not an increment |
| `/go pause` | Pause work without undoing changes |
| `/go resume` | Continue with the remaining budget |
| `/go edit <goal>` | Revise an idle task, then resume explicitly |
| `/go confirm` | Accept a reported result without a model call |
| `/go cancel` | Cancel an idle task and archive it |
| `/go clear` | Remove task state and backups, not the chat |
| `/go history` | List archived tasks |
| `/go history show N` | Inspect entry N |
| `/go history copy N` | Start or stage a copy of entry N |
| `/go history delete N` | Delete archive entry N |
| `/go recover` | Restore missing or damaged state from backup |
| `/go accept-next` | Accept the report and start the staged goal |
| `/go replace` | Cancel the old task and start the staged goal |
| `/go start-next` | Start the staged goal after confirmation or cancellation |
| `/go discard-next` | Drop only the staged goal |
| `/go accept-source` | Accept a reviewed billing source change before resuming |
| `/go help` | Show help |

---

**A coding agent in your Windows terminal.** Explore a codebase, edit files and run tests in native PowerShell.
No WSL, no Git Bash, no shell translation.

FreeHandWork (FHW) is an independent fork of [Microsoft FreeHand](https://github.com/microsoft/FreeHand).
Same `freehand` command, compatible sessions, and the same model-driven workflow. Linux and macOS retain Bash.

[Quick start](#start) · [Updates](#updates) · [Windows 10 checks](docs/windows10-validation.md) ·
[Architecture](docs/fhw.md) · [Support the developers](#support)

> **Source preview** for Windows 10 (1809+) and Windows 11. Locally tested on Windows 10.
> This preview does not ship Desktop installers.

## What changes on Windows

| Area | Behavior |
| --- | --- |
| Shell | Prefer PowerShell 7 when eligible; fall back to built-in 5.1. No Bash translation. |
| Processes | Job Objects track active commands. A normal exit can leave intentional background work running. |
| Terminal | ConPTY backs the web terminal. The CLI handles Unicode paste and uses a text logo on limited fonts. |
| Sessions | Atomic file replacement retries brief Windows file locks and preserves the previous file on failure. |

The agent still decides which commands to run and what to keep in its context. FHW does not add a planner or a
second agent. [Design, limits and reproducible checks](docs/fhw.md) · [Uninstall](docs/windows.md#install)

<a id="start"></a>

## Choose one installation

> Setup checks Python, plus Git and uv for managed installs. If anything is missing, it offers to install
> the listed packages via WinGet. Type `y` to agree or press Enter to cancel. Without WinGet, install them
> manually and reopen PowerShell. Windows may request elevation for individual packages.

**Trying FHW?** Start from a ZIP below. **Want updates and rollback?** Skip to the
[managed Git installation](#updates). Keep the two installations separate.

## Install from source

**Windows 10 1809+ or Windows 11** · Python 3.12 · Windows PowerShell 5.1 or PowerShell 7.
Git is recommended for cloning and undo. Only Windows 10 has been validated locally for this fork.

Use **Code → Download ZIP** and extract it, or clone the URL shown under **Code**. Open PowerShell in the directory
containing `install.ps1`. Review the script before running it. No administrator privileges are needed.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
.\.venv\Scripts\freehand.exe --version
```

The installer creates `.venv` here and adds this checkout's launcher to your user `PATH`. Keep this directory.
Open a new PowerShell window. If you already use FreeHand, check `Get-Command freehand -All` before continuing.
For an isolated installation without PATH changes, see [side-by-side use](docs/fhw.md#side-by-side-use).

> **Source preview, not a Microsoft distribution.** `pip install freehand-ai` and Microsoft's release assets install
> upstream, not FHW. This fork does not offer a verified public Windows installer yet.

## First session

Use a repository you trust. Commands run with your permissions and can change files. For untrusted projects use an
isolated environment. Model requests may include source code and command output. [Data flow](docs/security.md)

```powershell
freehand login
freehand
```

Try this without asking the model to change anything:

> Find the test that covers cancelling a command. Explain what it checks and cite the file. Do not edit anything.

Inside FreeHand, `!$PSVersionTable.PSVersion` checks the shell used for commands. Run `/quit` to return to PowerShell.

| To… | Run in PowerShell |
| --- | --- |
| Continue the last session in this directory | `freehand -c` |
| Open the local web workbench | `freehand web` |
| Inspect available MCP commands | `freehand mcp --help` |
| Start the editor protocol over stdio | `freehand acp` |

<a id="updates"></a>

## Install with updates

From the extracted ZIP, review the installer. The following commands use the AgrippaLabs `fhw-stable` branch.
Requires Git, Python 3.12 with `py.exe` and uv. You do not need Git beforehand to download the ZIP.

```powershell
$url = 'https://github.com/AgrippaLabs/FreeHandWork.git'
$root = Join-Path $env:LOCALAPPDATA 'FreeHandWork-Runtime'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-runtime.ps1 -Root $root -Source $url -AddToPath
& "$root\bin\freehand.cmd" --version
```

Open a new PowerShell window. Check that `FreeHandWork-Runtime` comes first and the version includes
`FreeHandWork` and a build ID. Run `freehand login` and `freehand` in your project directory.

```powershell
Get-Command freehand -All
freehand --version
```

| Action | Command |
| --- | --- |
| Check for a newer build without installing it | `freehand update --check` |
| Stage and verify a build, then restart the CLI to use it | `freehand update` |
| Switch back to the previous local build offline | `freehand update --rollback` |

Updates follow `fhw-stable`, not `main`, PyPI or GitHub Releases. Each build has its own environment.
Rollback requires a previous build and does not restore user data. `build unmanaged` means there is no channel.
[Recovery & removal](docs/updates.md) · [Windows guide](docs/windows.md)

## Remove from PATH

From the original folder run `.\uninstall.ps1` for the checkout or `.\install-runtime.ps1 -RemoveFromPath`
for managed installs. Session data is retained.

## Documentation

[CLI](docs/usage.md) · [Providers and settings](docs/config.md) · [Web](docs/web-ui.md) · [ACP](docs/acp.md) ·
[Desktop build](desktop/README.md) (Node 22.12+) · [Contributing](CONTRIBUTING.md) · [Support](SUPPORT.md)

## Origin and license

Independent fork of [Microsoft FreeHand](https://github.com/microsoft/FreeHand/tree/e4bfb39), not affiliated with or
endorsed by Microsoft. The CLI and package retain upstream names for compatibility. The upstream
[v0.1.6 preview](https://github.com/microsoft/FreeHand/releases/tag/v0.1.6) is not a release of this fork.
[MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Reporting security issues](SECURITY.md)

## Roadmap

A clearer TUI. A Desktop app that feels at home on Windows. The same familiar workflow on more operating systems.

<a id="support"></a>

## Developers & support

**whiteengineer** · <rezidento.666@gmail.com>

**dedengineer** · <wifidead@gmail.com>

If FHW helps you, donations are welcome and entirely optional. Verify the network and address before sending.

| Asset | Network | Address |
| --- | --- | --- |
| ETH | Ethereum | `0x7C655F3F80d0990a299b987a668a3EE7146622d2` |
| BTC | Bitcoin | `bc1qwz4wmgzhwqh7xaqaa7dcpcpml293zn0mmwdr54` |
| USDT | TRON (TRC-20) | `TMN9aEwK6csVHeVpxN3fJsn1ESGXW5wz65` |
