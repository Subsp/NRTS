using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;

namespace LayerDesk {
internal static class KnowledgeContract {
    static readonly Lazy<Map> Definition=new Lazy<Map>(()=>(Map)NativeFactJson.Read(File.ReadAllBytes(
        Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"智能体","knowledge-contract.json"))));
    internal static Map Contract {get{return Definition.Value;}}
    internal static string Fingerprint {get{return KnowledgeData.Hash(Contract);}}
    internal static Map Operations {get{return KnowledgeData.MapAt(Contract,"x-operations");}}
    internal static Map Operation(string operation){
        var spec=KnowledgeData.Get(Operations,operation) as Map;
        KnowledgeData.Require(spec!=null,"knowledge.operation_unknown","Unknown or unauthorized knowledge command.");
        return spec;
    }
    internal static void Input(Map request){
        Schema(request,KnowledgeData.MapAt(Contract,"$defs"),"Request");
        string operation=KnowledgeData.Text(request,"operation");
        var spec=Operation(operation);
        Schema(KnowledgeData.MapAt(request,"arguments"),KnowledgeData.MapAt(Contract,"$defs"),KnowledgeData.Text(spec,"input"));
    }
    internal static void Output(string operation,Map value){
        var spec=Operation(operation);
        Schema(value,KnowledgeData.MapAt(Contract,"$defs"),KnowledgeData.Text(spec,"output"));
    }
    static void Schema(object value,Map defs,string name){
        Verify(value,KnowledgeData.MapAt(defs,name),defs,name);
    }
    static void Verify(object value,Map rule,Map defs,string at){
        string reference=KnowledgeData.Text(rule,"$ref");
        if(reference.Length>0){
            Verify(value,KnowledgeData.MapAt(defs,reference.Substring("#/$defs/".Length)),defs,at);
            return;
        }
        var options=KnowledgeData.Maps(rule,"oneOf").ToArray();
        if(options.Length>0){
            int valid=0;
            foreach(var option in options){
                try{Verify(value,option,defs,at);valid++;}
                catch(KnowledgeError ex){if(ex.Code!="knowledge.schema")throw;}
            }
            KnowledgeData.Require(valid==1,"knowledge.schema","Invalid alternative: "+at,at);
            return;
        }
        string type=KnowledgeData.Text(rule,"type");
        var obj=value as Map;var text=value as string;
        var list=value as IEnumerable<object>;
        bool integer=value is int||value is long;
        bool correct=type.Length==0||type=="object"&&obj!=null||type=="array"&&list!=null||
            type=="string"&&text!=null||type=="integer"&&integer||type=="boolean"&&value is bool||type=="null"&&value==null;
        KnowledgeData.Require(correct,"knowledge.schema","Invalid type: "+at,at);
        var choices=KnowledgeData.Array(rule,"enum");
        if(choices.Count>0)KnowledgeData.Require(choices.Any(choice=>KnowledgeData.Json(choice)==KnowledgeData.Json(value)),
            "knowledge.schema","Unregistered value: "+at,at);
        if(text!=null){
            long min=KnowledgeData.Int(rule,"minLength"),max=KnowledgeData.Int(rule,"maxLength");
            KnowledgeData.Require((min<0||text.Trim().Length>=min)&&(max<0||text.Length<=max)
                &&(KnowledgeData.Text(rule,"format")!="sha256"||KnowledgeData.Digest(text)),"knowledge.schema","Invalid string: "+at,at);
        }
        if(integer){
            long n=Convert.ToInt64(value),min=KnowledgeData.Int(rule,"minimum"),max=KnowledgeData.Int(rule,"maximum");
            KnowledgeData.Require((min<0||n>=min)&&(max<0||n<=max),"knowledge.schema","Integer out of bounds: "+at,at);
        }
        if(obj!=null){
            var properties=KnowledgeData.MapAt(rule,"properties");
            string missing=KnowledgeData.Strings(rule,"required").FirstOrDefault(k=>!obj.ContainsKey(k));
            KnowledgeData.Require(missing==null,"knowledge.schema","Missing required field: "+at+"."+missing,at+"."+missing);
            foreach(var entry in obj){
                if(properties.ContainsKey(entry.Key))Verify(entry.Value,(Map)properties[entry.Key],defs,at+"."+entry.Key);
                else KnowledgeData.Require(!Object.Equals(KnowledgeData.Get(rule,"additionalProperties"),false),
                    "knowledge.schema","Unknown field: "+at+"."+entry.Key,at+"."+entry.Key);
            }
        }
        if(list!=null&&obj==null&&type=="array"){
            var values=list.ToArray();
            long min=KnowledgeData.Int(rule,"minItems"),max=KnowledgeData.Int(rule,"maxItems");
            KnowledgeData.Require((min<0||values.Length>=min)&&(max<0||values.Length<=max),"knowledge.schema","Array out of bounds: "+at,at);
            foreach(var item in values)Verify(item,KnowledgeData.MapAt(rule,"items"),defs,at+"[]");
            if(KnowledgeData.Flag(rule,"uniqueItems"))KnowledgeData.Require(values.Select(KnowledgeData.Json).Distinct().Count()==values.Length,
                "knowledge.schema","Duplicate array item: "+at);
        }
    }
    internal static void Record(string type,Map data){Schema(data,KnowledgeData.MapAt(Contract,"$defs"),type);}
    internal static void ValidateRule(object value,Map rule,string field){
        Verify(value,rule,KnowledgeData.MapAt(Contract,"$defs"),field);
    }
}
}
