[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $RenderDoc,
    [Parameter(Mandatory)] [string] $ReplayScript,
    [Parameter(Mandatory)] [string] $Report,
    [ValidateRange(1, 3600)] [int] $TimeoutSeconds = 180
)

$ErrorActionPreference = 'Stop'
$launcher = (Get-Item -LiteralPath $RenderDoc).FullName
$scriptPath = (Get-Item -LiteralPath $ReplayScript).FullName
$reportPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Report)
if (Test-Path -LiteralPath $reportPath) {
    throw "Report already exists at $reportPath"
}

$start = [Diagnostics.ProcessStartInfo]::new($launcher)
$start.UseShellExecute = $false
$start.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
if ($null -ne $start.ArgumentList) {
    $start.ArgumentList.Add('--python')
    $start.ArgumentList.Add($scriptPath)
} else {
    $start.Arguments = '--python "{0}"' -f ($scriptPath -replace '"', '\"')
}
$process = [Diagnostics.Process]::Start($start)
$timer = [Diagnostics.Stopwatch]::StartNew()
try {
    do {
        if ($process.WaitForExit(250)) { break }
        if (Test-Path -LiteralPath $reportPath) {
            # Give ReplayController.Shutdown time to release its resources.
            [void]$process.WaitForExit(5000)
            break
        }
    } while ($timer.Elapsed.TotalSeconds -lt $TimeoutSeconds)

    if (!(Test-Path -LiteralPath $reportPath)) {
        $errorReport = [IO.Path]::ChangeExtension($reportPath, '.log')
        if (Test-Path -LiteralPath $errorReport) {
            Get-Content -LiteralPath $errorReport -Tail 30 | Write-Host
        }
        throw "RenderDoc PID $($process.Id) did not produce $reportPath"
    }
    if ((Get-Item -LiteralPath $reportPath).Length -eq 0) {
        throw "RenderDoc produced an empty report at $reportPath"
    }
    Get-Item -LiteralPath $reportPath
}
finally {
    try {
        if (!$process.HasExited) {
            if ($PSVersionTable.PSVersion.Major -ge 6) {
                $process.Kill($true)
            } else {
                & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
            }
            if (!$process.WaitForExit(5000)) {
                throw "RenderDoc PID $($process.Id) did not exit after stop"
            }
        }
    }
    finally {
        $process.Dispose()
    }
}
