#Requires -Version 5.1
param(
    [string]$Version = "latest",
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "diypets\app"),
    [switch]$NoModifyPath,
    [string]$LocalArchive,
    [string]$LocalChecksum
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
$previousProtocol = [Net.ServicePointManager]::SecurityProtocol
try {
    if ($PSVersionTable.PSEdition -eq "Desktop") {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    }
    $zip = Join-Path $temp $archive
    $checksum = "$zip.sha256"
    if ($LocalArchive -or $LocalChecksum) {
        if (-not $LocalArchive -or -not $LocalChecksum) { throw "LocalArchive and LocalChecksum must be provided together." }
        Copy-Item -LiteralPath $LocalArchive -Destination $zip
        Copy-Item -LiteralPath $LocalChecksum -Destination $checksum
    } else {
        Invoke-WebRequest -UseBasicParsing -Uri "$base/$archive" -OutFile $zip
        Invoke-WebRequest -UseBasicParsing -Uri "$base/$archive.sha256" -OutFile $checksum
    }
    $line = Get-Content -LiteralPath $checksum -TotalCount 1
    $expected = ($line.Trim() -split '\s+')[0]
    if ($expected -notmatch '^[a-fA-F0-9]{64}$' -or (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) {
        throw "SHA-256 verification failed; no files installed."
    }
    Write-Host "SHA-256 verification passed"
    $stage = Join-Path $temp "extract"
    Expand-Archive -LiteralPath $zip -DestinationPath $stage
    foreach ($bin in @("diypets.exe","diypets-settings.exe","diypets-creator.exe")) {
        if (-not (Test-Path -LiteralPath (Join-Path $stage $bin) -PathType Leaf)) { throw "Missing executable: $bin" }
    }
    foreach ($asset in @("assets","catalog_icons","catalog.json")) {
        if (-not (Test-Path -LiteralPath (Join-Path $stage $asset))) { throw "Missing bundled asset: $asset" }
    }
    $InstallDir = [System.IO.Path]::GetFullPath($InstallDir)
    # Preflight all existing executables before touching any installed assets.
    foreach ($bin in @("diypets.exe","diypets-settings.exe","diypets-creator.exe")) {
        $existing = Join-Path $InstallDir $bin
        if (Test-Path -LiteralPath $existing -PathType Leaf) {
            try {
                $handle = [System.IO.File]::Open($existing, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
                $handle.Dispose()
            } catch {
                throw "Cannot upgrade '$existing'. Close running DIYPets before upgrading and ensure the install directory is writable. $($_.Exception.Message)"
            }
        }
    }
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
    if ($PSVersionTable.PSEdition -eq "Desktop") { [Net.ServicePointManager]::SecurityProtocol = $previousProtocol }
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}
