param([string]$Target = 'x86_64-pc-windows-msvc', [string]$Artifact = 'diypets-x86_64-pc-windows-msvc')
$ErrorActionPreference = 'Stop'
$stage = "stage/$Artifact"
if (Test-Path -LiteralPath $stage) { throw "Packaging staging directory already exists: $stage" }
New-Item -ItemType Directory -Force -Path "$stage/assets" | Out-Null
Copy-Item "target/$Target/release/diypets.exe" "$stage/"
Copy-Item "target/$Target/release/diypets-settings.exe" "$stage/"
Copy-Item "target/$Target/release/diypets-creator.exe" "$stage/"
Copy-Item "README.md","CREDITS.md","LICENSE-MIT","LICENSE-APACHE","catalog.json" "$stage/"
Copy-Item -Recurse "catalog_icons" "$stage/catalog_icons"
foreach ($p in @("highland_cow","dog","polar_bear","goat","stegosaurus")) {
  Copy-Item -Recurse "assets/$p" "$stage/assets/$p"
}
$zip = "$Artifact.zip"
Compress-Archive -Path "$stage/*" -DestinationPath $zip -Force
$hash = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
"$hash  $zip" | Out-File -FilePath "$zip.sha256" -Encoding ascii
