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
$oldTls = [Net.ServicePointManager]::SecurityProtocol
Write-Host "Testing PowerShell $($PSVersionTable.PSVersion)"
function Invoke-WebRequest {
    param([switch]$UseBasicParsing, [string]$Uri, [string]$OutFile)
    if (-not $Uri.StartsWith("https://github.com/smresponsibilities/diypets/releases/download/v0.4.1/")) { throw "Unexpected URL: $Uri" }
    if ($PSVersionTable.PSEdition -eq "Desktop" -and [Net.ServicePointManager]::SecurityProtocol -ne [Net.SecurityProtocolType]::Tls12) { throw "TLS 1.2 was not selected" }
    if (-not $UseBasicParsing) { throw "UseBasicParsing was not specified" }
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
    $output = & (Join-Path $root "install.ps1") -Version v0.4.1 -InstallDir $destination -NoModifyPath 6>&1 | Out-String
    Write-Host $output
    if ($output -notmatch "SHA-256 verification passed") { throw "Missing checksum verification success message" }
    foreach ($file in @("diypets.exe","diypets-settings.exe","diypets-creator.exe","assets\dog\deskpet.xml","catalog_icons\dog.png","catalog.json")) {
        if (-not (Test-Path -LiteralPath (Join-Path $destination $file) -PathType Leaf)) { throw "Missing installed file: $file" }
    }
    if ([Environment]::GetEnvironmentVariable("Path","User") -ne $beforeUserPath -or $env:Path -ne $beforeSessionPath) { throw "NoModifyPath did not preserve PATH" }
    if ([Net.ServicePointManager]::SecurityProtocol -ne $oldTls) { throw "TLS settings were not restored" }
    # Keep an executable exclusively locked while upgrading. Assets must remain untouched.
    $marker = Join-Path $destination "assets\dog\deskpet.xml"
    Set-Content -LiteralPath $marker -Value "original-install"
    $lock = [System.IO.File]::Open((Join-Path $destination "diypets-settings.exe"), [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    try {
        $failed = $false
        try { & (Join-Path $root "install.ps1") -Version v0.4.1 -InstallDir $destination -NoModifyPath }
        catch { if ($_.Exception.Message -notmatch "Close running DIYPets before upgrading") { throw }; $failed = $true }
        if (-not $failed -or (Get-Content -LiteralPath $marker -Raw).Trim() -ne "original-install") { throw "Locked-file upgrade was not rejected before asset changes" }
    } finally { $lock.Dispose() }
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
