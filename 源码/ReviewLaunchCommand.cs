using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class ReviewActivation {
    internal readonly string Id, ProjectId, ProjectRevision, RevisionId, RevisionFingerprint, ProfileId, ProfileFingerprint, EvidenceFingerprint;
    internal readonly DateTimeOffset Expires;
    ReviewActivation(Map payload,string signer){
        ProjectId=D.Text(payload,"projectId");
        ProjectRevision=D.Text(payload,"projectRevisionFingerprint");
        RevisionId=D.Text(payload,"claimRevisionId");
        RevisionFingerprint=D.Text(payload,"claimRevisionFingerprint");
        ProfileId=D.Text(payload,"reviewerProfileId");
        ProfileFingerprint=D.Text(payload,"reviewerProfileFingerprint");
        EvidenceFingerprint=D.Text(payload,"evidenceSetFingerprint");
        Expires=ReviewCrypto.Time(payload,"expiresAt");
        Id=D.Id("ReviewActivation/1",signer,D.Text(payload,"requestId"),D.Text(payload,"projectRootFingerprint"));
    }
    internal static string RootFingerprint(string root){
        string full=KnowledgeStore.ValidateRoot(root).TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar).ToUpperInvariant();
        return D.Id("ReviewRoot/1",full);
    }
    internal static ReviewActivation Verify(string root,Map packet,IEnumerable<Map> keys,DateTimeOffset now){
        KnowledgeContract.Record("ReviewLaunchPacket",packet);
        var payload=D.MapAt(packet,"authorization");
        string keyId=D.Text(packet,"keyId");
        D.Require(keyId==D.Text(payload,"orchestratorKeyId"),"review.orchestrator_signature",
            "The packet and signed authorization name different orchestrators.","keyId");
        var key=keys.SingleOrDefault(k=>D.Text(k,"keyId")==keyId&&D.Flag(k,"enabled"));
        D.Require(key!=null,"review.orchestrator_untrusted","No active installation key authorizes review orchestration.","keyId");
        D.Require(D.Strings(key,"allowedProfiles").Contains(D.Text(payload,"reviewerProfileId")),
            "review.profile_unknown","The installation signing key is not authorized for this profile.","reviewerProfileId");
        bool valid=false;
        try{
            var modulus=Convert.FromBase64String(D.Text(key,"modulus"));
            var exponent=Convert.FromBase64String(D.Text(key,"exponent"));
            if(modulus.Length>=256&&modulus.Length<=512&&exponent.Length>0&&exponent.Length<=4){
                using(var keyVerifier=new RSACryptoServiceProvider(new CspParameters(24))){
                    keyVerifier.PersistKeyInCsp=false;
                    keyVerifier.ImportParameters(new RSAParameters{Modulus=modulus,Exponent=exponent});
                    valid=keyVerifier.VerifyData(Encoding.UTF8.GetBytes(D.Json(payload)), "SHA256", Convert.FromBase64String(D.Text(packet,"signature")));
                }
            }
        }catch(FormatException){}catch(CryptographicException){}
        D.Require(valid,"review.orchestrator_signature","The authorization is not signed by an installed orchestration key.","signature");
        D.Require(D.Text(payload,"projectRootFingerprint")==RootFingerprint(root),
            "review.project_changed","The authorization names a different local project instance.","projectRootFingerprint");
        DateTimeOffset issued,expires;
        bool time=DateTimeOffset.TryParseExact(D.Text(payload,"issuedAt"),"o",System.Globalization.CultureInfo.InvariantCulture,
            System.Globalization.DateTimeStyles.None,out issued) &&
            DateTimeOffset.TryParseExact(D.Text(payload,"expiresAt"),"o",System.Globalization.CultureInfo.InvariantCulture,
            System.Globalization.DateTimeStyles.None,out expires);
        // Parse again only after the signed timestamp representation was accepted.
        D.Require(time,"review.activation_time","The authorization timestamps must use round-trip ISO format.","expiresAt");
        issued=ReviewCrypto.Time(payload,"issuedAt");expires=ReviewCrypto.Time(payload,"expiresAt");
        D.Require(issued<=now&&expires>now&&expires>issued&&expires-issued<=TimeSpan.FromMinutes(15),
            "review.activation_time","The signed activation is expired, premature or outside its time limit.","expiresAt");
        return new ReviewActivation(payload,keyId);
    }
}
internal static class ReviewLaunchCommand {
    internal static void Run(string root,string requestPath,string outputPath){
        KnowledgeCommand.ValidatePaths(root,requestPath,outputPath);
        using(var output=new FileStream(outputPath,FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var writer=new StreamWriter(output,new UTF8Encoding(false)))writer.WriteLine(D.Json(Execute(root,requestPath)));
    }
    static Map Execute(string root,string requestPath){
        var response=D.Obj();
        try{
            D.Require(new FileInfo(requestPath).Length<=32768,"knowledge.budget","Review authorization exceeds its input budget.");
            var packet=(Map)NativeFactJson.Read(File.ReadAllBytes(requestPath));
            var installation=ReviewProfile.Installation();
            var activation=ReviewActivation.Verify(root,packet,D.Maps(installation,"orchestratorKeys"),DateTimeOffset.UtcNow);
            response=D.Obj("ok",true,"code","knowledge.ok","result",InstalledReviewOrchestrator.Run(root,activation));
        }catch(KnowledgeError ex){
            response=KnowledgeCommand.Failure(ex);Environment.ExitCode=1;
            Project.AuditReviewLaunchFailure(root,ex.Code);
        }catch(Exception){
            response=KnowledgeCommand.Failure(new KnowledgeError("review.launch_failed","The isolated review could not be launched."));
            Environment.ExitCode=1;Project.AuditReviewLaunchFailure(root,"review.launch_failed");
        }
        return response;
    }
}
public partial class Project {
    internal static void AuditReviewLaunchFailure(string root,string code){
        try{
            root=KnowledgeStore.ValidateRoot(root);
            using(new ProjectGate(root)){
                var project=new Project(root);
                new KnowledgeStore(project.Root,project.RootId).Audit(D.Obj("operation","review.orchestrate","status","rejected",
                    "code",code,"createdAt",D.Utc()));
            }
        }catch(KnowledgeError){}catch(IOException){}catch(UnauthorizedAccessException){}
    }
}
}
