#Requires -Version 5.1
[CmdletBinding()]
param([string]$AliceRoot = (Join-Path $env:LOCALAPPDATA 'THZH Alice'),
      [string]$DiscoveryRoot = (Join-Path $env:USERPROFILE '.thzh-alice\plugins'),
      [string]$UpgradeFrom = '')
$ErrorActionPreference='Stop'
$src=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'she-love-me')).Path
$alice=(Resolve-Path -LiteralPath $AliceRoot).Path
if (-not (Test-Path -LiteralPath (Join-Path $alice 'alice-core.exe') -PathType Leaf)) { throw 'THZH Alice core is missing.' }
$target=Join-Path $alice 'plugins\she-love-me'
$entry=Join-Path $DiscoveryRoot 'she-love-me.mjs'
if (-not (Test-Path -LiteralPath (Join-Path $src 'runtime.json') -PathType Leaf)) { & (Join-Path $PSScriptRoot '..\configure.ps1') }
$cfg=Get-Content -LiteralPath (Join-Path $src 'runtime.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not (Test-Path -LiteralPath $cfg.python -PathType Leaf)) { throw 'Configure runtime.json before installing.' }
foreach ($path in @($cfg.data,$cfg.work)) {
    if ($path -notmatch '^[A-Za-z]:[\\/]') {throw 'Set absolute local data and work directories.'}
    [void][IO.Directory]::CreateDirectory($path)
}
$env:TEMP=$cfg.work
$env:TMP=$cfg.work
$env:TMPDIR=$cfg.work
$env:XDG_CACHE_HOME=Join-Path $cfg.work 'cache'
$files=@('index.mjs','runtime.json','main.py','analysis.py','progress.py','offline.py','snapshot.py','panel.html','panel.js','panel.css','report.css','aris-hero.png','aris-moods.png','aris-sunset.png','aris-pet.png','aris-pixel.png','wechat_local.py','rating_contract.py','agent_bridge.py','LICENSE','README.md')
foreach($sub in @('engine','references')){
  $files+=@(Get-ChildItem -LiteralPath (Join-Path $src $sub) -File | Where-Object { $_.Extension -in @('.py','.md') } | ForEach-Object { Join-Path $sub $_.Name })
}
if (Test-Path -LiteralPath (Join-Path $DiscoveryRoot 'she-love-me\index.mjs')) {throw 'Another she-love-me plugin already exists. Kept existing files.'}
foreach ($dir in @($alice,(Join-Path $alice 'plugins'),$target,(Split-Path $DiscoveryRoot -Parent),$DiscoveryRoot,(Join-Path $target 'engine'),(Join-Path $target 'references'))) {
  if ((Test-Path -LiteralPath $dir) -and ((Get-Item -LiteralPath $dir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw "Unexpected redirected directory: $dir"}
}
$hashes=@{}
$changed=@{}
if ($UpgradeFrom){
  $backup=(Resolve-Path -LiteralPath $UpgradeFrom).Path
  if(-not (Test-Path -LiteralPath (Join-Path $backup 'she-love-me\index.mjs') -PathType Leaf)){throw 'Missing previous version.'}
}
foreach($rel in $files) {
  $from=Join-Path $src $rel
  $to=Join-Path $target $rel
  $hashes[$rel]=(Get-FileHash -LiteralPath $from -Algorithm SHA256).Hash
  if (Test-Path -LiteralPath $to) {
    if((Get-Item -LiteralPath $to -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Redirected file: $to"}
    $existing=(Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash
    if ($existing -ne $hashes[$rel]) {
      if(-not $UpgradeFrom -or (Get-FileHash -LiteralPath (Join-Path $backup ('she-love-me\'+$rel))).Hash -ne $existing){throw "Different existing file, untouched: $to"}
      $changed[$rel]=$existing
    }
  }
}
$hashCode=[System.Security.Cryptography.SHA256]::Create()
$rev=([BitConverter]::ToString($hashCode.ComputeHash([Text.Encoding]::UTF8.GetBytes((($files | ForEach-Object {$hashes[$_]}) -join '|'))))).Replace('-','').Substring(0,16)
$hashCode.Dispose()
$url=([Uri](Join-Path $target 'index.mjs')).AbsoluteUri
$code="// THZH Alice | she-love-me | discovery entry $rev" + [Environment]::NewLine + 'export { default } from "' + $url + '?build=' + $rev + '";' + [Environment]::NewLine
if (Test-Path -LiteralPath $entry) {
  if((Get-Item -LiteralPath $entry -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Redirected entry'}
  $previous=[IO.File]::ReadAllText($entry)
  if ($previous -ne $code -and (-not $UpgradeFrom -or [IO.File]::ReadAllText((Join-Path $backup 'she-love-me.mjs')) -ne $previous)) {throw 'Existing loader differs. Kept existing files.'}
}
foreach($rel in $files){
  $to=Join-Path $target $rel
  [void][IO.Directory]::CreateDirectory((Split-Path -Parent $to))
  if (-not (Test-Path -LiteralPath $to)) {[IO.File]::Copy((Join-Path $src $rel),$to,$false)}
  elseif($changed.ContainsKey($rel)){
    if((Get-FileHash -LiteralPath $to).Hash -ne $changed[$rel]){throw 'Plugin changed during install.'}
    [IO.File]::Copy((Join-Path $src $rel),$to,$true)
  }
  if ((Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash -ne $hashes[$rel]) {throw "Invalid copy: $rel"}
}
[void][IO.Directory]::CreateDirectory($DiscoveryRoot)
if (-not (Test-Path -LiteralPath $entry)){
  $bytes=[Text.UTF8Encoding]::new($false).GetBytes($code)
  $stream=[IO.File]::Open($entry,'CreateNew','Write','None')
  try {$stream.Write($bytes,0,$bytes.Length)} finally {$stream.Dispose()}
}elseif($UpgradeFrom -and $previous -ne $code){
  if([IO.File]::ReadAllText($entry) -ne $previous){throw 'Loader changed during install.'}
  [IO.File]::WriteAllText($entry,$code,[Text.UTF8Encoding]::new($false))
}
if ([IO.File]::ReadAllText($entry) -ne $code) {throw 'Loader validation failed.'}
[pscustomobject]@{Plugin=$target;Discovery=$entry;Verified=$files.Count;Revision=$rev} | Format-List
