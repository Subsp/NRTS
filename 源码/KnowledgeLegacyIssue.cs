using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    static string LegacyIssueType(string code){
        if(code.StartsWith("identity.",StringComparison.Ordinal))return "identity_ambiguity";
        if(code.StartsWith("version.",StringComparison.Ordinal))return "version_applicability";
        if(code=="context.configuration_conflict"||code=="configuration.conflict")return "configuration_conflict";
        if(code.StartsWith("evidence.",StringComparison.Ordinal))return "evidence_mismatch";
        if(code.StartsWith("reading.",StringComparison.Ordinal)||code=="semantic.insufficient"||code=="model.gap")return "evidence_missing";
        if(code.StartsWith("native.",StringComparison.Ordinal)||code.StartsWith("design.",StringComparison.Ordinal))return "native_structure_ambiguity";
        if(code.StartsWith("kernel.",StringComparison.Ordinal)||code=="candidate.unresolved")return "candidate_validation";
        throw new KnowledgeError("issue.legacy_type_unknown","This legacy diagnostic has no registered mapping.","diagnostic.code");
    }
    Map LegacyIssueProvenance(string id,string scope){
        var history=Get(id,"LegacyIssueDiagnostic");
        D.Require(D.Text(history,"scope")==scope,"reference.cross_project","Legacy diagnostic is outside the requested issue scope.","scope");
        return history;
    }
    static object LegacyIssueSubject(object value){
        var map=value as Map;
        if(map!=null)return map.Where(x=>x.Key!="read_id"&&x.Key!="taskDirectory")
            .ToDictionary(x=>x.Key,x=>LegacyIssueSubject(x.Value),StringComparer.Ordinal);
        var list=value as IEnumerable<object>;
        return list==null?value:list.Select(LegacyIssueSubject).ToArray();
    }
    Map ImportLegacyIssue(Map args){
        var scope=NormalizeIssueScope(D.MapAt(args,"scope"));
        var diagnostic=D.MapAt(args,"diagnostic");
        string projectScope=D.Text(scope,"projectScope");
        D.Require(D.Text(diagnostic,"scope")==projectScope,"reference.cross_project","Legacy diagnostic scope does not match this import.","diagnostic.scope");
        string legacyId=D.Text(diagnostic,"id"),code=D.Text(diagnostic,"code");
        D.Require(Regex.IsMatch(legacyId,@"\Aissue-[0-9a-f]{32}\z"),"issue.legacy_identity","Legacy diagnostic ID is not in the archive format.","diagnostic.id");
        string type=LegacyIssueType(code), archiveHash=D.Text(args,"archiveSha256"),rowHash=D.Hash(diagnostic);
        string linkId=D.Id("LegacyIssueDiagnostic/1",project.RootId,projectScope,legacyId,archiveHash,rowHash);
        var anchor=D.Obj("schemaVersion",3,"legacyDiagnosticRef",linkId,"archiveSha256",archiveHash,"originalDiagnosticId",legacyId,
            "diagnosticFingerprint",rowHash,"scope",projectScope,"dimension",D.Text(diagnostic,"dimension"),"code",code,
            "originalStatus",D.Text(diagnostic,"status"));
        if(store.Find(linkId)==null)Add("issue-legacy",linkId,"LegacyIssueDiagnostic",anchor);
        var reference=D.Obj("kind","legacy_issue_diagnostic","id",linkId,"fingerprint",D.Hash(anchor));
        var imported=new Map(args,StringComparer.Ordinal);
        imported["issueType"]=type;
        imported["reason"]=D.Text(args,"reason");
        imported["trigger"]=D.Obj("sourceKind","legacy_diagnostic");
        var stableSource=D.Obj("originalDiagnosticId",legacyId,"dimension",D.Text(diagnostic,"dimension"),
            "code",code,"subject",LegacyIssueSubject(D.Get(diagnostic,"subject")));
        return RegisterDurableIssue(imported,scope,reference,reference,stableSource);
    }
}
}
