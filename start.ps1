#Requires -Version 5.1
$ErrorActionPreference='Stop'
$module=Join-Path $PSScriptRoot 'cordis\she-love-me'
$config=Join-Path $module 'runtime.json'
if(!(Test-Path -LiteralPath $config)) {& (Join-Path $PSScriptRoot 'configure.ps1')}
$cfg=Get-Content -LiteralPath $config -Raw -Encoding UTF8 | ConvertFrom-Json
$env:TEMP=$cfg.work
$env:TMP=$cfg.work
$env:TMPDIR=$cfg.work
$env:XDG_CACHE_HOME=Join-Path $cfg.work 'cache'
& $cfg.python -I -B -X utf8 (Join-Path $module 'main.py') standalone
exit $LASTEXITCODE
