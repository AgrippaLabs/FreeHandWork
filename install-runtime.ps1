[CmdletBinding()]
param(
    [string]$Root = (Join-Path $env:LOCALAPPDATA 'FreeHandWork-Runtime'),
    [string]$Source,
    [string]$Uv = 'uv.exe',
    [switch]$Rollback,
    [switch]$AddToPath,
    [switch]$RemoveFromPath
)

$ErrorActionPreference = 'Stop'
if (-not $Source) { $Source = $PSScriptRoot }
$Root = [IO.Path]::GetFullPath($Root)
$bin = Join-Path $Root 'bin'
$launcher = Join-Path $bin 'freehand.cmd'
if ($AddToPath -and $RemoveFromPath) { throw 'Select one PATH operation.' }
if ($Root.Contains(';')) { throw 'Use a path without a semicolon.' }
if ($Rollback -and ($RemoveFromPath -or $AddToPath)) { throw 'Rollback cannot change PATH.' }
$code = 'import sys; sys.path.insert(0, sys.argv.pop(1)); from freehand.fhw import setup; sys.exit(setup())'
if ($Rollback) {
    & py.exe -3.12 -I -c $code (Join-Path $PSScriptRoot 'src') $Root --rollback
    if ($LASTEXITCODE -ne 0) { throw 'No valid rollback build. Current selection unchanged.' }
    return
}
if (-not $RemoveFromPath) {
    $uvPath = (Get-Command $Uv -CommandType Application -ErrorAction Stop).Source
    $gitPath = (Get-Command git.exe -CommandType Application -ErrorAction Stop).Source
    & py.exe -3.12 -I -c $code (Join-Path $PSScriptRoot 'src') $Root $Source $gitPath $uvPath
    if ($LASTEXITCODE -ne 0) { throw 'FreeHandWork setup did not finish.' }
    & $launcher --version
    if ($LASTEXITCODE -ne 0) { throw 'FHW launcher check failed.' }
    Write-Host "Launcher: $launcher"
}
if ($AddToPath -or $RemoveFromPath) {
    if (-not (Test-Path -LiteralPath (Join-Path $Root 'channel.json'))) { throw 'Not a managed FHW runtime.' }
    foreach ($scope in 'User','Process') {
        $before = [Environment]::GetEnvironmentVariable('Path', $scope)
        $other = @($before -split ';' | Where-Object { $_.Trim().TrimEnd('\') -ne $bin })
        if ($AddToPath) { $other = @($bin) + $other }
        $after = $other -join ';'
        if ($before -cne $after) { [Environment]::SetEnvironmentVariable('Path', $after, $scope) }
    }
    Write-Host 'Restart your terminal and check Get-Command freehand -All.'
}
