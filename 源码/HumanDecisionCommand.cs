using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal static class HumanDecisionCommand {
    internal const string DecisionDomain="NRTS/HumanDecision/1";
    internal const string RevokeDomain="NRTS/HumanDecisionRevoke/1";
    internal const string Algorithm="RSASSA-PKCS1-v1_5-SHA256";
    const string Installation="human-decision-authorities.json";
    internal static void Run(string root,string request,string output){
        KnowledgeCommand.ValidatePaths(root,request,output);
        Map result;
        try{
            D.Require(new FileInfo(request).Length<=32768,"knowledge.budget","Decision packet exceeds its size limit.");
            result=Project.ExecuteSignedHumanDecision(root,(Map)NativeFactJson.Read(File.ReadAllBytes(request)));
        }catch(Exception error){
            result=KnowledgeCommand.Failure(error);Environment.ExitCode=1;
        }
        using(var file=new FileStream(output,FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var writer=new StreamWriter(file,new UTF8Encoding(false)))writer.WriteLine(D.Json(result));
    }
    internal static DateTimeOffset Time(Map row,string field){
        DateTimeOffset time;
        D.Require(DateTimeOffset.TryParseExact(D.Text(row,field),"o",CultureInfo.InvariantCulture,DateTimeStyles.None,out time),
            "decision.time","Decision timestamps must use the invariant round-trip format.",field);
        return time;
    }
    internal static byte[] SigningBytes(string domain,Map payload){return Encoding.UTF8.GetBytes(D.Json(new object[]{domain,payload}));}
    static Map ReadInstallation(){
        string path=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,Installation);
        if(!File.Exists(path))return null;
        for(string current=path;!String.IsNullOrEmpty(current);current=Path.GetDirectoryName(current))
            D.Require((File.GetAttributes(current)&FileAttributes.ReparsePoint)==0,"decision.unauthorized","Authority configuration must not traverse links.");
        D.Require(new FileInfo(path).Length<=128*1024,"knowledge.budget","Human authority registration exceeds its size limit.");
        var config=(Map)NativeFactJson.Read(File.ReadAllBytes(path));
        KnowledgeContract.Record("HumanDecisionInstallation",config);
        return config;
    }
    internal static long RequestLifetimeSeconds(){
        var config=ReadInstallation();
        return config!=null&&config.ContainsKey("requestLifetimeSeconds")?D.Int(config,"requestLifetimeSeconds"):1800;
    }
    internal static Map Verify(Map packet,string instance){
        string domain=D.Text(packet,"domain");
        D.Require(domain==DecisionDomain||domain==RevokeDomain,"decision.signature_domain","Unknown human decision signing domain.");
        KnowledgeContract.Record(domain==DecisionDomain?"HumanDecisionEnvelope":"HumanDecisionRevokeEnvelope",packet);
        var payload=D.MapAt(packet,"payload");
        D.Require(D.Text(payload,"projectInstanceId")==instance,"decision.unauthorized","This signing packet names a different managed project instance.");
        var config=ReadInstallation();
        D.Require(config!=null,"decision.unauthorized","No installation authority is configured for signed human decisions.");
        var authorities=D.Maps(config,"authorities").ToArray();
        D.Require(authorities.Select(x=>D.Text(x,"keyId")).Distinct(StringComparer.Ordinal).Count()==authorities.Length,
            "decision.unauthorized","Human authorization keys must be unique.");
        var authority=authorities.SingleOrDefault(a=>D.Flag(a,"enabled")&&D.Text(a,"authorityId")==D.Text(payload,"authorityId")&&
            D.Text(a,"keyId")==D.Text(payload,"keyId")&&D.Text(a,"role")=="human_decision"&&D.Strings(a,"projectInstanceIds").Contains(instance));
        D.Require(authority!=null,"decision.unauthorized","The installation key is inactive or has no authority for this project instance.");
        bool valid=false;
        try{
            byte[] modulus=Convert.FromBase64String(D.Text(authority,"modulus")),exponent=Convert.FromBase64String(D.Text(authority,"exponent"));
            byte[] signature=Convert.FromBase64String(D.Text(packet,"signature"));
            if(modulus.Length>=256&&modulus.Length<=512&&exponent.Length>0&&exponent.Length<=4&&signature.Length==modulus.Length){
                using(var rsa=new RSACryptoServiceProvider(new CspParameters(24))){
                    rsa.PersistKeyInCsp=false;
                    rsa.ImportParameters(new RSAParameters{Modulus=modulus,Exponent=exponent});
                    valid=rsa.VerifyData(SigningBytes(domain,payload),"SHA256",signature);
                }
            }
        }catch(FormatException){}catch(CryptographicException){}
        D.Require(valid,"decision.signature","The packet signature does not match the registered human authority.");
        return payload;
    }
}
public partial class Project {
    internal static Map ExecuteSignedHumanDecision(string root,Map packet){
        root=KnowledgeStore.ValidateRoot(root);
        using(var gate=new ProjectGate(root)){
            D.Require(gate.Managed!=null,"decision.unauthorized","Signed human decisions require a managed project.");
            var payload=HumanDecisionCommand.Verify(packet,gate.Managed.InstanceId);
            var project=new Project(root);
            var store=new KnowledgeStore(project.Root,project.RootId);
            var now=DateTimeOffset.UtcNow;
            string baseRevision=project.AgentRevision(),domain=D.Text(packet,"domain");
            string hash=NativeFactJson.Hash(HumanDecisionCommand.SigningBytes(domain,payload));
            string key=D.Id("SignedHumanDecisionKey/1",hash);
            var audit=D.Obj("operation",domain,"projectInstanceId",gate.Managed.InstanceId,"authorizedPrincipal",D.Text(payload,"authorityId"),
                "keyId",D.Text(payload,"keyId"),"signedPayloadFingerprint",hash,"createdAt",ReviewCrypto.Timestamp(now));
            var previous=store.Replay(key,hash,"","",0,"");
            if(previous!=null)return D.Obj("ok",true,"code","knowledge.ok","result",previous);
            var core=new KnowledgeCore(project,store,baseRevision,audit);
            var result=core.RecordSignedDecision(domain,payload,packet,hash,now);
            var receipt=store.Commit(domain,baseRevision,key,hash,audit,core.Records,core.Changes,result);
            return D.Obj("ok",true,"code","knowledge.ok","result",receipt);
        }
    }
}
}
