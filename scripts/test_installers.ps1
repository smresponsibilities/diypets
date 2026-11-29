#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$temp = Join-Path ([System.IO.Path]::GetTempPath()) ("diypets-installer-test-" + [guid]::NewGuid().ToString("N"))
$fixtures = Join-Path $temp "fixtures"
$stage = Join-Path $temp "stage"
$beforeUserPath = [Environment]::GetEnvironmentVariable("Path","User")
$beforeSessionPath = $env:Path
$oldArch = $env:PROCESSOR_ARCHITECTURE
$oldWow = $env:PROCESSOR_ARCHITEW6432
function Invoke-WebRequest {
    param([switch]$UseBasicParsing, [string]$Uri, [string]$OutFile)
    if (-not $Uri.StartsWith("https://github.com/smresponsibilities/diypets/releases/download/v0.4.1/")) { throw "Unexpected URL: $Uri" }
    Copy-Item -LiteralPath (Join-Path $fixtures ([System.IO.Path]::GetFileName($Uri))) -Destination $OutFile
}
try {
    $env:PROCESSOR_ARCHITECTURE = "AMD64"
    Remove-Item Env:PROCESSOR_ARCHITEW6432 -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force -Path $fixtures,(Join-Path $stage "assets\dog"),(Join-Path $stage "catalog_icons") | Out-Null
    foreach ($bin in @("diypets.exe","diypets-settings.exe","diypets-creator.exe")) {
        Set-Content -LiteralPath (Join-Path $stage $bin) -Value "fixture"
    }
    Set-Content -LiteralPath (Join-Path $stage "assets\dog\deskpet.xml") -Value "fixture"
    Set-Content -LiteralPath (Join-Path $stage "catalog_icons\dog.png") -Value "fixture"
    Set-Content -LiteralPath (Join-Path $stage "catalog.json") -Value "{}"
    $zip = Join-Path $fixtures "diypets-x86_64-pc-windows-msvc.zip"
    Compress-Archive -Path "$stage\*" -DestinationPath $zip
    $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
    Set-Content -LiteralPath "$zip.sha256" -Value "$hash  diypets-x86_64-pc-windows-msvc.zip" -Encoding ascii
    $destination = Join-Path $temp "install with spaces"
    & (Join-Path $root "install.ps1") -Version v0.4.1 -InstallDir $destination -NoModifyPath
    foreach ($file in @("diypets.exe","diypets-settings.exe","diypets-creator.exe","assets\dog\deskpet.xml","catalog_icons\dog.png","catalog.json")) {
        if (-not (Test-Path -LiteralPath (Join-Path $destination $file) -PathType Leaf)) { throw "Missing installed file: $file" }
    }
    if ([Environment]::GetEnvironmentVariable("Path","User") -ne $beforeUserPath -or $env:Path -ne $beforeSessionPath) { throw "NoModifyPath did not preserve PATH" }
    Set-Content -LiteralPath "$zip.sha256" -Value ("0" * 64) -Encoding ascii
    $rejected = Join-Path $temp "rejected"
    $failed = $false
    try { & (Join-Path $root "install.ps1") -Version v0.4.1 -InstallDir $rejected -NoModifyPath }
    catch { if ($_.Exception.Message -notmatch "SHA-256 verification failed") { throw }; $failed = $true }
    if (-not $failed -or (Test-Path -LiteralPath $rejected)) { throw "Invalid checksum was accepted" }
    $env:PROCESSOR_ARCHITECTURE = "ARM64"
    $failed = $false
    try { & (Join-Path $root "install.ps1") -Version v0.4.1 -InstallDir $rejected -NoModifyPath }
    catch { if ($_.Exception.Message -notmatch "x64 only") { throw }; $failed = $true }
    if (-not $failed -or (Test-Path -LiteralPath $rejected)) { throw "Unsupported architecture was accepted" }
    Write-Host "Windows installer fixture checks passed"
} finally {
    $env:PROCESSOR_ARCHITECTURE = $oldArch
    $env:PROCESSOR_ARCHITEW6432 = $oldWow
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}
