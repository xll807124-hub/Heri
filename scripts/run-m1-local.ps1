param([string]$OutputDir = '')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $OutputDir) { $OutputDir = Join-Path $root 'docs/测试资产/运行记录/T061' }
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$required = @(
  @{ Path = 'backend/.local/a-test-accounts.json'; Keys = @('staff') },
  @{ Path = 'backend/.local/b-test-account.json'; Keys = @('account','password','base_url','product_id','sku_id','category_id') },
  @{ Path = 'backend/.local/c-test-fixture.json'; Keys = @() }
)
foreach ($item in $required) {
  $path = Join-Path $root $item.Path
  if (-not (Test-Path -LiteralPath $path)) { throw "Missing local fixture: $($item.Path)" }
  $fixture = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
  foreach ($key in $item.Keys) { if (-not $fixture.PSObject.Properties[$key]) { throw "Missing fixture key: $($item.Path):$key" } }
}
$runId = Get-Date -Format 'yyyyMMdd-HHmmss'
$results = [System.Collections.Generic.List[object]]::new()
function Invoke-Case([string]$id, [string]$directory, [string]$command, [string[]]$arguments) {
  $log = Join-Path $OutputDir "$runId-$id.log"
  Push-Location (Join-Path $root $directory)
  try {
    & $command @arguments *>&1 | Out-File -LiteralPath $log -Encoding utf8
    $code = $LASTEXITCODE
  } finally { Pop-Location }
  $results.Add([pscustomobject]@{ id=$id; exit_code=$code; result=$(if ($code -eq 0) { 'PASS' } else { 'FAIL' }); log=$log })
  Write-Output "$id $($(if ($code -eq 0) { 'PASS' } else { 'FAIL' }))"
}
Invoke-Case 'A-phone-edges' 'backend' 'docker' @('compose','run','--rm','-v',"${root}/backend:/app",'app','python','manage.py','test','identity.test_t031_edges','--verbosity','1','--noinput')
Invoke-Case 'ABC-backend' 'backend' 'docker' @('compose','run','--rm','-v',"${root}/backend:/app",'app','python','manage.py','test','catalog','shipping','inventory','staff','foundation','config','--verbosity','1','--noinput')
Invoke-Case 'B-http' 'backend' 'python' @('deploy/t047_probe.py')
Invoke-Case 'C-http' 'backend' 'python' @('deploy/t059_probe.py')
Invoke-Case 'C-points' 'backend' 'python' @('deploy/t053_points_probe.py')
Invoke-Case 'ABC-vue-unit' 'frontend/vue' 'npm' @('run','test')
Invoke-Case 'A-consumer-edge' 'frontend/vue' 'node' @('scripts/e2e-real-a-consumer.mjs')
Invoke-Case 'A-staff-edge' 'frontend/vue' 'node' @('scripts/e2e-real-a.mjs')
Invoke-Case 'B-edge' 'frontend/vue' 'node' @('scripts/e2e-real-b.mjs')
Invoke-Case 'C-edge' 'frontend/vue' 'node' @('scripts/e2e-real-c.mjs')
$summary = Join-Path $OutputDir "$runId-summary.json"
[pscustomobject]@{ run_id=$runId; environment='local Compose + Windows Vue/Edge'; results=$results } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $summary -Encoding utf8
Write-Output "Summary: $summary"
if ($results.Where({$_.exit_code -ne 0}).Count -gt 0) { exit 1 }
