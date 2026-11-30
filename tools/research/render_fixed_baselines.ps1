[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Renderer,
    [Parameter(Mandatory)] [string] $TarreyAssets,
    [Parameter(Mandatory)] [string] $SnowAssets,
    [Parameter(Mandatory)] [string] $OutputDirectory,
    [ValidateSet(4188, 12902, 78333, 85916, 133790, 142924)] [int[]] $Frame = @(4188, 12902, 78333, 85916, 133790, 142924),
    [ValidateSet('registered', 'stock')] [string] $Mode = 'registered',
    [string] $RenderDocCmd,
    [switch] $WarmPrecipitation,
    [switch] $ObservedMoisture
)

$ErrorActionPreference = 'Stop'
$rendererPath = (Get-Item -LiteralPath $Renderer).FullName
$tarrey = (Get-Item -LiteralPath $TarreyAssets).FullName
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
    78333 = @{ Assets = $tarrey; Place = 'umiivillage'; Time = '04:45'; Weather = 'bluesky'; Pose = $hillsidePose }
    85916 = @{ Assets = $tarrey; Place = 'umiivillage'; Time = '09:00'; Weather = 'rain'; Pose = $hillsidePose }
    133790 = @{ Assets = $snow; Place = 'dungeon087'; Time = '04:00'; Weather = 'snow'; Pose = $snowPose }
    142924 = @{ Assets = $snow; Place = 'dungeon087'; Time = '09:05'; Weather = 'bluesky'; Pose = $snowPose }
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

$previousBackend = $env:WGPU_BACKEND
$previousCorner = $env:BOTW_RENDERER_AO_CORNER
$previousTemp = $env:TEMP
$previousTmp = $env:TMP
try {
    $env:WGPU_BACKEND = 'vulkan'
    $env:BOTW_RENDERER_AO_CORNER = '0,0'
    $env:TEMP = $out
    $env:TMP = $out
    foreach ($id in $Frame) {
        $case = $cases[$id]
        $stem = Join-Path $out "renderer-$label-$id"
        $shot = "$stem.png"
        $rdc = "${stem}_capture.rdc"
        if ((Test-Path -LiteralPath $shot) -or ($launcher -and (Test-Path -LiteralPath $rdc))) {
            throw "Output already exists for $label frame $id. Use a fresh output directory."
        }
        $renderArgs = @(
            '--assets', $case.Assets, '--place', $case.Place, '--camera', $case.Pose,
            '--projection', '50,1,25000', '--time', $case.Time, '--weather', $case.Weather,
            '--resolution', '1280x720', '--terrain-deferred', '--freeze-animation', '--screenshot', $shot
        )
        if ($Mode -eq 'registered' -and $id -eq 142924) {
            $renderArgs += @('--cloud-shadow-offset', '-0.717248672,-0.063380493')
        }
        if ($ObservedMoisture) {
            $renderArgs += @('--air-moisture', $observedMoisturePercent[$id])
        }
        if ($WarmPrecipitation -and $case.Weather -in 'rain', 'snow') {
            $renderArgs += '--warm-precipitation'
        }
        Write-Host "Rendering $label frame $id ($($case.Time), $($case.Weather))"
        if ($launcher) {
            & $launcher capture -w -c $stem -d (Split-Path -Parent $rendererPath) $rendererPath @renderArgs --renderdoc
        } else {
            & $rendererPath @renderArgs
        }
        if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $shot) -or
            ($launcher -and !(Test-Path -LiteralPath $rdc))) {
            throw "Renderer exited with code $LASTEXITCODE or lacked a required artifact for frame $id."
        }
        Get-Item -LiteralPath $shot
        if ($launcher) { Get-Item -LiteralPath $rdc }
    }
} finally {
    $env:WGPU_BACKEND = $previousBackend
    $env:BOTW_RENDERER_AO_CORNER = $previousCorner
    $env:TEMP = $previousTemp
    $env:TMP = $previousTmp
}
