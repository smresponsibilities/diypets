#Requires -Version 5.1
param(
    [string]$Version = "latest",
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "diypets\app"),
    [switch]$NoModifyPath
)
$ErrorActionPreference = "Stop"
$repo = "smresponsibilities/diypets"
$architecture = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
if ($architecture -ne "AMD64") { throw "Prebuilt Windows binaries are x64 only; build from source with cargo install diypets." }
if ($Version -eq "latest") {
    $base = "https://github.com/$repo/releases/latest/download"
} elseif ($Version -match '^v?\d+\.\d+\.\d+$') {
    $base = "https://github.com/$repo/releases/download/v$($Version.TrimStart('v'))"
} else { throw "Use latest or a stable version such as v0.4.1." }
$archive = "diypets-x86_64-pc-windows-msvc.zip"
$temp = Join-Path ([System.IO.Path]::GetTempPath()) ("diypets-install-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $temp | Out-Null
try {
    $zip = Join-Path $temp $archive
    $checksum = "$zip.sha256"
    Invoke-WebRequest -UseBasicParsing -Uri "$base/$archive" -OutFile $zip
    Invoke-WebRequest -UseBasicParsing -Uri "$base/$archive.sha256" -OutFile $checksum
    $line = Get-Content -LiteralPath $checksum -TotalCount 1
    $expected = ($line.Trim() -split '\s+')[0]
    if ($expected -notmatch '^[a-fA-F0-9]{64}$' -or (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) {
        throw "SHA-256 verification failed; no files installed."
    }
    $stage = Join-Path $temp "extract"
    Expand-Archive -LiteralPath $zip -DestinationPath $stage
    foreach ($bin in @("diypets.exe","diypets-settings.exe","diypets-creator.exe")) {
        if (-not (Test-Path -LiteralPath (Join-Path $stage $bin) -PathType Leaf)) { throw "Missing executable: $bin" }
    }
    foreach ($asset in @("assets","catalog_icons","catalog.json")) {
        if (-not (Test-Path -LiteralPath (Join-Path $stage $asset))) { throw "Missing bundled asset: $asset" }
    }
    $InstallDir = [System.IO.Path]::GetFullPath($InstallDir)
    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    Get-ChildItem -LiteralPath $stage -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $InstallDir -Recurse -Force
    }
    if (-not $NoModifyPath) {
        $userPath = [Environment]::GetEnvironmentVariable("Path","User")
        $entries = @($userPath -split ';' | Where-Object { $_ })
        if ($entries -notcontains $InstallDir) {
            [Environment]::SetEnvironmentVariable("Path", (($entries + $InstallDir) -join ';'), "User")
        }
        if (($env:Path -split ';') -notcontains $InstallDir) { $env:Path = "$InstallDir;$env:Path" }
    }
    Write-Host "Installed DIYPets to $InstallDir"
    Write-Host "Verify: & '$(Join-Path $InstallDir 'diypets.exe')' --version"
} finally {
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}
