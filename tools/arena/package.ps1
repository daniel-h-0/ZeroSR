# Build a private, portable Windows tools bundle. Only the allowlist enters the ZIP.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Destination)

$ErrorActionPreference = 'Stop'
$target = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Destination)
if ([IO.Path]::GetExtension($target) -ne '.zip' -or (Test-Path -LiteralPath $target)) {
    throw 'Choose a new .zip path.'
}
$build = Join-Path $PSScriptRoot '..\..\build\arena'
& (Join-Path $PSScriptRoot 'build.cmd')
if ($LASTEXITCODE -ne 0) { throw 'Arena build failed.' }

# Never recursively zip a run directory. It can contain personal video paths,
# screenshots, dumps, optional shader sources and third-party models.
$files = @(
    'live.exe', 'Benchmark.cmd', 'Capture.cmd', 'README.md',
    'ZeroSR15.z15', 'ZeroSR20.z20', 'Sintel15.z15', 'Sintel20.z20', 'NOTICE.txt', 'SINTEL.md',
    'Grid15.g15', 'Grid20.g20', 'Grid15Lite.g15', 'Grid20Lite.g20', 'GRID.md', 'grid.hlsl',
    'live.hlsl', 'lab.hlsl', 'crossing.hlsl', 'sweep.hlsl', 'history.hlsl', 'lines.hlsl',
    'turn.hlsl', 'recurrent_camera.hlsl', 'recurrent.hlsl', 'recurrent_weights.hlsl', 'stroke_weights.hlsl',
    'area_weights.hlsl', 'art_area_weights.hlsl', 'line_weights.hlsl',
    'matched_weights.hlsl', 'history_weights.hlsl', 'phase_weights.hlsl', 'resolve_weights.hlsl'
)
$paths = foreach ($file in $files) { (Get-Item -LiteralPath (Join-Path $build $file)).FullName }
Compress-Archive -LiteralPath $paths -DestinationPath $target
Get-FileHash -Algorithm SHA256 -LiteralPath $target
