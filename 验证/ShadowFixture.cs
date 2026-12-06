using System;
using System.IO;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal static class ShadowFixture {
    internal static void Main(string[] args){
        if(args.Length==4&&args[0]=="--shadow-fixture"){
            string root=Path.GetFullPath(args[1]),input=args[2],output=args[3];
            string fixture=Path.Combine(Path.GetDirectoryName(AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar)),"project");
            if(!String.Equals(root,fixture,StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("The disposable host only accepts its adjacent fixture root.");
            KnowledgeCommand.ValidatePaths(root,input,output);
            Map response;
            try{
                response=Project.ExecuteSyntheticShadowFixture(root,(Map)NativeFactJson.Read(File.ReadAllBytes(input)));
            }catch(KnowledgeError ex){response=KnowledgeCommand.Failure(ex);}
            using(var stream=new FileStream(output,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            using(var writer=new StreamWriter(stream,new UTF8Encoding(false)))writer.WriteLine(D.Json(response));
            if(!D.Flag(response,"ok"))Environment.ExitCode=1;
        }else throw new InvalidDataException("No shadow fixture command.");
    }
}
}
