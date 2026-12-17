[CmdletBinding()]
param(
    [ValidatePattern('^\d+\.\d+$')]
    [string]$PythonVersion = "3.12"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $root ".venv"
$versionProbe = "import sys; print('%d.%d' % sys.version_info[:2])"

function Get-PythonVersionOutput {
    param([string]$Executable, [string[]]$Arguments)

    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $output = & $Executable @Arguments 2>$null
        if ($LASTEXITCODE -eq 0) { return ($output -join "").Trim() }
    } catch {
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    return $null
}

function Get-NormalizedPathEntry {
    param([string]$Entry)

    if ([string]::IsNullOrWhiteSpace($Entry)) { return $null }
    $value = [Environment]::ExpandEnvironmentVariables($Entry.Trim().Trim('"'))
    try {
        $full = [IO.Path]::GetFullPath($value)
        $driveRoot = [IO.Path]::GetPathRoot($full)
        if ($full.Length -gt $driveRoot.Length) { return $full.TrimEnd([char[]]@('\', '/')) }
        return $full
    } catch {
        return $value.TrimEnd([char[]]@('\', '/'))
    }
}

function Test-PathEntryPresent {
    param([string[]]$Entries, [string]$Target)

    $normalizedTarget = Get-NormalizedPathEntry $Target
    foreach ($entry in $Entries) {
        if ([string]::Equals((Get-NormalizedPathEntry $entry), $normalizedTarget,
                [StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

function Broadcast-UserEnvironmentChange {
    if (-not ("FreeHandEnvironmentBroadcast" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class FreeHandEnvironmentBroadcast {
    [DllImport("user32.dll", CharSet = CharSet.Auto, SetLastError = true)]
    public static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint msg, UIntPtr wParam, string lParam, uint flags, uint timeout, out UIntPtr result);
}
"@
    }
    $result = [UIntPtr]::Zero
    [void][FreeHandEnvironmentBroadcast]::SendMessageTimeout(
        [IntPtr]0xffff, 0x001A, [UIntPtr]::Zero, "Environment", 0x0002, 5000, [ref]$result)
}

. (Join-Path $root 'scripts\windows\prerequisites.ps1')
foreach ($attempt in 1, 2) {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    $selectedVersion = $null
    $usesLauncher = $false
    if ($launcher) {
        $candidateVersion = Get-PythonVersionOutput -Executable $launcher.Source `
            -Arguments @("-$PythonVersion", "-c", $versionProbe)
        if ($candidateVersion -eq $PythonVersion) {
            $pythonSource = $launcher.Source
            $selectedVersion = $candidateVersion
            $usesLauncher = $true
        }
    }

    if (-not $usesLauncher) {
        $python = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($python) {
            $candidateVersion = Get-PythonVersionOutput -Executable $python.Source -Arguments @("-c", $versionProbe)
            if ($null -ne $candidateVersion) {
                $pythonSource = $python.Source
                $selectedVersion = $candidateVersion
            }
        }
    }

    if ($selectedVersion -eq $PythonVersion) { break }
    if ($attempt -eq 1) { Install-FhwPrerequisites -Packages "Python.Python.$PythonVersion" }
}

if ($null -eq $selectedVersion) {
    throw "Could not run Python $PythonVersion. Install that version or put it on PATH."
}
if ($selectedVersion -ne $PythonVersion) {
    throw ("Requested Python $PythonVersion, but $pythonSource reports $selectedVersion. " +
        "Install the requested version or put it first on PATH.")
}

if ($usesLauncher) {
    & $pythonSource "-$PythonVersion" -m venv $venv
} else {
    & $pythonSource -m venv $venv
}
if ($LASTEXITCODE -ne 0) { throw "Could not create the virtual environment with Python $PythonVersion." }

$venvPython = Join-Path $venv "Scripts\python.exe"
& $venvPython -m pip install $root
if ($LASTEXITCODE -ne 0) { throw "Freehand installation failed." }

$commandDir = Join-Path $root "scripts\windows"
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$userEntries = @($userPath -split ";" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$pathRegistered = $true
$pathChanged = $false
if (-not (Test-PathEntryPresent -Entries $userEntries -Target $commandDir)) {
    $updatedUserPath = if ([string]::IsNullOrWhiteSpace($userPath)) { $commandDir } else { "$userPath;$commandDir" }
    try {
        [Environment]::SetEnvironmentVariable("Path", $updatedUserPath, "User")
        $pathChanged = $true
    } catch {
        $pathRegistered = $false
        Write-Warning "Freehand installed, but the user PATH could not be updated: $($_.Exception.Message)"
    }
}
if ($pathChanged) {
    try {
        Broadcast-UserEnvironmentChange
    } catch {
        Write-Warning "Restart PowerShell or Windows Terminal to refresh the user PATH."
    }
}

$processEntries = @($env:Path -split ";" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if (-not (Test-PathEntryPresent -Entries $processEntries -Target $commandDir)) {
    $env:Path = "$commandDir;$env:Path"
}

Write-Host "Freehand is installed in $venv."
if ($pathRegistered) {
    Write-Host "Added this installation to your user PATH: $commandDir"
    Write-Host "Open a new PowerShell window, then run: freehand"
}
Write-Host "For this PowerShell window: `$env:Path = `"$commandDir;`$env:Path`""
Write-Host "Then run: freehand"
