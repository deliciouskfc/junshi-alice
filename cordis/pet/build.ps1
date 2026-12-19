#Requires -Version 5.1
[CmdletBinding()]
param([string]$OutDir = '')
$ErrorActionPreference='Stop'
$repo=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$project=$repo
$scratch=Join-Path $project 'work\pet-motion'
if(-not $OutDir){$OutDir=Join-Path $repo 'build'}
$OutDir=[IO.Path]::GetFullPath($OutDir)
foreach($folder in @($scratch,$OutDir)){[void][IO.Directory]::CreateDirectory($folder)}
$env:TMP=$scratch
$env:TEMP=$scratch
$env:TMPDIR=$scratch
$env:XDG_CACHE_HOME=Join-Path $scratch 'cache'
$env:DOTNET_CLI_HOME=Join-Path $scratch 'dotnet'
$env:DOTNET_CLI_TELEMETRY_OPTOUT='1'
$net=Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319'
$cc=Join-Path $net 'csc.exe'
$art=Join-Path $repo 'cordis\she-love-me\aris-pixel.png'
$ico=Join-Path $scratch 'alice-pixel.ico'
# Derive a multi-size, transparent Windows application icon from the same artwork.
Add-Type -AssemblyName System.Drawing
$portrait=[Drawing.Bitmap]::FromFile($art)
$resources=@()
try {
    foreach ($n in @(16,24,32,48,64,128,256)){
        $bmp=[Drawing.Bitmap]::new($n,$n,[Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $g=[Drawing.Graphics]::FromImage($bmp)
        $stream=[IO.MemoryStream]::new()
        try{
            $g.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $g.PixelOffsetMode=[Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $g.Clear([Drawing.Color]::Transparent)
            $dest=[Drawing.Rectangle]::new(0,0,$n,$n)
            $edge=[int](($portrait.Width-$portrait.Height)/2)
            $g.DrawImage($portrait,$dest,$edge,0,$portrait.Height,$portrait.Height,[Drawing.GraphicsUnit]::Pixel)
            $bmp.Save($stream,[Drawing.Imaging.ImageFormat]::Png)
            $resources+=@([pscustomobject]@{Width=($n%256);Data=$stream.ToArray()})
        }finally{$stream.Dispose();$g.Dispose();$bmp.Dispose()}
    }
}finally{$portrait.Dispose()}
$bin=[IO.BinaryWriter]::new([IO.File]::Create($ico))
try{
    $bin.Write([UInt16]0);$bin.Write([UInt16]1);$bin.Write([UInt16]$resources.Count)
    $offset=6+16*$resources.Count
    foreach($res in $resources){
        $bin.Write([byte]$res.Width);$bin.Write([byte]$res.Width);$bin.Write([UInt16]0)
        $bin.Write([UInt16]1);$bin.Write([UInt16]32);$bin.Write([int]$res.Data.Length)
        $bin.Write([int]$offset);$offset+=$res.Data.Length
    }
    foreach($res in $resources){$bin.Write([byte[]]$res.Data)}
}finally{$bin.Dispose()}
$exe=Join-Path $OutDir (([string][char]0x5C0F)+[char]0x7231+[char]0x4E3D+[char]0x4E1D+'.exe')
$files=@((Join-Path $repo 'cordis\ArisPet.cs'))
foreach($module in @('Settings','Board','Ink','Feedback','Launcher','Usage','TaskHint','Docking','Surface','Diagnostics')){
    $files+=@(Join-Path $PSScriptRoot ($module+'.cs'))
}
$refs=@('/r:System.Drawing.dll','/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll')
foreach ($lib in @('UIAutomationClient','UIAutomationTypes','WindowsBase')){
    $refs+=@('/r:'+(Join-Path $net ('WPF\'+$lib+'.dll')))
}
& $cc /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /warn:4 ('/out:'+$exe) ('/win32icon:'+$ico) ('/resource:'+$art+',Companion.aris-pixel.png') @refs @files
if($LASTEXITCODE -ne 0){throw 'Desktop companion build failed'}
Get-Item -LiteralPath $exe|Select-Object Name,Length,@{Name='Version';Expression={$_.VersionInfo.ProductVersion}}
