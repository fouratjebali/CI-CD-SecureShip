param([switch]$DockerKube)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$toolsPath = Join-Path $projectRoot '.tools'
$runnerPath = Join-Path $toolsPath 'actions-runner'
if (-not (Test-Path -LiteralPath (Join-Path $runnerPath '.runner'))) {
    throw 'Register the GitHub Actions runner in .tools/actions-runner first, with the secureship-local label.'
}
$env:SECURESHIP_LOCAL_TOOLS = $toolsPath
$env:PATH = "$toolsPath;$env:PATH"
if ($DockerKube) { $env:SECURESHIP_DOCKER_KUBE = '1' }
$caFile = Join-Path $toolsPath 'ca-bundle.pem'
if (Test-Path -LiteralPath $caFile) {
    $env:PIP_CERT = $caFile
    $env:REQUESTS_CA_BUNDLE = $caFile
    $env:NODE_EXTRA_CA_CERTS = $caFile
}
$process = Start-Process -FilePath (Join-Path $runnerPath 'run.cmd') `
    -WorkingDirectory $runnerPath -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $toolsPath 'runner.log') `
    -RedirectStandardError (Join-Path $toolsPath 'runner-error.log')
Write-Output "Local deployment runner started (process $($process.Id))."
