param([string]$Destination)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$src=Join-Path $root '源码'
$cc=Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$inputs=(Get-ChildItem -LiteralPath $src -Filter '*.cs' | Sort-Object Name).FullName
$destExe=Join-Path $root 'NRTS.exe'
& $cc /nologo /nowarn:0649 /codepage:65001 /target:winexe /platform:x64 /optimize+ ("/out:"+$destExe) ("/win32manifest:"+(Join-Path $src '应用.manifest')) /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll /reference:Microsoft.CSharp.dll /reference:System.IO.Compression.dll /reference:System.Runtime.Serialization.dll @inputs
if($LASTEXITCODE){throw "编译失败，退出代码 $LASTEXITCODE"}
Copy-Item -LiteralPath $destExe -Destination (Join-Path $root '层图工作台.exe') -Force
$paths=@('NRTS.exe','层图工作台.exe','NRTS.exe.config','层图工作台.exe.config','pdfium.dll','requirements.txt','环境检查.ps1','使用说明.md')
foreach($folder in '智能体','建模规范','PDFium-licenses'){
    $paths+=Get-ChildItem -LiteralPath (Join-Path $root $folder) -File | ForEach-Object {$folder+'/'+$_.Name}
}
$files=[ordered]@{}
foreach($path in ($paths|Sort-Object)){$files[$path]=(Get-FileHash -LiteralPath (Join-Path $root $path)).Hash.ToLowerInvariant()}
$hashes=[ordered]@{}
foreach($i in @($inputs)+(Join-Path $src '应用.manifest')){$hashes[[IO.Path]::GetFileName($i)]=(Get-FileHash -LiteralPath $i).Hash.ToLowerInvariant()}
$sourceCommit=$null
$sourceDirty=$null
if((Test-Path -LiteralPath (Join-Path $root '.git')) -and (Get-Command git -ErrorAction SilentlyContinue)){
    $sourceDirty=[bool](git -C $root status --porcelain -- 源码)
    if(!$sourceDirty){$sourceCommit=(git -C $root log -1 --format=%H -- 源码)}
}
$manifest=[ordered]@{version='1.8.5';sourceCommit=$sourceCommit;sourceDirty=$sourceDirty;compiler=(Get-Item $cc).VersionInfo.FileVersion;sources=$hashes;files=$files}
[IO.File]::WriteAllText((Join-Path $root '发行清单.json'),($manifest|ConvertTo-Json -Depth 5),[Text.UTF8Encoding]::new($false))
if($Destination){
    if(Test-Path -LiteralPath $Destination){throw '发行目标必须为新的空目录路径。'}
    foreach($path in @($paths)+'发行清单.json'){
        $target=Join-Path $Destination $path
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($target)))|Out-Null
        Copy-Item -LiteralPath (Join-Path $root $path) -Destination $target
    }
}
