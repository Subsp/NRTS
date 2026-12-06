using System;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
public partial class Project {
    const string RelationOperation="design.same_net_relation";
    const string TargetContract="nrts-relation-target/1";

    internal Map InspectRelationTarget(out byte[] bytes){
        var managed=ManagedProject.Current(Root);
        return managed.ReadRelationTarget(RootedPlanFile(LinksFile),out bytes);
    }
    internal static string CandidateValidationBasis(Map revisionRef,string projectRevision,string closure,string basis){
        return D.Id("CandidateTargetValidation/1",revisionRef,projectRevision,closure,basis);
    }
    internal Map BindRelationTarget(Map target,Map revision,Map plan,Map[] operations,string validationFingerprint){
        var managed=ManagedProject.Current(Root);
        var entry=SingleRelationEntry(plan);
        target["contractVersion"]=TargetContract;
        target["projectInstanceId"]=managed.InstanceId;
        target["projectRevisionFingerprint"]=D.Text(plan,"baseProjectRevisionFingerprint");
        target["candidateId"]=D.Text(revision,"candidateId");
        target["candidateRevisionId"]=D.Text(revision,"revisionId");
        target["targetCount"]=1;
        target["targetFileRef"]=LinksFile;
        target["targetFileType"]="formal_relation_index";
        target["operationKind"]=RelationOperation;
        target["exactOperations"]=operations;
        target["expectedResultSha256"]=D.Text(entry,"afterSha256");
        target["dependencyClosureFingerprint"]=D.Text(plan,"dependencyClosureFingerprint");
        target["validationFingerprint"]=validationFingerprint;
        target["admissionFingerprint"]=D.Id("RelationTargetAdmission/1",target);
        return target;
    }
    static Map SingleRelationEntry(Map plan){
        var entries=D.Maps(plan,"entries").ToArray();
        D.Require(entries.Length==1,"candidate.target_not_admitted","Exactly one formal relation target is required.");
        var entry=entries[0];
        D.Require(D.Text(entry,"relativePath")==LinksFile&&D.Text(entry,"operation")=="replace"&&D.Flag(entry,"beforeExists")&&
            D.Get(entry,"createdDirectories") is System.Collections.IList&&!D.Strings(entry,"createdDirectories").Any()&&
            D.Digest(D.Text(entry,"beforeSha256"))&&D.Digest(D.Text(entry,"afterSha256"))&&
            D.Strings(entry,"operationKeys").Count()==1,"candidate.target_not_admitted",
            "The only admitted change is one replacement of the existing root relation file, with no directory changes.");
        return entry;
    }
    internal Map RequireAdmittedPlan(Map plan,Map revision=null,string validationFingerprint=null){
        var managed=ManagedProject.Current(Root);
        var entry=SingleRelationEntry(plan);
        var admission=D.MapAt(plan,"targetAdmission");
        D.Require(admission.Count>0,"candidate.target_not_admitted","The historical plan lacks an authenticated target admission.");
        KnowledgeContract.Record("B4TargetAdmission",admission);
        var exact=D.Maps(admission,"exactOperations").ToArray();
        var admissionContents=new Map(admission);admissionContents.Remove("admissionFingerprint");
        var planContents=new Map(plan);planContents.Remove("planId");planContents.Remove("planFingerprint");
        var effects=D.Maps(plan,"operationEffects").ToArray();
        D.Require(D.Text(admission,"projectInstanceId")==managed.InstanceId&&D.Text(plan,"projectId")==managed.ProjectId&&
            D.Text(admission,"targetCanonicalPath")==Path.Combine(Root,LinksFile)&&
            D.Text(admission,"projectRevisionFingerprint")==D.Text(plan,"baseProjectRevisionFingerprint")&&
            D.Text(admission,"candidateRevisionId")==D.Text(D.MapAt(plan,"candidateRevisionRef"),"id")&&
            D.Text(admission,"targetBaseSha256")==D.Text(entry,"beforeSha256")&&
            D.Text(admission,"expectedResultSha256")==D.Text(entry,"afterSha256")&&
            D.Text(admission,"dependencyClosureFingerprint")==D.Text(plan,"dependencyClosureFingerprint")&&
            D.Text(admission,"admissionFingerprint")==D.Id("RelationTargetAdmission/1",admissionContents)&&
            D.Text(plan,"planFingerprint")==D.Id("ChangePlanContent/1",planContents)&&
            D.Text(plan,"planId")==D.Id("ChangePlanV1",managed.ProjectId,D.Text(plan,"planFingerprint"))&&
            exact.Length==1&&D.Text(exact[0],"type")==RelationOperation&&D.Text(exact[0],"direction")=="undirected"&&
            effects.Length==1&&D.Text(effects[0],"operationKey")==D.Strings(entry,"operationKeys").Single(),
            "candidate.target_not_admitted","The frozen admission does not match the exact scoped plan.");
        if(revision!=null)D.Require(D.Text(admission,"candidateId")==D.Text(revision,"candidateId")&&
            D.Json(exact)==D.Json(D.Get(revision,"operationSet"))&&
            D.Text(admission,"validationFingerprint")==validationFingerprint,
            "candidate.target_not_admitted","The frozen admission does not match the current validation and operation.");
        return entry;
    }
    string VerifyRelationTarget(Map plan,bool requireOriginalIdentity){
        byte[] bytes;
        var current=InspectRelationTarget(out bytes);
        var frozen=D.MapAt(plan,"targetAdmission");
        D.Require(D.Text(current,"targetCanonicalPath")==D.Text(frozen,"targetCanonicalPath")&&
            D.Text(current,"targetVolumeIdentity")==D.Text(frozen,"targetVolumeIdentity")&&
            (!requireOriginalIdentity||D.Text(current,"targetFileIdentity")==D.Text(frozen,"targetFileIdentity")),
            "decision.stale","The planned relation file identity has changed.",LinksFile);
        return D.Text(current,"targetBaseSha256");
    }
}
}
