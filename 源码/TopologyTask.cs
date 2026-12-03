using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace LayerDesk {
internal static class TopologyTask {
    public static void ExportCatalog(string root,string scope,string destination,bool subtree=false,bool layer=false){
        using(Project.AcquireProjectLock(root)){
        var project=new Project(root);
        if(scope=="")scope=project.RootId;
        Project.Check(project.Items.ContainsKey(scope),"工程中找不到指定的对象。");
        var objects=project.Order.Where(id=>id==scope||(layer?project.Items[id].Parent==scope:subtree&&project.Below(id,scope))).ToList();
        var inputs=objects.SelectMany(id=>LayerLiterature.Collect(project,id)).GroupBy(d=>d.Owner+"\n"+d.FileName).Select(g=>g.First()).Where(d=>{
            Item owner;string[] tags;
            return !project.Items.TryGetValue(d.Owner,out owner)||owner.Part.documentTags==null||
                !owner.Part.documentTags.TryGetValue(d.FileName,out tags)||tags==null||
                (!tags.Contains("历史取证快照")&&(!tags.Contains("建模规范")||tags.Contains("来源原件")));
        }).OrderBy(d=>d.FileName,StringComparer.OrdinalIgnoreCase).ThenBy(d=>d.Owner).ToList();
        project.FreezeSourceInputs(inputs);
        var docs=inputs.Select((d,i)=>{
            var revision=d.Path==null?null:project.CurrentSource(d.Owner,d.FileName);
            return new {
            id=SourceFormat.FromFile(d.FileName).Letter+(i+1),file=d.FileName,owner=d.Owner,path=revision==null?d.Path:revision.path,documentId=project.DocumentId(d.Owner,d.FileName),
            documentRevisionId=revision==null?null:revision.revisionId,digest=revision==null?null:revision.sha256
            };
        }).ToArray();
        var nodes=objects.Select(id=>new {id=id,name=project.Items[id].Part.name,parent=id==scope?null:project.Items[id].Parent,ports=project.Items[id].Part.ports,
            nameSources=project.ObjectVersionSources(id,id==scope), nameEvidence=project.Items[id].Part.nameSources,kind=project.Items[id].Part.kind,category=project.Items[id].Part.category}).ToArray();
        var inside=new System.Collections.Generic.HashSet<string>(objects);
        Func<End,object> describe=end=>new {node=end.node,port=end.port,objectName=project.Items[end.node].Part.name,
            portName=project.PortName(end),inScope=inside.Contains(end.node)};
        var connections=project.Links.edges.Where(e=>inside.Contains(e.from.node)||inside.Contains(e.to.node)).Select(e=>new {
            id=e.id,dimension=e.dimension,name=e.name,from=describe(e.from),to=describe(e.to),
            direction=e.MatchesReview()?e.review.direction:null,carrier=e.MatchesReview()?e.review.carrier:null,
            relationType=e.MatchesReview()?e.review.relationType:null,condition=e.MatchesReview()?e.review.condition:null,
            variant=e.MatchesReview()?e.review.variant:null,pathKind=e.MatchesReview()?e.review.pathKind:null,claimLevel=e.MatchesReview()?e.review.claimLevel:null,
            via=e.MatchesReview()?e.review.via:null,basis=e.MatchesReview()?e.review.basis:null,review=e.review,reviewApplies=e.MatchesReview(),sketchNote=e.sketchNote}).ToArray();
        File.WriteAllText(destination,Project.Json(new {schemaVersion=2,identityDecisions=project.Links.identityHistory,layerSketches=(project.Links.layerSketches??new System.Collections.Generic.List<RefinementRow>()).Where(s=>inside.Contains(s.scope)).ToArray(),projectRoot=project.Root,projectId=project.RootId,scope=scope,name=project.Items[scope].Part.name,documents=docs,objects=nodes,connections=connections}),new UTF8Encoding(false));
        }
    }
    public static string Quote(string value){
        var result=new StringBuilder("\"");int slashes=0;
        foreach(var c in value){
            if(c=='\\'){slashes++;continue;}
            if(c=='"'){result.Append('\\',2*slashes+1);result.Append(c);}
            else{result.Append('\\',slashes);result.Append(c);}
            slashes=0;
        }
        return result.Append('\\',2*slashes).Append('"').ToString();
    }
}

public partial class MainForm {
    internal void OpenArchive(string file){
        Guard(()=>OpenGraphArchive(file));
    }
    void PickArchive(){
        var origin=model;string scope=canvas.Scope,dimension=canvas.Mode;
        RefinementArchive.Pick(this,origin,scope,dimension,file=>OpenGraphArchive(file));
    }
    void ReadTopology(string id,string dimension,string archive=null,bool boardLevel=false,Project origin=null){
        origin=origin??model;
        Project.Check(origin.Dimension(dimension),"工程中没有以下图类型："+dimension);
        string key=archive==null?PageKey(boardLevel?"一键建立":"生成",origin.Root,id,dimension):PageKey("归档",origin.Root,RefinementArchive.ResultPath(archive));
        var current=(RefinementDialog)ShowPage(key,()=>{
            var dialog=new RefinementDialog(origin,id,dimension,ShowOriginal);
            if(archive==null&&!boardLevel&&id==origin.RootId&&dimension==Project.Electric)
                dialog.BoardOnly=()=>ReadTopology(id,dimension,null,true,origin);
            dialog.OpenOtherArchive=file=>ReadTopology(dialog.TargetScope,dialog.TargetDimension,file,false,dialog.TargetProject);
            if(boardLevel)dialog.StartBoardOverview();
            try{if(archive!=null)dialog.OpenArchive(archive);return dialog;}catch{dialog.Dispose();throw;}
        },page=>{var applied=(RefinementDialog)page;RefreshAfter(applied.TargetProject,applied.LastApplication);});
        if(archive!=null){
            if(!IsCurrent(current.TargetProject)){Bind(new Project(current.TargetProject.Root),true);StartWatch();}
            if(canvas.Scope!=current.TargetScope)Navigate(current.TargetScope,null,true);
            if(canvas.Mode!=current.TargetDimension)Mode(current.TargetDimension);
            SetStatus("已切换到这份结果对应的对象和图类型");
        }
    }
}
}
