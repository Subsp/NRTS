using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
internal static class AssemblyCode {
    static string Canonical(string value){
        // The desktop csc gives this compiler-generated type a per-build GUID.
        return System.Text.RegularExpressions.Regex.Replace(value,@"(?<=<PrivateImplementationDetails>)[{][0-9a-fA-F-]{36}[}]","{module}");
    }
    static void Main(string[] args){
        var asm=Assembly.LoadFile(Path.GetFullPath(args[0]));
        const BindingFlags flags=BindingFlags.DeclaredOnly|BindingFlags.Instance|BindingFlags.Static|BindingFlags.Public|BindingFlags.NonPublic;
        using(var sha=SHA256.Create())using(var buffer=new MemoryStream())using(var w=new BinaryWriter(buffer)){
            foreach(var t in asm.GetTypes().OrderBy(t=>t.FullName,StringComparer.Ordinal)){
                w.Write(Canonical(t.FullName));if(args.Length>1)Console.WriteLine("type "+Canonical(t.FullName));
                foreach(var m in t.GetMethods(flags).Cast<MethodBase>().Concat(t.GetConstructors(flags)).OrderBy(m=>m.MetadataToken)){
                    w.Write(Canonical(m.ToString()));var body=m.GetMethodBody();
                    if(body!=null){var bytes=body.GetILAsByteArray();w.Write(bytes.Length);w.Write(bytes);if(args.Length>1)Console.WriteLine(Canonical(t.FullName)+"."+m.Name+" "+BitConverter.ToString(sha.ComputeHash(bytes)));}
                }
            }
            foreach(var name in asm.GetManifestResourceNames().OrderBy(x=>x,StringComparer.Ordinal))
                using(var s=asm.GetManifestResourceStream(name)){w.Write(name);w.Write(sha.ComputeHash(s));}
            w.Flush();buffer.Position=0;Console.WriteLine(BitConverter.ToString(sha.ComputeHash(buffer)).Replace("-","").ToLowerInvariant());
        }
    }
}
