using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;

namespace LayerDesk {
public sealed class DimensionDefinition {
    public string name {get;set;}
    public string question {get;set;}
    public string endpoints {get;set;}
    public string[] types {get;set;}
    public string[] basis {get;set;}
    public string exclude {get;set;}
    public override string ToString(){return name;}
    public bool Ready(){return !String.IsNullOrWhiteSpace(question)&&!String.IsNullOrWhiteSpace(endpoints)&&types.Length>0&&basis.Length>0;}
}
public sealed class DimensionChange {
    public string id {get;set;}
    public string utc {get;set;}
    public string decision {get;set;}
    public string baselineHash {get;set;}
    public int affectedRelations {get;set;}
    public DimensionDefinition before {get;set;}
    public DimensionDefinition after {get;set;}
}
public sealed class DimensionRegistry {
    public int schemaVersion {get;set;}
    public string policyVersion {get;set;}
    public string baselineHash {get;set;}
    public Dictionary<string,DimensionDefinition> dimensions {get;set;}
    public List<DimensionChange> history {get;set;}
}
public partial class Project {
    sealed class DefaultDefinitions {
        public string version {get;set;}
        public Dictionary<string,DimensionDefinition> dimensions {get;set;}
        public Dictionary<string,DimensionDefinition> previousDefaults {get;set;}
    }
    public const string DimensionFile="维度.json";
    public DimensionRegistry Registry {get;private set;}
    static bool SameContract(DimensionDefinition a,DimensionDefinition b){
        return a!=null&&b!=null&&a.question==b.question&&a.endpoints==b.endpoints&&a.exclude==b.exclude&&
            (a.types??new string[0]).SequenceEqual(b.types??new string[0])&&(a.basis??new string[0]).SequenceEqual(b.basis??new string[0]);
    }
    static bool CompatibleContract(string id,DimensionDefinition old,DimensionDefinition rule){return SameContract(old,rule);}
    static string TemplatePath{get{return Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"建模规范","拓扑语义.json");}}
    static DimensionRegistry Defaults(){
        var raw=File.ReadAllText(TemplatePath);var spec=Decode<DefaultDefinitions>(raw);
        var registry=new DimensionRegistry{schemaVersion=1,history=new List<DimensionChange>(),dimensions=spec.dimensions,
            policyVersion=spec.version,baselineHash=ContentHash(TemplatePath)};
        foreach(var pair in registry.dimensions)pair.Value.name=pair.Key;
        Validate(registry);return registry;
    }
    internal DimensionDefinition CurrentDefault(string id){
        DimensionDefinition d;return Defaults().dimensions.TryGetValue(id,out d)?d:null;
    }
    string dimensionText;
    static string[] Terms(string[] values){
        return (values??new string[0]).Where(x=>!String.IsNullOrWhiteSpace(x)).Select(x=>x.Trim()).Distinct().ToArray();
    }
    static DimensionDefinition Normalize(DimensionDefinition d){
        return new DimensionDefinition{name=(d.name??"").Trim(),question=(d.question??"").Trim(),
            endpoints=(d.endpoints??"").Trim(),types=Terms(d.types),basis=Terms(d.basis),exclude=(d.exclude??"").Trim()};
    }
    static void Validate(DimensionRegistry registry){
        Check(registry!=null&&registry.schemaVersion==1&&registry.dimensions!=null&&registry.dimensions.Count>0&&registry.history!=null,"图类型配置缺少必要内容，或采用了当前程序不支持的格式版本。请检查本次读取或填写的配置；来自其他程序版本的配置需使用兼容版本打开。");
        var names=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(var pair in registry.dimensions){
            Check(!String.IsNullOrWhiteSpace(pair.Key)&&pair.Value!=null&&!String.IsNullOrWhiteSpace(pair.Value.name)&&names.Add(pair.Value.name),"图类型的标识或名称未填写，或者有多个图类型使用了相同名称。请检查当前填写或读取的定义，补齐信息并区分重名项。");
            Check(pair.Value.types!=null&&pair.Value.basis!=null,"维度缺少关系类型或证据类型列表。");
        }
        Check(registry.history.All(h=>h!=null&&h.id!=null&&registry.dimensions.ContainsKey(h.id)&&h.after!=null),"维度历史记录无效。");
    }
    void LoadDimensions(){
        dimensionText=Read(Path.Combine(Root,DimensionFile));
        Registry=dimensionText==null?Defaults():Decode<DimensionRegistry>(dimensionText);
        Validate(Registry);
    }
    public string DimensionName(string id){return Dimension(id)?Registry.dimensions[id].name:id;}
    public void SetPreferredDimension(string objectId,string dimension){using(BeginEdit()){
        Check(Dimension(dimension),"工程中找不到图类型“"+dimension+"”。请刷新工程后重新选择。");
        var item=Items[objectId];
        var data=Decode<Dictionary<string,object>>(item.Original);
        data["preferredDimension"]=dimension;
        Write(Path.Combine(item.Dir,ObjectFile),Json(data),item.Original);
    }}
    public string SaveDimension(string id,DimensionDefinition input,string decision=null){using(BeginEdit()){
        var next=Decode<DimensionRegistry>(Json(Registry));
        var value=Normalize(input);DimensionDefinition previous=null;
        if(id==null)id="dim-"+Key();
        else Check(next.dimensions.TryGetValue(id,out previous),"工程中找不到图类型“"+id+"”。请刷新工程后重新选择。");
        next.dimensions[id]=value;Validate(next);
        if(previous!=null&&Json(previous)==Json(value))return id;
        var raw=dimensionText==null?Raw(Registry):Decode<Dictionary<string,object>>(dimensionText);
        if(String.IsNullOrWhiteSpace(next.baselineHash)){
            next.baselineHash=TextHash(dimensionText);raw["baselineHash"]=next.baselineHash;
        }
        var change=new DimensionChange{id=id,utc=DateTime.UtcNow.ToString("o",CultureInfo.InvariantCulture),before=previous,after=value,
            decision=decision??"人工编辑",baselineHash=decision==null?next.baselineHash:ContentHash(TemplatePath),
            affectedRelations=Links.edges.Count(e=>e.dimension==id)+(Links.layerSketches??new List<RefinementRow>()).Count(r=>r.dimension==id)};
        var definitions=(Dictionary<string,object>)raw["dimensions"];var def=DocumentMap(definitions,id);
        foreach(var field in Raw(value))def[field.Key]=field.Value;
        definitions[id]=def;Entries(raw,"history").Add(Raw(change));
        string serialized=Json(raw);next=Decode<DimensionRegistry>(serialized);Validate(next);
        Write(Path.Combine(Root,DimensionFile),serialized,dimensionText);
        Registry=next;dimensionText=serialized;return id;}
    }
}
}
