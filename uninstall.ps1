[CmdletBinding()]
param(
    [switch]$KeepEnvironment
)

$ErrorActionPreference = "Stop"
$root = [IO.Path]::GetFullPath($PSScriptRoot)
$commandDir = Join-Path $root "scripts\windows"
$venv = [IO.Path]::GetFullPath((Join-Path $root ".venv"))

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

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$entries = @($userPath -split ";" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
$target = Get-NormalizedPathEntry $commandDir
$remaining = @($entries | Where-Object {
    -not [string]::Equals((Get-NormalizedPathEntry $_), $target, [StringComparison]::OrdinalIgnoreCase)
})
if ($remaining.Count -ne $entries.Count) {
    [Environment]::SetEnvironmentVariable("Path", ($remaining -join ";"), "User")
    try { Broadcast-UserEnvironmentChange } catch {
        Write-Warning "Restart PowerShell or Windows Terminal to refresh the user PATH."
    }
    Write-Host "Removed this Freehand clone from the user PATH."
} else {
    Write-Host "This Freehand clone was not registered in the user PATH."
}

$currentEntries = @($env:Path -split ";" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
$currentRemaining = @($currentEntries | Where-Object {
    -not [string]::Equals((Get-NormalizedPathEntry $_), $target, [StringComparison]::OrdinalIgnoreCase)
})
$env:Path = $currentRemaining -join ";"

if (-not $KeepEnvironment -and (Test-Path -LiteralPath $venv)) {
    $item = Get-Item -LiteralPath $venv -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Refusing to remove .venv because it is a reparse point. Remove it manually after checking its target."
    }
    if (-not [string]::Equals([IO.Path]::GetFullPath($item.FullName), $venv,
            [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove a virtual environment outside this Freehand clone."
    }
    Remove-Item -LiteralPath $venv -Recurse -Force
    Write-Host "Removed the clone's .venv."
} elseif ($KeepEnvironment) {
    Write-Host "Kept the clone's .venv."
}

Write-Host "The source checkout and user data in ~/.freehand were left in place."
