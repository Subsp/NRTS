using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class ReviewProfile {
    internal const string Policy="nrts-independent-review";
    internal const int PolicyVersion=1;
    internal const string ReadTool="review.read_evidence";
    internal readonly Map Definition;
    internal readonly string Prompt, Fingerprint;
    internal string Id {get{return D.Text(Definition,"reviewerProfileId");}}
    internal Map Budget {get{return D.MapAt(Definition,"budget");}}

    // The installation and the in-process Orchestrator own this configuration.
    // No Knowledge Command request can register a profile or configure its provider.
    internal static Map Installation(){
        string directory=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"智能体");
        var config=(Map)NativeFactJson.Read(File.ReadAllBytes(Path.Combine(directory,"review-profiles.json")));
        KnowledgeContract.Record("ReviewInstallation",config);
        D.Require(!D.Maps(config,"profiles").GroupBy(p=>D.Text(p,"reviewerProfileId"),StringComparer.Ordinal).Any(g=>g.Count()>1)&&
            !D.Maps(config,"orchestratorKeys").GroupBy(k=>D.Text(k,"keyId"),StringComparer.Ordinal).Any(g=>g.Count()>1),
            "review.profile_untrusted","The installation configuration contains duplicate authority identifiers.");
        return config;
    }
    internal static ReviewProfile Installed(string id){
        var config=Installation();
        var item=D.Maps(config,"profiles").SingleOrDefault(p=>D.Text(p,"reviewerProfileId")==id);
        D.Require(item!=null&&D.Flag(item,"enabled"),"review.profile_unknown","Review profile is not enabled in the installation.","reviewerProfileId");
        var tools=D.MapAt(config,"toolRegistry");
        D.Require(D.Text(tools,"toolId")==ReadTool,"review.profile_untrusted","Review installation advertises an unknown tool.","toolRegistry");
        D.Require(D.Text(item,"toolRegistrySha256")==D.Hash(tools)&&
            D.Text(item,"toolRegistryVersion")==D.Text(tools,"version"),"review.integrity_mismatch","Installed tool registry differs from the pinned profile.","toolRegistrySha256");
        return new ReviewProfile(item,D.Text(item,"prompt"));
    }
    internal ReviewProfile(Map definition,string prompt){
        Definition=new Map(definition,StringComparer.Ordinal);
        Definition.Remove("prompt");
        Prompt=prompt;
        KnowledgeContract.Record("ReviewProfile",Definition);
        D.Require(D.Text(Definition,"promptSha256")==ReviewCrypto.TextHash(prompt),"review.integrity_mismatch","Installed prompt differs from the pinned profile.","promptSha256");
        D.Require(D.Strings(Definition,"allowedTools").SequenceEqual(new[]{ReadTool})&&
            D.Strings(Definition,"allowedSourceKinds").All(k=>k=="text_span"||k=="native_fact"),
            "review.profile_untrusted","Installation contains a capability outside the independent review policy.","allowedTools");
        Fingerprint=D.Id("ReviewProfile/1",Definition);
    }
}
internal static class ReviewCrypto {
    internal static string TextHash(string value){return NativeFactJson.Hash(Encoding.UTF8.GetBytes(value));}
    internal static string Token(){
        var bytes=new byte[32];
        using(var rng=RandomNumberGenerator.Create())rng.GetBytes(bytes);
        return Convert.ToBase64String(bytes);
    }
    internal static bool Matches(string token,string hash){
        if(String.IsNullOrEmpty(token)||token.Length!=44||!D.Digest(hash))return false;
        string actual=TextHash(token);
        int differences=0;
        for(int i=0;i<actual.Length;i++)differences|=actual[i]^hash[i];
        return differences==0;
    }
    internal static string Timestamp(DateTimeOffset t){return t.UtcDateTime.ToString("o",CultureInfo.InvariantCulture);}
    internal static DateTimeOffset Time(Map m,string field){return DateTimeOffset.Parse(D.Text(m,field),CultureInfo.InvariantCulture);}
}
internal sealed class ReviewLease {
    internal readonly string AssignmentId, GrantId, RunId, Token;
    internal ReviewLease(string assignment,string grant,string run,string token){
        AssignmentId=assignment;GrantId=grant;RunId=run;Token=token;
    }
}
}
