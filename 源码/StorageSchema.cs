using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace LayerDesk {
public sealed class ScopedLayout{
    public Dictionary<string,int[]> positions {get;set;}
    public List<string> folded {get;set;}
}
public partial class Project{
    static void CheckSchema(string text,string filename){
        if(text==null)return;
        var raw=Decode<Dictionary<string,object>>(text);object version;
        Check(raw!=null&&(!raw.TryGetValue("schemaVersion",out version)||version is int&&((int)version==1||(int)version==2)),"不支持的工程文件结构版本："+filename);
    }
    static bool Nonblank(string value){return !String.IsNullOrWhiteSpace(value);}
    void ValidateSketches(Relations links,HashSet<string> ids){
        if(links.layerSketches==null)return;
        for(int i=0;i<links.layerSketches.Count;i++){
            var row=links.layerSketches[i];string path="layerSketches["+i+"]";
            Check(row!=null,path+" 不能为 null。");
            Check(row.kind=="sketch"&&row.dimension=="示意图"&&Dimension(row.dimension),path+" 的类型或维度无效。");
            Check(Nonblank(row.key)&&ids.Add(row.key),path+".key 缺失或重复。");
            Check(Nonblank(row.scope)&&Items.ContainsKey(row.scope),path+".scope 未指向本工程对象。");
            Check(Nonblank(row.name)&&Nonblank(row.left)&&Nonblank(row.right),path+" 缺少名称或端点名称。");
            Check(new[]{"无向","单向","双向"}.Contains(row.direction),path+".direction 无效。");
            foreach(var pair in new[]{Tuple.Create(row.leftId,"leftId",row.leftIdentityMode),Tuple.Create(row.rightId,"rightId",row.rightIdentityMode)}){
                Check(pair.Item3==null||pair.Item3=="mapped"||pair.Item3=="independent",path+" 的端点对应方式无效。");
                if(pair.Item3=="independent"){Check(String.IsNullOrEmpty(pair.Item1),path+" 的独立角色仍指向工程对象。");continue;}
                if(pair.Item3==null&&(String.IsNullOrEmpty(pair.Item1)||pair.Item1=="@module"))continue;
                string id=pair.Item1!=null&&pair.Item1.StartsWith("@id:",StringComparison.Ordinal)?pair.Item1.Substring(4):null;
                Check(id!=null&&Items.ContainsKey(id)&&(pair.Item3=="mapped"||id==row.scope||Items[id].Parent==row.scope),path+"."+pair.Item2+" 指向无效或不允许的对象："+pair.Item1);
            }
            Check(row.evidence!=null&&row.evidence.Count>0,path+".evidence 缺失。");
            for(int j=0;j<row.evidence.Count;j++){
                var e=row.evidence[j];string at=path+".evidence["+j+"]";
                Check(e!=null&&Nonblank(e.owner)&&Items.ContainsKey(e.owner)&&Nonblank(e.doc)&&
                    !Path.IsPathRooted(e.doc)&&!e.doc.Split('/','\\').Any(k=>k==".."||k=="."||k.Length==0)&&Nonblank(e.location)&&
                    e.start>0&&e.end>=e.start&&Nonblank(e.sha256)&&e.sha256.Length==64&&e.sha256.All(Uri.IsHexDigit)&&
                    (Nonblank(e.text)||e.HasVisualObservation()),at+" 证据定位无效。");
            }
            if(row.leftMention!=null)ValidateMention(row,true);
            if(row.rightMention!=null)ValidateMention(row,false);
        }
    }
    internal string DocumentId(string owner,string relativeFile){
        Item item;string id;
        if(owner!=null&&Items.TryGetValue(owner,out item)&&item.Part.documentIds!=null&&
            item.Part.documentIds.TryGetValue(relativeFile,out id)&&Nonblank(id))return id;
        if(owner!=null&&Items.TryGetValue(owner,out item)&&item.Part.vacantDocumentIds!=null&&
            item.Part.vacantDocumentIds.TryGetValue(relativeFile,out id)&&Nonblank(id))return id;
        return "doc-"+TextHash(RootId+"\n"+owner+"\n"+relativeFile.Replace('\\','/').ToUpperInvariant());
    }
    static bool RelocateReferences(object value,string oldOwner,string oldKey,string newOwner,string newKey,string documentId){
        bool changed=false;
        var raw=value as Dictionary<string,object>;
        if(raw!=null){
            if(Eq(Field(raw,"owner"),oldOwner)){
                foreach(var property in new[]{"file","doc"}){
                    var key=Field(raw,property);
                    if(key==null||!Eq(key.Replace('\\','/'),oldKey))continue;
                    string knownId=Field(raw,"documentId");if(Nonblank(knownId)&&knownId!=documentId)continue;
                    raw[property]=newKey;raw["owner"]=newOwner;raw["documentId"]=documentId;changed=true;
                }
            }
            foreach(var entry in raw.Values)changed|=RelocateReferences(entry,oldOwner,oldKey,newOwner,newKey,documentId);
        }else if(!(value is string)&&value is IEnumerable)
            foreach(var entry in (IEnumerable)value)changed|=RelocateReferences(entry,oldOwner,oldKey,newOwner,newKey,documentId);
        return changed;
    }
    void QueueMetadata(List<Change> changes,List<Action> writes,string file,string before,Dictionary<string,object> data){
        string next=Json(data);
        changes.Add(Metadata(file,before,next));writes.Add(()=>Write(file,next,before));
    }
    void SaveScopedLayouts(Dictionary<string,object> data){
        if(Layout.views==null)return;
        var raw=DocumentMap(data,"views");
        foreach(var entry in Layout.views){
            var shape=DocumentMap(raw,entry.Key);shape["positions"]=entry.Value.positions;shape["folded"]=entry.Value.folded;raw[entry.Key]=shape;
        }
        data["views"]=raw;
    }
}
}
