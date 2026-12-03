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
    public DimensionDefinition before {get;set;}
    public DimensionDefinition after {get;set;}
}
public sealed class DimensionRegistry {
    public int schemaVersion {get;set;}
    public Dictionary<string,DimensionDefinition> dimensions {get;set;}
    public List<DimensionChange> history {get;set;}
}
public partial class Project {
    sealed class DefaultDefinitions {
        public Dictionary<string,DimensionDefinition> dimensions {get;set;}
        public Dictionary<string,DimensionDefinition> previousDefaults {get;set;}
    }
    public const string DimensionFile="维度.json";
    public DimensionRegistry Registry {get;private set;}
    static bool SameContract(DimensionDefinition a,DimensionDefinition b){
        return a!=null&&b!=null&&a.question==b.question&&a.endpoints==b.endpoints&&a.exclude==b.exclude&&
            (a.types??new string[0]).SequenceEqual(b.types??new string[0])&&(a.basis??new string[0]).SequenceEqual(b.basis??new string[0]);
    }
    static bool PriorElectrical(DimensionDefinition previous,DimensionDefinition current){
        if(current==null||!current.types.Contains("接口配接"))return false;
        var old=Normalize(current);old.types=old.types.Where(t=>t!="接口配接").ToArray();
        return SameContract(previous,old);
    }
    bool CompatibleContract(string id,DimensionDefinition old,DimensionDefinition rule){
        if(SameContract(old,rule))return true;
        if(id!=Electric||Registry.history.Any(h=>h.id==id)||!PriorElectrical(old,rule))return false;
        var path=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"建模规范","拓扑语义.json");
        return File.Exists(path)&&SameContract(rule,Decode<DefaultDefinitions>(File.ReadAllText(path)).dimensions[Electric]);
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
        Check(registry!=null&&registry.schemaVersion==1&&registry.dimensions!=null&&registry.dimensions.Count>0&&registry.history!=null,"维度文件格式或版本无效。");
        var names=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(var pair in registry.dimensions){
            Check(!String.IsNullOrWhiteSpace(pair.Key)&&pair.Value!=null&&!String.IsNullOrWhiteSpace(pair.Value.name)&&names.Add(pair.Value.name),"维度标识或名称为空，或存在重名维度。");
            Check(pair.Value.types!=null&&pair.Value.basis!=null,"维度缺少关系类型或证据类型列表。");
        }
        Check(registry.history.All(h=>h!=null&&h.id!=null&&registry.dimensions.ContainsKey(h.id)&&h.after!=null),"维度历史记录无效。");
    }
    void LoadDimensions(){
        dimensionText=Read(Path.Combine(Root,DimensionFile));
        var template=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"建模规范","拓扑语义.json");
        if(dimensionText!=null){
            Registry=Decode<DimensionRegistry>(dimensionText);Validate(Registry);
            if(!File.Exists(template))return;
            var defaults=Decode<DefaultDefinitions>(File.ReadAllText(template));
            if(!Registry.dimensions.ContainsKey("示意图")&&!Registry.dimensions.Values.Any(d=>Eq(d.name,"示意图"))&&defaults.dimensions.ContainsKey("示意图")){
                var overview=defaults.dimensions["示意图"];overview.name="示意图";Registry.dimensions.Add("示意图",overview);
            }
            foreach(var pair in defaults.previousDefaults??new Dictionary<string,DimensionDefinition>()){
                DimensionDefinition entry;
                if(!Registry.dimensions.TryGetValue(pair.Key,out entry)||Registry.history.Any(h=>h.id==pair.Key))continue;
                var old=pair.Value;
                if(!SameContract(old,entry)&&!(pair.Key==Electric&&PriorElectrical(entry,defaults.dimensions[pair.Key])))continue;
                var current=defaults.dimensions[pair.Key];current.name=entry.name;Registry.dimensions[pair.Key]=current;
            }
        }
        else{
            Registry=Decode<DimensionRegistry>(File.ReadAllText(template));
            Registry.schemaVersion=1;Registry.history=new List<DimensionChange>();
            foreach(var pair in Registry.dimensions)pair.Value.name=pair.Key;
        }
        Validate(Registry);
    }
    public string DimensionName(string id){return Dimension(id)?Registry.dimensions[id].name:id;}
    public void SetPreferredDimension(string objectId,string dimension){
        Check(Dimension(dimension),"该维度已不在工程中。");
        var item=Items[objectId];
        var data=Decode<Dictionary<string,object>>(item.Original);
        data["preferredDimension"]=dimension;
        Write(Path.Combine(item.Dir,ObjectFile),Json(data),item.Original);
    }
    public string SaveDimension(string id,DimensionDefinition input){
        var next=Decode<DimensionRegistry>(Json(Registry));
        var value=Normalize(input);DimensionDefinition previous=null;
        if(id==null)id="dim-"+Key();
        else Check(next.dimensions.TryGetValue(id,out previous),"该维度已不在工程中。");
        next.dimensions[id]=value;Validate(next);
        if(previous!=null&&Json(previous)==Json(value))return id;
        next.history.Add(new DimensionChange{id=id,utc=DateTime.UtcNow.ToString("o",CultureInfo.InvariantCulture),before=previous,after=value});
        string serialized=Json(next);
        Write(Path.Combine(Root,DimensionFile),serialized,dimensionText);
        Registry=next;dimensionText=serialized;return id;
    }
}
}
