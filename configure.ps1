#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Python = '',
    [string]$Storage = '',
    [string]$WeFlow = '',
    [string]$Node = '',
    [string]$Codex = '',
    [string]$Agy = '',
    [string]$Model = '',
    [ValidateRange(1,65535)][int]$AlicePort = 50100
)
$ErrorActionPreference='Stop'
$module=Join-Path $PSScriptRoot 'cordis\she-love-me'
$file=Join-Path $module 'runtime.json'
if (Test-Path -LiteralPath $file) {throw 'runtime.json already exists. Edit the local file or move it aside before reconfiguring.'}
if ($Codex -and (-not $Model.Trim())) {throw 'Set -Model to a Codex model name configured in THZH Alice.'}
if (-not $Storage) {
    if (Test-Path -LiteralPath 'D:\') {$Storage='D:\JunshiAlice'}
    else {$Storage=Join-Path $env:LOCALAPPDATA 'JunshiAlice'}
}
$Storage=[IO.Path]::GetFullPath($Storage)
if ($Storage -notmatch '^[a-zA-Z]:[\\/]') {throw 'Choose a local folder for Storage.'}
$data=Join-Path $Storage 'data'
$work=Join-Path $Storage 'work'
foreach ($d in @($data,$work)) {[void][IO.Directory]::CreateDirectory($d)}
$env:TEMP=$work
$env:TMP=$work
$env:TMPDIR=$work
$env:XDG_CACHE_HOME=Join-Path $work 'cache'
if (-not $Python) {
    $candidate=Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($candidate) {$Python=$candidate.Source}
}
if (-not $Python) {throw 'Install Python 3.11+ and set -Python to python.exe.'}
$Python=(Resolve-Path -LiteralPath $Python).Path
$path=& $Python -I -B -X utf8 -c 'import sys;sys.exit(1) if sys.version_info < (3,11) else print(sys.executable)'
if ($LASTEXITCODE -ne 0 -or -not $path) {throw 'Python 3.11 or newer is required.'}
function Resolve-AliceFile([string]$File) {
    if (!$File) {return ''}
    if (!(Test-Path -LiteralPath $File -PathType Leaf)) {throw "Not a file: $File"}
    return (Resolve-Path -LiteralPath $File).Path
}
if (!$Node) {
    $nodeCmd=Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($nodeCmd) {$Node=$nodeCmd.Source}
}
$cfg=[ordered]@{
    python=[string]$path
    data=$data
    work=$work
    node=(Resolve-AliceFile $Node)
    weflow=(Resolve-AliceFile $WeFlow)
    codex=(Resolve-AliceFile $Codex)
    agy=(Resolve-AliceFile $Agy)
    model=$Model
    alice_port=$AlicePort
    pet=(Join-Path $PSScriptRoot ('build\'+[char]0x5C0F+[char]0x7231+[char]0x4E3D+[char]0x4E1D+'.exe'))
}
$json=$cfg | ConvertTo-Json
$bytes=[Text.UTF8Encoding]::new($false).GetBytes($json)
$fd=[IO.File]::Open($file,'CreateNew','Write','None')
try {$fd.Write($bytes,0,$bytes.Length)}finally{$fd.Dispose()}
Write-Output 'Local configuration created in cordis\she-love-me\runtime.json'
