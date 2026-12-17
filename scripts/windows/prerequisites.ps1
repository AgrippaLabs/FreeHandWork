function Install-FhwPrerequisites {
    param([string[]]$Packages)

    $list = $Packages -join ', '
    $manual = "Install $list manually, then reopen PowerShell and retry. Python must include the py.exe launcher."
    $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue
    if (-not $winget) { throw "WinGet unavailable. $manual" }
    $answer = Read-Host "Missing: $list. Install via WinGet now? [y/N]"
    if ($answer -notin 'y', 'yes') { throw "Setup cancelled. $manual" }
    foreach ($package in $Packages) {
        & $winget.Source install --id $package --exact --source winget
        if ($LASTEXITCODE -ne 0) { throw "WinGet failed for $package (exit $LASTEXITCODE). $manual" }
    }
    # Preserve process-only entries while picking up new user and machine installations.
    foreach ($scope in 'Machine', 'User') {
        foreach ($entry in ([Environment]::GetEnvironmentVariable('Path', $scope) -split ';')) {
            if ($entry -and $entry -notin ($env:Path -split ';')) { $env:Path += ";$entry" }
        }
    }
}
