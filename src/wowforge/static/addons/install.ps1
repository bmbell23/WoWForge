# WoWForge addon installer for WoW Forever on Windows.
# Run in PowerShell:  irm __WOWFORGE__/addons/install.ps1 | iex
# Replaces only the WoWForge addon folders it downloads; nothing else in AddOns is touched.
$ErrorActionPreference = 'Stop'
$base = '__WOWFORGE__'
$addons = if ($env:WOWFORGE_ADDONS) { $env:WOWFORGE_ADDONS } else {
    'C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns' }
New-Item -ItemType Directory -Force -Path $addons | Out-Null
$tmp = Join-Path $env:TEMP 'wowforge-addons'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

foreach ($a in (Invoke-RestMethod "$base/addons/index.json")) {
    $zip = Join-Path $tmp "$($a.name).zip"
    Invoke-WebRequest "$base$($a.zip)" -OutFile $zip -UseBasicParsing
    $dest = Join-Path $addons $a.name
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    Expand-Archive -Path $zip -DestinationPath $addons -Force
    Write-Host ("  {0} {1} -> {2}" -f $a.name, $a.version, $dest)
}
Write-Host 'Done. In game: /reload (or restart WoW if this is a brand-new addon).'
