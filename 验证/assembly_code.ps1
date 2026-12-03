param([string]$Assembly)
$ErrorActionPreference='Stop'
$asm=[Reflection.Assembly]::LoadFile((Resolve-Path -LiteralPath $Assembly).Path)
$flags=[Reflection.BindingFlags]'DeclaredOnly,Instance,Static,Public,NonPublic'
$sha=[Security.Cryptography.SHA256]::Create()
$buffer=New-Object IO.MemoryStream
$writer=New-Object IO.BinaryWriter($buffer)
try{
    foreach($t in ($asm.GetTypes()|Sort-Object FullName)){
        $writer.Write($t.FullName)
        $entries=@($t.GetMethods($flags)) + @($t.GetConstructors($flags))
        foreach($m in ($entries|Sort-Object MetadataToken)){
            $writer.Write($m.ToString())
            $il=$m.GetMethodBody()
            if($il){$b=$il.GetILAsByteArray();$writer.Write($b.Length);$writer.Write($b)}
        }
    }
    foreach($name in ($asm.GetManifestResourceNames()|Sort-Object)){
        $writer.Write($name)
        $stream=$asm.GetManifestResourceStream($name)
        try{$writer.Write($sha.ComputeHash($stream))}finally{$stream.Dispose()}
    }
    $writer.Flush();$buffer.Position=0
    [BitConverter]::ToString($sha.ComputeHash($buffer)).Replace('-','').ToLowerInvariant()
}finally{$writer.Dispose();$buffer.Dispose();$sha.Dispose()}
