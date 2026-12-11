param([string]$Version = "", [string]$OutputDir = "winget-out", [switch]$CiFixture)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if ($CiFixture) {
    if ($env:GITHUB_EVENT_NAME -ne "pull_request") { throw "Historical fixture allowed only in PR CI" }
    python scripts/prepare_winget.py --version $Version --out $OutputDir --ci-fixture
} elseif ($Version) {
    python scripts/prepare_winget.py --version $Version --out $OutputDir
} else {
    python scripts/prepare_winget.py --out $OutputDir
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if (!(Test-Path "$OutputDir/version.txt")) { exit 0 }
$resolved = (Get-Content "$OutputDir/version.txt" -Raw).Trim()
$directory = "$OutputDir/manifests/s/smresponsibilities/diypets/$resolved"
# Do not pass even the read-only GitHub token to downloaded executables.
$oldToken = $env:GH_TOKEN
Remove-Item Env:GH_TOKEN -ErrorAction SilentlyContinue
try {
    python scripts/smoke_windows_package.py "$OutputDir/diypets-x86_64-pc-windows-msvc.zip"
    if ($LASTEXITCODE -ne 0) { throw "Packaged smoke failed: $LASTEXITCODE" }
} finally {
    $env:GH_TOKEN = $oldToken
}
$client = (winget --version | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host $client
$output = winget validate --manifest $directory 2>&1
$code = $LASTEXITCODE
$output | Write-Host
$output | Out-File "$OutputDir/native-validation.txt" -Encoding utf8
python scripts/validate_winget_output.py $code "$OutputDir/native-validation.txt" $client
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$digest = (Get-Content "$OutputDir/manifest-digest.txt" -Raw).Trim()
python scripts/prepare_winget.py --validate-dir $directory --expected-digest $digest
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "DRY RUN VERIFIED: $resolved bundle=$digest"
if ($env:GITHUB_OUTPUT) {
    "manifest_digest=$digest" >> $env:GITHUB_OUTPUT
    "version=$resolved" >> $env:GITHUB_OUTPUT
}
exit 0
