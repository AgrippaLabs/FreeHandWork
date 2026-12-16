# Windows validation

This page summarizes local validation of the native Windows candidate on Windows 10. It does not claim validation
on Windows 11, macOS, or Linux. Host-specific paths, session identifiers, raw logs, screenshots, and local audit
artifacts are omitted.

Commit IDs below refer to the pre-publication development tree, not the public Git history.

## Results

| Check | Result |
| --- | --- |
| Atomic replacement regressions | 3 passed: reader lock retry, old file preserved, temporary file cleanup |
| ConPTY startup and shutdown | 3 consecutive passes; 30 s startup budget, 8 s close limit |
| Process lifecycle | 3 passed: timeout/cancel, owner crash, detached background survival |
| Native Windows suite | 75 passed, 1 skipped, 118 deselected; final affected targets: 4 passed |
| Python 3.9 compatibility | Python 3.9.13 imported all 14 runtime modules and parsed 9 changed runtime files |
| Pyflakes | Passed |
| Upstream git diff check | Passed |
| Desktop build dependency contracts | Passed |
| Desktop updater and release-updater tests | 24 + 22 passed |
| Desktop npm audit | No unreviewed advisories; GHSA-c6wh-w8c3-cv3g remains an explicit reviewed exception |

The skipped case depends on the launch environment. An earlier run lacked a selectable PowerShell 7 executable.
A repeat on `b30567f` selected the package-scoped 7.7.1 executable and skipped the generic WindowsApps alias case.
One final-tree run hit the existing 10-second shell-child discovery timeout; its isolated rerun passed in 6.07 seconds.
The Python 3.9 runtime used for the import check was temporary and removed afterward. No system Python installation
or project dependency was changed.

## PowerShell measurements

These are local observations, not performance guarantees.

| Measurement | Result |
| --- | --- |
| Windows PowerShell 5.1 fresh process launch | Five runs: 0.70–1.56 seconds |
| Windows PowerShell 5.1 ConPTY first prompt | Three runs: 2.45–3.09 seconds |
| PowerShell 7.7.1 MSIX, direct launch | First observed launch: 15.78 seconds; later launches: 5.56–6.97 seconds |
| PowerShell 7 WindowsApps alias activation | Two launches: 4.12 and 3.43 seconds; both returned exit code 0 |
| PowerShell 7.7.1 ConPTY first prompt and close | 7.89 seconds and 0.30 seconds |

Single-operation initialization samples were: Add-Type, 634 ms in PowerShell 5.1 and 4.77 seconds in PowerShell 7;
UTF-8 console encoding, 25 ms and 187 ms; PSReadLine import, 136 ms and 731 ms. These operations support the Win32
console bridge and interactive editing, so no caching or warm-up was added. The default resolver excludes the
generic WindowsApps App Execution Alias because it cannot be launched suspended for Job Object assignment; the
normal shell therefore remained Windows PowerShell 5.1. The alias was invoked directly only for its activation
measurement.

## Process lifecycle review

Command processes normally join a Job Object before they resume. Active shell and one-shot commands arm
`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`; when the root command exits, the runtime clears that flag so intentionally
detached background work survives normal completion. MCP programs use the default unarmed job, and ConPTY keeps
its explicit-close behavior. Timeout and cancellation still terminate the process tree.

A controlled parent-crash check reproduced an active command and its `Start-Process` descendant surviving their
owner. Regression tests now verify both are stopped when the owner exits, and that a detached child survives when
its command exits normally. MCP remains on the unarmed `start_program` path. A separate synthetic test
forced an owner exit before job assignment. The child remained suspended after one second. The driver cleaned it up.
This narrow launch interval is a known limitation, not covered by the post-assignment crash guarantee.

## Source preview acceptance · 2026-12-16

The independent source checkout at `c0fa811` uses the `b30567f` runtime. Offline tests did not contact a model.

- `pytest -q --suite=windows`: 75 passed, one generic WindowsApps alias case skipped, 118 deselected.
  The ACP/MCP cancellation test finished without the earlier HTTP response traceback.
- A fresh clone in a path with spaces installed via Windows PowerShell 5.1. A second install via PowerShell 7
  kept exactly one launcher entry. Both launchers reported 0.1.5. Uninstall restored the previous user PATH.
- Windows Terminal / PowerShell 7.7.1 and Console Host / Windows PowerShell 5.1: real GUI automation and visual
  review of captured frames confirmed Cyrillic output, clipboard paste, cancellation, the returning prompt and
  a clear terminal after `/quit` (exit 0). This is not continuous video or a human usability study.
- The frozen CLI ran. The first Desktop build timed out at block-map creation. Repackaging the same unpacked
  application with electron-builder completed the unsigned x64 NSIS installer, block map and update metadata.
  No Desktop installation, signing, hosted release or live update was tested.

Windows 11, macOS, Linux and remote GitHub Actions remain outside the local acceptance scope.

## Managed CLI refresh · 2026-12-16

At `b459286` the Windows suite passed 83 tests; one alias-dependent case was skipped and 135 were deselected.
The extra checks cover stable branch selection, failed activation, lock contention, stale callers, rollback,
source pinning and cmd.exe parsing of the two-line selection file with both LF and CRLF. The checkout installer
remains available, but only the [managed installer](updates.md) configures a release channel.
