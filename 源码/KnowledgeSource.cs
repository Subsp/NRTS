using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
public partial class Project {
    internal string KnowledgeDocument(string id){
        var paths=Items.Values.SelectMany(item=>item.Files.Where(file=>DocumentId(item.Part.id,DocumentKey(item,file))==id)).ToArray();
        D.Require(paths.Length==1,"knowledge.source_unknown","Document identity does not resolve uniquely in this project.");
        string path=paths[0];CheckLocation(Path.GetDirectoryName(path));
        D.Require(!IsLink(path)&&File.Exists(DiskPath(path)),"knowledge.source_unknown","Document is inaccessible or became a link.");
        return DiskPath(path);
    }
    internal Map KnowledgeSnapshot(string scope){
        if(String.IsNullOrEmpty(scope))scope=RootId;
        D.Require(Items.ContainsKey(scope),"knowledge.scope","Unknown project scope.");
        var nodes=Order.Where(id=>id==scope||Items[id].Parent==scope).ToArray();
        var dimensions=Registry.dimensions.OrderBy(k=>k.Key,StringComparer.Ordinal).Select(k=>
            D.Obj("dimension",k.Key,"predicates",k.Value.types.OrderBy(t=>t,StringComparer.Ordinal).ToArray())).ToArray();
        return D.Obj("projectId",RootId,"scope",scope,"projectRevision",AgentRevision(),
            "objects",nodes.Select(id=>D.Obj("id",id,"parent",Items[id].Parent,"name",Items[id].Part.name,
            "ports",Items[id].Part.ports.Select(port=>D.Obj("id",port.id,"name",port.name,"dimension",port.dimension)).ToArray())).ToArray(),
            "documents",nodes.SelectMany(id=>Items[id].Files.Select(f=>D.Obj("owner",id,"documentId",DocumentId(id,DocumentKey(Items[id],f)),
                "name",DocumentKey(Items[id],f)))).ToArray(),
            "predicateRegistry",D.Obj("version",PredicateRegistryVersion(),"predicatesByDimension",dimensions),
            "operationRegistry",D.Obj("version","knowledge/1","operations",new[]{"adopt_candidate"}));
    }
    internal string PredicateRegistryVersion(){
        var declarations=Registry.dimensions.OrderBy(k=>k.Key,StringComparer.Ordinal).Select(k=>
            D.Obj("dimension",k.Key,"predicates",k.Value.types.OrderBy(t=>t,StringComparer.Ordinal).ToArray())).ToArray();
        return D.Hash(D.Obj("schemaVersion",1,"policyVersion",Registry.policyVersion,"declarations",declarations));
    }
    internal bool KnowledgeProjectRef(string scope,string reference){
        const string prefix="@id:";
        if(!reference.StartsWith(prefix,StringComparison.Ordinal))return false;
        string id=reference.Substring(prefix.Length);
        return Items.ContainsKey(id)&&(id==scope||Below(id,scope));
    }
    internal bool KnowledgeDocumentInScope(string scope,string document){
        return Items.Values.Any(i=>(i.Part.id==scope||Below(i.Part.id,scope))&&
            i.Files.Any(file=>DocumentId(i.Part.id,DocumentKey(i,file))==document));
    }
    internal bool KnowledgeHistoricalDocumentInScope(string scope,string document){
        if(KnowledgeDocumentInScope(RootId,document))return false;
        var owners=Items.Values.Where(i=>
            (i.Part.documentIds!=null&&i.Part.documentIds.ContainsValue(document))||
            (i.Part.vacantDocumentIds!=null&&i.Part.vacantDocumentIds.ContainsValue(document))).ToArray();
        return owners.Length==1&&KnowledgeProjectRef(scope,"@id:"+owners[0].Part.id);
    }
}

internal sealed class KnowledgeSource {
    readonly Project project;
    readonly Dictionary<string,Map> nativePackages=new Dictionary<string,Map>(StringComparer.Ordinal);
    internal KnowledgeSource(Project project){this.project=project;}
    internal string Digest(string document){return KnowledgeFileHash(project.KnowledgeDocument(document));}
    internal static string KnowledgeFileHash(string path){
        using(var stream=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read))return SourceDocument.Hash(stream);
    }
    internal Map Native(string document,string sha){
        string key=document+":"+sha;
        Map cached;
        if(nativePackages.TryGetValue(key,out cached))return cached;
        string path=project.KnowledgeDocument(document);
        D.Require(SourceDocument.IsEasyEda(path),"knowledge.source_kind","Document is not a supported native design.");
        var pack=NativeFacts.Parse(path,project.RootId,document).Package();
        D.Require(D.Text(pack,"sha256")==sha,"knowledge.source_changed","Native source snapshot changed.");
        nativePackages.Add(key,pack);
        return pack;
    }
    internal Map Capture(Map args){
        string document=D.Text(args,"documentId"),kind=D.Text(args,"sourceKind"),sha=D.Text(args,"sourceSnapshot");
        var locator=D.MapAt(args,"locator");
        string hash,capture,tool;
        bool visual=kind=="image_region";
        if(kind=="native_fact"){
            RequireLocator(locator,"factId");
            var package=Native(document,sha);string id=D.Text(locator,"factId");
            var fact=D.Maps(package,"facts").SingleOrDefault(f=>D.Text(f,"factId")==id);
            D.Require(fact!=null,"knowledge.not_found","Native fact is absent in the source snapshot.");
            hash=D.Hash(fact);capture="core-native-record";tool=NativeFacts.Parser;
        }else{
            string path=project.KnowledgeDocument(document);
            var original=SourceDocument.ReadSnapshot(path,CancellationToken.None);
            D.Require(NativeFactJson.Hash(original)==sha,"knowledge.source_changed","Source bytes no longer match the supplied snapshot.");
            string suffix=Path.GetExtension(path).ToLowerInvariant();
            bool pages=suffix==".pdf"||SourceDocument.IsPresentation(path);
            if(visual){
                RequireLocator(locator,"page","region");
                int page=checked((int)D.Int(locator,"page"));
                var area=D.Array(locator,"region").Select(Convert.ToInt32).ToArray();
                D.Require(area.Length==4&&area[0]<area[2]&&area[1]<area[3],"knowledge.locator","Invalid region geometry.");
                int count;
                if(pages)count=ReadPages(path,original).Length;
                else{
                    D.Require(SourceDocument.IsImage(path),"knowledge.source_kind","Image-region capture requires an image or page source.");
                    SourceDocument.ImagePage(original,true);count=1;
                }
                D.Require(page>=1&&page<=count,"knowledge.locator","Image page is outside the source.");
                hash=D.Hash(new object[]{sha,page,area});capture="core-region-reference";tool="nrts-source/1";
            }else if(pages){
                RequireLocator(locator,"page");
                D.Require(kind=="text_span","knowledge.source_kind","Page text is only a text-span source.");
                var parts=ReadPages(path,original);
                int page=checked((int)D.Int(locator,"page"));
                D.Require(page>=1&&page<=parts.Length&&!String.IsNullOrWhiteSpace(parts[page-1]),"knowledge.locator","Page text is unavailable.");
                hash=Project.TextHash(parts[page-1]);capture="core-page-text";tool="nrts-source/1";
            }else{
                RequireLocator(locator,"start","end");
                D.Require(SourceDocument.HasSourceLines(path)&&!SourceDocument.IsEasyEda(path),"knowledge.source_kind","Capture native archives as facts and text as line-based sources.");
                var lines=Regex.Split(SourceDocument.DecodeText(original),@"\r\n|[\r\n\v\f\x1C-\x1E\x85\u2028\u2029]");
                int start=checked((int)D.Int(locator,"start")),end=checked((int)D.Int(locator,"end"));
                D.Require(start>=1&&end>=start&&end<=lines.Length&&end-start<120,"knowledge.locator","Line window is outside the source or exceeds 120 lines.");
                var text=String.Join("\n",lines.Skip(start-1).Take(end-start+1));
                D.Require(!String.IsNullOrWhiteSpace(text),"knowledge.locator","Line window is empty.");
                hash=Project.TextHash(text);capture="core-line-window";tool="nrts-source/1";
            }
        }
        string idRef=D.Hash(new object[]{project.RootId,document,sha,locator,kind,tool});
        return D.Obj("evidenceId",idRef,"sourceKind",kind,"projectId",project.RootId,"documentId",document,"sourceSnapshot",sha,
            "sha256",sha,"locator",locator,"contentHash",hash,"captureMethod",capture,"parserOrToolVersion",tool,
            "integrityStatus","legacy_unresolved","needsVisualReview",visual,"createdAt",D.Utc());
    }
    static string[] ReadPages(string path,byte[] bytes){
        return SourceDocument.IsPresentation(path)?SourceDocument.SlideText(bytes):PdfPages.Read(bytes);
    }
    static void RequireLocator(Map locator,params string[] keys){
        D.Require(locator.Count==keys.Length&&keys.All(locator.ContainsKey),"knowledge.locator","Locator fields do not match the source kind.");
    }
}
}
