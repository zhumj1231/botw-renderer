[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Renderer,
    [Parameter(Mandatory)] [string] $TarreyAssets,
    [Parameter(Mandatory)] [string] $SnowAssets,
    [string] $HillsideAssets,
    [Parameter(Mandatory)] [string] $OutputDirectory,
    [ValidateSet(4188, 12902, 78333, 85916, 133790, 142924)] [int[]] $Frame = @(4188, 12902, 78333, 85916, 133790, 142924),
    [ValidateSet('registered', 'stock')] [string] $Mode = 'registered',
    [string] $RenderDocCmd,
    [ValidateSet('1280x720', '640x360')] [string] $Resolution = '1280x720',
    [ValidateRange(1, 86400)] [int] $RendererTimeoutSeconds = 480,
    [switch] $WarmPrecipitation,
    [switch] $ObservedMoisture,
    [switch] $CubeTerrainDiffuse,
    [switch] $CubeTerrainAnalyzer,
    [switch] $FieldGrassGbuffer,
    [double] $GrassReach,
    [string] $StoneFixture,
    [switch] $LocalObjectLighting,
    [ValidateRange(2, 256)] [int] $TerrainCenteredGrid,
    [switch] $TerrainClipmapHeight,
    [string] $ShadowSplits,
    [switch] $NativeShadowProjection,
    [switch] $RegisteredSnowWind,
    [switch] $RegisteredHillsideWind,
    [string] $CloudCaptureState,
    [ValidateRange(0, 5)] [int] $CaptureCubeFace,
    [switch] $AuthoredLocalLights,
    [string] $LocalLightOcclusionBake,
    [string] $TarreyEffectProbe,
    [switch] $DistortedParticleAlpha,
    [switch] $TerrainObjectOverlap,
    [switch] $AuthoredLightObjectReceivers
)

$ErrorActionPreference = 'Stop'
if (!$RenderDocCmd -and !$PSBoundParameters.ContainsKey('RendererTimeoutSeconds') -and $env:BOTW_RENDERER_TIMEOUT_SECS) {
    $configuredTimeout = 0
    if (![int]::TryParse($env:BOTW_RENDERER_TIMEOUT_SECS, [ref] $configuredTimeout) -or
        $configuredTimeout -lt 1 -or $configuredTimeout -gt 86400) {
        throw 'BOTW_RENDERER_TIMEOUT_SECS must be an integer from 1 to 86400.'
    }
    $RendererTimeoutSeconds = $configuredTimeout
}

function Invoke-DirectBaselineRenderer {
    param([string] $Executable, [string[]] $Arguments, [string] $LogDirectory, [int] $FrameId,
          [int] $TimeoutSeconds, [switch] $OwnsChildProcesses)

    $memoryReserve = 0
    if ($env:BOTW_RENDERER_MEMORY_RESERVE_MIB -and
        (![int]::TryParse($env:BOTW_RENDERER_MEMORY_RESERVE_MIB, [ref] $memoryReserve) -or $memoryReserve -lt 1)) {
        throw 'BOTW_RENDERER_MEMORY_RESERVE_MIB must be a positive integer.'
    }
    if ($memoryReserve) {
        $available = (Get-CimInstance Win32_OperatingSystem -ErrorAction Stop).FreePhysicalMemory / 1024
        if ($available -lt $memoryReserve + 4096) { throw 'Insufficient available memory for this renderer capture.' }
        $lowestAvailableMiB = $available
        $highestWorkingSetMiB = 0
    }
    # Quote Windows arguments, doubling backslashes before embedded and closing quotes.
    $commandLine = ($Arguments | ForEach-Object {
        '"' + ($_ -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
    }) -join ' '
    $attempt = [guid]::NewGuid().ToString('N').Substring(0, 12)
    $stdout = Join-Path $LogDirectory "$FrameId-$attempt.out.log"
    $stderr = Join-Path $LogDirectory "$FrameId-$attempt.err.log"
    if ($stdout.Length -ge 260 -or $stderr.Length -ge 260) {
        throw "Renderer log path is too long. Use a shorter output directory than $LogDirectory."
    }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $process = Start-Process -FilePath $Executable -ArgumentList $commandLine `
        -WorkingDirectory (Get-Location).ProviderPath -WindowStyle Hidden `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
    try {
        # Keep the original process handle until cleanup finishes.
        $null = $process.Handle
        Write-Host "Renderer PID $($process.Id), timeout ${TimeoutSeconds}s, logs $stdout and $stderr"
        $nextMemoryCheck = 1000
        while ($true) {
            $remaining = [Math]::Max(0, 1000 * $TimeoutSeconds - $clock.ElapsedMilliseconds)
            if ($process.WaitForExit([int] [Math]::Min(250, $remaining))) {
                return [pscustomobject] @{ ExitCode = $process.ExitCode; TimedOut = $false; Stdout = $stdout; Stderr = $stderr }
            }
            if ($remaining -eq 0) {
                Write-Warning "Renderer PID $($process.Id) reached its wall-clock deadline."
                return [pscustomobject] @{ ExitCode = 124; TimedOut = $true; Stdout = $stdout; Stderr = $stderr }
            }
            if ($memoryReserve -and $clock.ElapsedMilliseconds -ge $nextMemoryCheck) {
                $available = (Get-CimInstance Win32_OperatingSystem -ErrorAction Stop).FreePhysicalMemory / 1024
                $lowestAvailableMiB = [Math]::Min($lowestAvailableMiB, $available)
                if ($available -lt $memoryReserve) {
                    throw ("Stopping owned renderer PID {0} at {1:N0} MiB available physical memory" -f $process.Id, $available)
                }
                $process.Refresh()
                try {
                    $highestWorkingSetMiB = [Math]::Max($highestWorkingSetMiB, $process.WorkingSet64 / 1MB)
                } catch {
                    if (!$process.HasExited) { throw }
                }
                $nextMemoryCheck = $clock.ElapsedMilliseconds + 1000
            }
        }
    } finally {
        try {
            if (!$process.HasExited) {
                try {
                    if ($OwnsChildProcesses) { $process.Kill($true) } else { $process.Kill() }
                } catch { if (!$process.HasExited) { throw } }
                if (!$process.WaitForExit(10000)) {
                    throw "Could not confirm exit of owned renderer PID $($process.Id)."
                }
                Write-Host "Confirmed exit of owned renderer PID $($process.Id)."
            }
        } finally {
            if ($memoryReserve) {
                Write-Host ("Renderer PID {0} sampled memory: lowest available system RAM {1:N0} MiB, highest process working set {2:N0} MiB" -f $process.Id, $lowestAvailableMiB, $highestWorkingSetMiB)
            }
            $process.Dispose()
        }
    }
}

if ($LocalLightOcclusionBake -and !$AuthoredLocalLights) {
    throw '-LocalLightOcclusionBake requires -AuthoredLocalLights.'
}
if ($AuthoredLightObjectReceivers -and !$AuthoredLocalLights) {
    throw '-AuthoredLightObjectReceivers requires -AuthoredLocalLights.'
}
if ($CubeTerrainDiffuse -and $CubeTerrainAnalyzer) {
    throw 'Select a single cubemap terrain lighting experiment.'
}
if ($LocalLightOcclusionBake) {
    $LocalLightOcclusionBake = (Get-Item -LiteralPath $LocalLightOcclusionBake).FullName
}
if ($DistortedParticleAlpha -and !$TarreyEffectProbe) {
    throw '-DistortedParticleAlpha requires -TarreyEffectProbe.'
}
if ($TarreyEffectProbe) {
    if (4188 -notin $Frame -and 12902 -notin $Frame) {
        throw '-TarreyEffectProbe requires a Tarrey day or night frame.'
    }
    $TarreyEffectProbe = (Get-Item -LiteralPath $TarreyEffectProbe).FullName
}
$grassReachArg = $null
if ($PSBoundParameters.ContainsKey('GrassReach')) {
    if ([double]::IsNaN($GrassReach) -or [double]::IsInfinity($GrassReach) -or $GrassReach -le 0) {
        throw '-GrassReach requires a finite positive scale.'
    }
    $grassReachArg = $GrassReach.ToString('G', [Globalization.CultureInfo]::InvariantCulture)
}
if ($StoneFixture) {
    $StoneFixture = (Get-Item -LiteralPath $StoneFixture).FullName
}
if ($CloudCaptureState) {
    $CloudCaptureState = (Get-Item -LiteralPath $CloudCaptureState).FullName
}
$rendererPath = (Get-Item -LiteralPath $Renderer).FullName
$tarrey = (Get-Item -LiteralPath $TarreyAssets).FullName
$hillside = if ($HillsideAssets) { (Get-Item -LiteralPath $HillsideAssets).FullName } else { $tarrey }
$snow = (Get-Item -LiteralPath $SnowAssets).FullName
$out = (New-Item -Path $OutputDirectory -ItemType Directory -Force).FullName
$launcher = if ($RenderDocCmd) { (Get-Item -LiteralPath $RenderDocCmd).FullName }
$hillsidePose = '3190.150634765625,301.8456726074219,-1652.33349609375,104.791658772,13.219825439'
$snowPose = '-3672.244873047,253.989334106,-2806.903564453,122.885527918,-22.417156889'
$cases = @{
    4188 = @{ Assets = $tarrey; Place = 'umiivillage'; Time = '17:30'; Weather = 'bluesky'
              Pose = '3945.142578125,235.181243896484,-1615.53063964844,-146.162916495,1.044071619' }
    12902 = @{ Assets = $tarrey; Place = 'umiivillage'; Time = '22:20'; Weather = 'bluesky'
               Pose = '3945.14282226562,235.181228637695,-1615.53063964844,-146.162256208,1.044089445' }
    78333 = @{ Assets = $hillside; Place = 'umiivillage'; Time = '04:45'; Weather = 'bluesky'; Pose = $hillsidePose }
    85916 = @{ Assets = $hillside; Place = 'umiivillage'; Time = '09:00'; Weather = 'rain'; Pose = $hillsidePose }
    133790 = @{ Assets = $snow; Place = 'dungeon087'; Time = '04:00'; Weather = 'snow'; Pose = $snowPose }
    142924 = @{ Assets = $snow; Place = 'dungeon087'; Time = '09:05'; Weather = 'bluesky'; Pose = $snowPose }
}

$villageCell = Join-Path $tarrey 'objects/cells/I-3.ron'
if (($Frame -contains 4188 -or $Frame -contains 12902) -and
    (Test-Path -LiteralPath $villageCell) -and
    (Select-String -LiteralPath $villageCell -SimpleMatch 'TwnObj_Village_IchikaraHouse_DCRock_A_' -Quiet)) {
    Write-Warning 'Tarrey I-3 still has construction rock placements. Use the paired story-flag bake for visual acceptance.'
}

# Field-fog amplitude from the matching original capture, converted to percent.
$observedMoisturePercent = @{
    4188 = '16.20297'
    12902 = '28.15956'
    78333 = '8.682099'
    85916 = '50.63931'
    133790 = '80.0'
    142924 = '60.0'
}
if ($ObservedMoisture) {
    $missing = @($Frame | Where-Object { !$observedMoisturePercent.ContainsKey($_) })
    if ($missing.Count) {
        throw "Observed field moisture unavailable for frame(s): $($missing -join ', ')"
    }
}
$label = if ($ObservedMoisture) { "$Mode-moisture" } else { $Mode }
if ($CubeTerrainDiffuse) { $label += '-cube-diffuse' }
if ($CubeTerrainAnalyzer) { $label += '-cube-analyzer' }
if ($FieldGrassGbuffer) { $label += '-field-grass-gbuffer' }
if ($grassReachArg) { $label += "-grass-reach-$grassReachArg" }
if ($StoneFixture) { $label += '-stone-fixture' }
if ($LocalObjectLighting) { $label += '-local-object-lighting' }
if ($PSBoundParameters.ContainsKey('TerrainCenteredGrid')) {
    if ($TerrainCenteredGrid % 2 -ne 0) { throw '-TerrainCenteredGrid requires an even count.' }
    $label += "-centered-grid-$TerrainCenteredGrid"
}
if ($TerrainClipmapHeight) { $label += '-clipmap-height' }
if ($ShadowSplits) { $label += '-shadow-splits' }
if ($NativeShadowProjection) { $label += '-native-shadow' }
if ($RegisteredSnowWind) { $label += '-registered-snow-wind' }
if ($RegisteredHillsideWind) { $label += '-registered-hillside-wind' }
if ($CloudCaptureState) { $label += '-cloud-state' }
if ($PSBoundParameters.ContainsKey('CaptureCubeFace')) { $label += "-cube-face-$CaptureCubeFace" }
if ($AuthoredLocalLights) { $label += '-authored-local-lights' }
if ($LocalLightOcclusionBake) { $label += '-baked-occlusion' }
if ($TerrainObjectOverlap) { $label += '-terrain-overlap' }
if ($AuthoredLightObjectReceivers) { $label += '-object-receivers' }

$previousBackend = $env:WGPU_BACKEND
$previousCorner = $env:BOTW_RENDERER_AO_CORNER
$previousTemp = $env:TEMP
$previousTmp = $env:TMP
$previousObjectLighting = $env:BOTW_LOCAL_OBJECT_LIGHTING
$previousObjectWind = $env:BOTW_OBJECT_WIND
$previousObjectWindState = $env:BOTW_OBJECT_WIND_STATE
$previousEffectProbe = $env:BOTW_AUTHORED_EFFECT_PROBE
$previousDistortedAlpha = $env:BOTW_PARTICLE_DISTORTED_ALPHA
$previousTerrainOverlap = $env:BOTW_FIELD_TERRAIN_OVERLAP
$previousObjectReceivers = $env:BOTW_AUTHORED_LIGHT_OBJECT_RECEIVERS
$registeredWind = @{}
if ($RegisteredSnowWind) {
    $registeredWind[133790] = '1,-0.99999994,0,1.1519792,0,0.75404674,0.6568206,1'
    $registeredWind[142924] = '1,-0.99999994,0,1.0557292,0,0.75404674,0.6568206,1'
}
if ($RegisteredHillsideWind) {
    $registeredWind[78333] = '0.427971333,0.707106829,-0.707106709,0.024166666,0,0.708173931,-0.706037939,1'
    $registeredWind[85916] = '0.810464263,0.999987364,0.004999957,1.605937481,0.490000397,0.999999940,0,0.509999633'
}
try {
    $env:WGPU_BACKEND = 'vulkan'
    $env:BOTW_RENDERER_AO_CORNER = '0,0'
    $env:TEMP = $out
    $env:TMP = $out
    if ($TerrainObjectOverlap) { $env:BOTW_FIELD_TERRAIN_OVERLAP = '1' }
    if ($AuthoredLightObjectReceivers) { $env:BOTW_AUTHORED_LIGHT_OBJECT_RECEIVERS = '1' }
    if ($LocalObjectLighting) {
        $env:BOTW_LOCAL_OBJECT_LIGHTING = '1'
    } else {
        Remove-Item Env:BOTW_LOCAL_OBJECT_LIGHTING -ErrorAction SilentlyContinue
    }
    foreach ($id in $Frame) {
        if ($RegisteredSnowWind -or $RegisteredHillsideWind) {
            $env:BOTW_OBJECT_WIND_STATE = $registeredWind[$id]
            $env:BOTW_OBJECT_WIND = if ($env:BOTW_OBJECT_WIND_STATE) { '1' } else { $null }
        }
        $case = $cases[$id]
        $frameLabel = $label
        if ($TarreyEffectProbe) {
            $isTarrey = $id -in 4188, 12902
            $env:BOTW_AUTHORED_EFFECT_PROBE = if ($isTarrey) { $TarreyEffectProbe } else { $null }
            $env:BOTW_PARTICLE_DISTORTED_ALPHA = if ($isTarrey -and $DistortedParticleAlpha) { '1' } else { '0' }
            if ($isTarrey) {
                $frameLabel += if ($DistortedParticleAlpha) { '-effect-distorted' } else { '-effect-generic' }
            }
        }
        $stem = Join-Path $out "renderer-$frameLabel-$id"
        $shot = "$stem.png"
        $rdc = "${stem}_capture.rdc"
        if ((Test-Path -LiteralPath $shot) -or ($launcher -and (Test-Path -LiteralPath $rdc))) {
            throw "Output already exists for $frameLabel frame $id. Use a fresh output directory."
        }
        $renderArgs = @(
            '--assets', $case.Assets, '--place', $case.Place, '--camera', $case.Pose,
            '--projection', '50,1,25000', '--time', $case.Time, '--weather', $case.Weather,
            '--resolution', $Resolution, '--terrain-deferred', '--freeze-animation', '--screenshot', $shot
        )
        if ($Mode -eq 'registered' -and $id -eq 142924) {
            $renderArgs += @('--cloud-shadow-offset', '-0.717248672,-0.063380493')
        }
        if ($ObservedMoisture) {
            $renderArgs += @('--air-moisture', $observedMoisturePercent[$id])
        }
        if ($WarmPrecipitation -and ($case.Weather -in 'rain', 'snow' -or $env:BOTW_HAZE_LIVE)) {
            $renderArgs += '--warm-precipitation'
        }
        if ($CubeTerrainDiffuse) {
            $renderArgs += '--cube-terrain-diffuse'
        }
        if ($CubeTerrainAnalyzer) {
            $renderArgs += '--cube-terrain-analyzer'
        }
        if ($FieldGrassGbuffer) {
            $renderArgs += '--field-grass-gbuffer'
        }
        if ($grassReachArg) {
            $renderArgs += @('--grass-reach', $grassReachArg)
        }
        if ($StoneFixture) {
            $renderArgs += @('--stone-fixture', $StoneFixture)
        }
        if ($PSBoundParameters.ContainsKey('TerrainCenteredGrid')) {
            $renderArgs += @('--terrain-centered-grid', [string] $TerrainCenteredGrid)
        }
        if ($TerrainClipmapHeight) {
            $renderArgs += '--terrain-clipmap-height'
        }
        if ($ShadowSplits) {
            $renderArgs += @('--shadow-cascades', $ShadowSplits)
        }
        if ($NativeShadowProjection) {
            $renderArgs += '--native-shadow-projection'
        }
        if ($CloudCaptureState) {
            $renderArgs += @('--cloud-capture-state', $CloudCaptureState)
        }
        if ($PSBoundParameters.ContainsKey('CaptureCubeFace')) {
            $renderArgs += @('--capture-cube-face', [string] $CaptureCubeFace)
        }
        if ($AuthoredLocalLights) {
            $renderArgs += '--authored-local-lights'
        }
        if ($LocalLightOcclusionBake) {
            $renderArgs += @('--local-light-occlusion-bake', $LocalLightOcclusionBake)
        }
        Write-Host "Rendering $frameLabel frame $id ($($case.Time), $($case.Weather)) using $($case.Assets)"
        if ($launcher -and $env:BOTW_RENDERER_MEMORY_RESERVE_MIB) {
            $captureArguments = @('capture', '-w', '-c', $stem, '-d', (Split-Path -Parent $rendererPath), $rendererPath) + $renderArgs + '--renderdoc'
            $captureResult = Invoke-DirectBaselineRenderer -Executable $launcher -Arguments $captureArguments `
                -LogDirectory $out -FrameId $id -TimeoutSeconds $RendererTimeoutSeconds -OwnsChildProcesses
            if ($captureResult.TimedOut) {
                throw "Renderer capture deadline reached for frame $id. Logs: $($captureResult.Stdout) and $($captureResult.Stderr)."
            }
            $rendererExit = $captureResult.ExitCode
        } elseif ($launcher) {
            & $launcher capture -w -c $stem -d (Split-Path -Parent $rendererPath) $rendererPath @renderArgs --renderdoc
            $rendererExit = $LASTEXITCODE
        } else {
            $rendererResult = Invoke-DirectBaselineRenderer -Executable $rendererPath -Arguments $renderArgs `
                -LogDirectory $out -FrameId $id -TimeoutSeconds $RendererTimeoutSeconds
            if ($rendererResult.TimedOut) {
                # The helper reports status 124. The baseline runner propagates a terminating PowerShell error.
                throw "Renderer deadline reached for frame $id (status $($rendererResult.ExitCode)). Logs: $($rendererResult.Stdout) and $($rendererResult.Stderr)."
            }
            $rendererExit = $rendererResult.ExitCode
        }
        if ($rendererExit -ne 0 -or !(Test-Path -LiteralPath $shot) -or
            ($launcher -and !(Test-Path -LiteralPath $rdc))) {
            throw "Renderer exited with code $rendererExit or lacked a required artifact for frame $id."
        }
        Get-Item -LiteralPath $shot
        if ($launcher) { Get-Item -LiteralPath $rdc }
    }
} finally {
    $env:WGPU_BACKEND = $previousBackend
    $env:BOTW_RENDERER_AO_CORNER = $previousCorner
    $env:TEMP = $previousTemp
    $env:TMP = $previousTmp
    $env:BOTW_OBJECT_WIND = $previousObjectWind
    $env:BOTW_OBJECT_WIND_STATE = $previousObjectWindState
    $env:BOTW_AUTHORED_EFFECT_PROBE = $previousEffectProbe
    $env:BOTW_PARTICLE_DISTORTED_ALPHA = $previousDistortedAlpha
    $env:BOTW_FIELD_TERRAIN_OVERLAP = $previousTerrainOverlap
    $env:BOTW_AUTHORED_LIGHT_OBJECT_RECEIVERS = $previousObjectReceivers
    if ($null -eq $previousObjectLighting) {
        Remove-Item Env:BOTW_LOCAL_OBJECT_LIGHTING -ErrorAction SilentlyContinue
    } else {
        $env:BOTW_LOCAL_OBJECT_LIGHTING = $previousObjectLighting
    }
}
