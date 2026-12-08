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
$restart = $false

foreach ($a in (Invoke-RestMethod "$base/addons/index.json")) {
    $zip = Join-Path $tmp "$($a.name).zip"
    Invoke-WebRequest "$base$($a.zip)" -OutFile $zip -UseBasicParsing
    $dest = Join-Path $addons $a.name
    $toc = Join-Path $dest "$($a.name).toc"
    $was = $null
    if (Test-Path $toc) {
        $m = Select-String -Path $toc -Pattern '^## Version:\s*(\S+)' | Select-Object -First 1
        if ($m) { $was = $m.Matches[0].Groups[1].Value }
    }
    $hadBindings = Test-Path (Join-Path $dest 'Bindings.xml')
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    Expand-Archive -Path $zip -DestinationPath $addons -Force
    if (-not $was) {
        Write-Host ("  {0} {1}  NEW: restart WoW to load it" -f $a.name, $a.version) -ForegroundColor Green
        $restart = $true
    } elseif ((Test-Path (Join-Path $dest 'Bindings.xml')) -and -not $hadBindings) {
        Write-Host ("  {0} {1} -> {2}  new keybinds: restart WoW" -f $a.name, $was, $a.version) -ForegroundColor Green
        $restart = $true
    } elseif ($was -eq $a.version) {
        Write-Host ("  {0} {1}  unchanged" -f $a.name, $a.version) -ForegroundColor DarkGray
    } else {
        Write-Host ("  {0} {1} -> {2}" -f $a.name, $was, $a.version) -ForegroundColor Cyan
    }
}
Write-Host ''
Write-Host "Server: $base  (versions above are what it serves right now; a just-merged change"
Write-Host 'shows "unchanged" until its deploy finishes: check the /addons page, then run this again)'
if ($restart) { Write-Host 'Done. Restart WoW: there is a new addon or new keybinds.' -ForegroundColor Yellow }
else { Write-Host 'Done. In game: /reload' }
