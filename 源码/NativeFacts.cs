using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Map=System.Collections.Generic.Dictionary<string,object>;
using Member=LayerDesk.NativeFactSource.Member;
using Row=LayerDesk.NativeFactSource.Row;

namespace LayerDesk {
internal sealed class NativeFacts {
    internal const string Parser="easyeda-native-facts/1";
    readonly Map context,body;
    readonly string snapshot;
    readonly List<Map> entities=new List<Map>(),facts=new List<Map>(),issues=new List<Map>();
    static Map Obj(params object[] entries){return NativeFactSource.Obj(entries);}
    static string Str(Map row,string key){return NativeFactSource.Str(row,key);}
    static string Key(string kind,string id){return NativeFactSource.MemberKey(kind,id);}
    static bool OrdinalEquals(string a,string b){return String.Equals(a,b,StringComparison.Ordinal);}

    NativeFacts(string project,string document,byte[] bytes,NativeFactSource source){
        string digest=NativeFactJson.Hash(bytes);
        snapshot=NativeFactJson.Hash(new[]{project,document,digest});
        context=Obj("projectId",project,"documentId",document,"sha256",digest,"artifactSnapshotId",snapshot,"parserVersion",Parser);
        body=new Map(context);
        body["schemaVersion"]=1;body["format"]=source.Format;
        body["project"]=Obj("id",project);body["artifact"]=Obj("id",document,"manifest",source.Manifest);
        body["snapshot"]=Obj("id",snapshot,"sha256",digest);
    }
    string Entity(string kind,string[] key,Map origin,params object[] attributes){
        string id=NativeFactJson.Hash(new object[]{snapshot,kind,key});
        var entity=Obj(attributes);entity.Add("id",id);entity.Add("kind",kind);
        entity.Add("nativeKey",key);entity.Add("source",origin);
        entities.Add(entity);
        return id;
    }
    void Fact(string rule,string subject,string target,string member,IEnumerable<Map> origins){
        string id=NativeFactJson.Hash(new[]{snapshot,rule,subject,target});
        var row=new Map(context);
        foreach(var pair in Obj("factId",id,"predicate",rule,"subjectRef",subject,"objectRef",target,
            "nativeMemberRef",member,"sources",origins.ToArray(),"derivation","parsed","validationStatus","verified"))
            row.Add(pair.Key,pair.Value);
        facts.Add(row);
    }
    void Issue(string code,string member,object key,IEnumerable<Map> origins){
        string id=NativeFactJson.Hash(new[]{snapshot,code,member,key});
        issues.Add(Obj("issueId",id,"code",code,"memberRef",member,"recordKey",key,"sources",origins.ToArray()));
    }
    static Map[] Sorted(List<Map> rows,string key){
        if(rows.Select(r=>Str(r,key)).Distinct(StringComparer.Ordinal).Count()!=rows.Count)throw new InvalidDataException("Non-unique fact package.");
        return rows.OrderBy(r=>Str(r,key),StringComparer.Ordinal).ToArray();
    }
    internal Map Package(){
        var result=new Map(body);
        result["entities"]=Sorted(entities,"id");result["facts"]=Sorted(facts,"factId");result["issues"]=Sorted(issues,"issueId");
        result.Add("fingerprint",NativeFactJson.Hash(result));
        return result;
    }
    static ILookup<string,Row> Attributes(Member member,string name){
        return member.Active("ATTR").Where(r=>Str(r.Fields,"parentId").Length!=0&&Str(r.Fields,"key")==name&&Str(r.Fields,"value").Length!=0)
            .ToLookup(r=>Str(r.Fields,"parentId"),StringComparer.Ordinal);
    }
    static Map AttributeLocation(Row r){return r.Location(r.Select("parentId","key","value"));}
    static Map[] Revisions(Member member){
        if(member.Kind!="SCH_PAGE")return new Map[0];
        var titles=Attributes(member,"@Page Name");
        return Attributes(member,"Version").Where(g=>titles.Contains(g.Key)).SelectMany(g=>g.Select(AttributeLocation)).ToArray();
    }
    Dictionary<string,string> EmitMembers(NativeFactSource source){
        var refs=new Dictionary<string,string>(StringComparer.Ordinal);
        var active=source.Order.Where(m=>NativeFactSource.Types.Contains(m.Kind)&&source.Active(m)).ToArray();
        foreach(var m in active){
            Map origin=m.Header.Location();
            var titles=m.Header.Line.HasValue?m.Active("META").Where(r=>r.Fields.ContainsKey("title")).Select(r=>r.Location(r.Select("title"))).ToArray():new[]{origin};
            string id=Entity(m.Kind=="BOARD"?"Board":"NativeDesignMember",new[]{m.Kind,m.Id},origin,
                "nativeKind",m.Kind,"title",m.Title,"titleSources",titles,"editVersions",m.Versions.ToArray(),"declaredRevisions",Revisions(m));
            refs.Add(m.Key,id);
            Fact("memberBelongsToArtifactSnapshot",id,snapshot,id,new[]{origin});
        }
        foreach(var m in active.Where(m=>NativeFactSource.ParentKinds.ContainsKey(m.Kind))){
            string id=refs[m.Key];
            var parents=m.Parents.Select(p=>p.Key).Distinct(StringComparer.Ordinal).ToArray();
            var locations=m.Parents.Select(p=>p.Row.Location(p.Row.Select("schematic","board","uuid","pcb"))).ToArray();
            if(m.MetaTies.Count>0||parents.Length>1)Issue("native.parent_ambiguous",id,m.Id,locations);
            else if(parents.Length==1&&refs.ContainsKey(parents[0]))Fact("nativeMemberParent",id,refs[parents[0]],id,locations);
            else Issue("native.parent_unresolved",id,m.Id,locations.Length>0?locations:new[]{m.Header.Location()});
        }
        return refs;
    }
    Dictionary<string,Tuple<string,Row>> EmitComponents(Member member,string memberRef){
        var result=new Dictionary<string,Tuple<string,Row>>(StringComparer.Ordinal);
        var designators=Attributes(member,"Designator");
        foreach(var group in member.Active("COMPONENT").GroupBy(r=>r.Id,StringComparer.Ordinal)){
            var row=group.First();string key=group.Key;
            if(key.Length==0||group.Count()!=1){
                Issue("native.component_identity_ambiguous",memberRef,key,group.Select(r=>r.Location(Obj())));continue;
            }
            var labels=designators[key].Select(r=>Str(r.Fields,"value")).Distinct(StringComparer.Ordinal).ToArray();
            var attested=designators[key].Select(AttributeLocation).ToArray();
            if(labels.Length>1)Issue("native.designator_ambiguous",memberRef,key,attested);
            Map origin=row.Location(row.Select("partId"));
            string id=Entity("Component",new[]{member.Kind,member.Id,key},origin,"nativeMemberRef",memberRef,
                "designator",labels.Length==1?labels[0]:"","designatorSources",attested);
            Fact("componentBelongsToDesignMember",id,memberRef,memberRef,new[]{origin});
            result.Add(key,Tuple.Create(id,row));
        }
        return result;
    }
    static string[] NativeKey(string id,string kind,int length){
        if(!id.StartsWith("[",StringComparison.Ordinal))return null;
        List<object> parts;
        try{parts=NativeFactJson.Read(id) as List<object>;}
        catch(System.Xml.XmlException){return null;}
        if(parts==null||parts.Count!=length||!Object.Equals(parts[0],kind)||parts.Any(p=>!(p is string)))return null;
        return parts.Skip(1).Cast<string>().ToArray();
    }
    void AssignNet(string member,string[] key,string pad,string name,Dictionary<string,string> nets,Map[] sources){
        string net;
        if(nets.TryGetValue(name,out net))Fact("padOnNet",pad,net,member,sources);
        else if(name.Length>0)Issue("native.pad_net_unresolved",member,key,sources);
    }
    void EmitPcb(NativeFactSource source,Member member,string memberRef,Dictionary<string,Tuple<string,Row>> components){
        var nets=new Dictionary<string,string>(StringComparer.Ordinal);
        var nativeNets=member.Active("NET").Select(r=>new{row=r,key=NativeKey(r.Id,"NET",2)});
        foreach(var group in nativeNets.Where(x=>x.key!=null&&x.key[0].Length>0).GroupBy(x=>x.key[0],StringComparer.Ordinal)){
            var sources=group.Select(x=>x.row.Location(Obj())).ToArray();
            if(sources.Length!=1){Issue("native.net_ambiguous",memberRef,group.Key,sources);continue;}
            nets.Add(group.Key,Entity("Net",new[]{member.Id,group.Key},sources[0],"nativeMemberRef",memberRef,"name",group.Key));
        }
        var nativePads=member.Active("PAD_NET").Select(r=>new{row=r,key=NativeKey(r.Id,"PAD_NET",4)}).ToArray();
        foreach(var bad in nativePads.Where(x=>x.key==null||x.key[0].Length==0||x.key[2].Length==0))
            Issue("native.pad_key_unresolved",memberRef,new object[]{bad.row.Archive,bad.row.Line},new[]{bad.row.Location(bad.row.Select("padNet"))});
        var packagePins=new PcbPinMappings(this,source,member,memberRef,components);
        foreach(var group in nativePads.Where(x=>x.key!=null&&x.key[0].Length>0&&x.key[2].Length>0).GroupBy(x=>new{placement=x.key[0],pad=x.key[2]})){
            string placement=group.First().key[0],pad=group.First().key[2];
            var sources=group.Select(x=>x.row.Location(x.row.Select("padNet"))).ToArray();
            var key=new[]{member.Id,placement,pad};
            var labels=group.Select(x=>x.key[1]).Distinct(StringComparer.Ordinal).ToArray();
            string id=Entity("Pad",key,sources[0],"nativeMemberRef",memberRef,"terminalLabel",labels.Length==1?labels[0]:"");
            Tuple<string,Row> component;
            if(components.TryGetValue(placement,out component))Fact("componentOwnsPad",component.Item1,id,memberRef,sources);
            else Issue("native.pad_owner_unresolved",memberRef,key,sources);
            var assignments=group.Select(x=>Str(x.row.Fields,"padNet")).Distinct(StringComparer.Ordinal).ToArray();
            if(assignments.Length!=1||labels.Length!=1)Issue("native.pad_assignment_ambiguous",memberRef,key,sources);
            else{
                AssignNet(memberRef,key,id,assignments[0],nets,sources);
                if(component!=null)packagePins.Add(placement,pad,labels[0],id,sources);
            }
        }
        foreach(var group in member.Active("PAD").Where(r=>r.Id.Length>0).GroupBy(r=>r.Id,StringComparer.Ordinal)){
            var row=group.First();
            var key=new[]{member.Id,"",row.Id};
            var sources=group.Select(r=>r.Location(r.Select("num","netName"))).ToArray();
            if(sources.Length!=1){Issue("native.pad_assignment_ambiguous",memberRef,key,sources);continue;}
            string id=Entity("Pad",key,sources[0],"nativeMemberRef",memberRef,"terminalLabel",Str(row.Fields,"num"));
            AssignNet(memberRef,key,id,Str(row.Fields,"netName"),nets,sources);
        }
    }
    sealed class PcbPinMappings {
        sealed class Package {
            internal string Symbol;
            internal ILookup<string,Tuple<Row,Row>> Pins;
            internal Dictionary<string,Row> Pads;
            internal Map[] Sources;
        }
        readonly NativeFacts owner;
        readonly NativeFactSource source;
        readonly Member member;
        readonly string memberRef;
        readonly Dictionary<string,Tuple<string,Row>> components;
        readonly ILookup<string,Row> devices,footprints;
        readonly Dictionary<string,Package> packages=new Dictionary<string,Package>(StringComparer.Ordinal);
        readonly Dictionary<Tuple<string,string>,string> emitted=new Dictionary<Tuple<string,string>,string>();

        internal PcbPinMappings(NativeFacts owner,NativeFactSource source,Member member,string memberRef,Dictionary<string,Tuple<string,Row>> components){
            this.owner=owner;this.source=source;this.member=member;this.memberRef=memberRef;this.components=components;
            devices=Attributes(member,"Device");footprints=Attributes(member,"Footprint");
        }
        Package Find(string placement){
            var deviceRefs=devices[placement].ToArray();var footRefs=footprints[placement].ToArray();
            if(deviceRefs.Length!=1||footRefs.Length!=1)return null;
            Member device,foot,symbol;
            if(!source.Members.TryGetValue(Key("DEVICE",Str(deviceRefs[0].Fields,"value")),out device)||device.Deleted||
               !source.Members.TryGetValue(Key("FOOTPRINT",Str(footRefs[0].Fields,"value")),out foot)||foot.Deleted)return null;
            var metas=device.Active("META").ToArray();
            if(metas.Length!=1||Str(metas[0].Fields,"Footprint")!=foot.Id||
               !source.Members.TryGetValue(Key("SYMBOL",Str(metas[0].Fields,"Symbol")),out symbol)||symbol.Deleted)return null;
            var numbers=Attributes(symbol,"Pin Number");
            var pins=new List<Tuple<Row,Row>>();
            foreach(var pin in symbol.Active("PIN")){
                string part=Str(pin.Fields,"partId");
                var rows=numbers[pin.Id].Where(r=>part.Length>0&&Str(r.Fields,"partId")==part).ToArray();
                if(rows.Length==1)pins.Add(Tuple.Create(pin,rows[0]));
            }
            return new Package{Symbol=symbol.Id,Pins=pins.ToLookup(p=>Str(p.Item2.Fields,"value"),StringComparer.Ordinal),
                Pads=foot.Active("PAD").Where(r=>r.Id.Length>0).ToDictionary(r=>r.Id,StringComparer.Ordinal),
                Sources=new[]{AttributeLocation(deviceRefs[0]),AttributeLocation(footRefs[0]),
                    metas[0].Location(Obj("attributes",metas[0].Select("Symbol","Footprint")))}};
        }
        internal void Add(string placement,string padId,string label,string pad,Map[] origins){
            Package package;
            if(!packages.TryGetValue(placement,out package)){
                package=Find(placement);packages.Add(placement,package);
            }
            Row physical;
            if(package==null||label.Length==0||!package.Pads.TryGetValue(padId,out physical)||Str(physical.Fields,"num")!=label)return;
            var matches=package.Pins[label].ToArray();
            if(matches.Length!=1)return;
            var logical=matches[0].Item1;var number=matches[0].Item2;
            var key=Tuple.Create(placement,logical.Id);
            var location=logical.Location(logical.Select("partId"));
            var logicalOrigins=package.Sources.Concat(new[]{location,number.Location(number.Select("parentId","key","value","partId"))});
            string pin;
            if(!emitted.TryGetValue(key,out pin)){
                pin=owner.Entity("Pin",new[]{member.Id,placement,package.Symbol,logical.Id},location,
                    "nativeMemberRef",memberRef,"number",label);
                emitted.Add(key,pin);
                owner.Fact("componentHasPin",components[placement].Item1,pin,memberRef,logicalOrigins);
            }
            owner.Fact("mapsPinToPad",pin,pad,memberRef,logicalOrigins.Concat(new[]{physical.Location(physical.Select("num"))}).Concat(origins));
        }
    }
    void EmitPins(NativeFactSource source,Member member,string memberRef,Dictionary<string,Tuple<string,Row>> components){
        var symbols=Attributes(member,"Symbol");
        foreach(var entry in components){
            var record=entry.Value.Item2;
            string part=Str(record.Fields,"partId");
            var links=symbols[entry.Key].ToArray();
            var ids=links.Select(l=>Str(l.Fields,"value")).Distinct(StringComparer.Ordinal).ToArray();
            if(part.Length==0||ids.Length!=1)continue;
            Member symbol;
            if(!source.Members.TryGetValue(Key("SYMBOL",ids[0]),out symbol)||symbol.Deleted)continue;
            var numbers=Attributes(symbol,"Pin Number");
            foreach(var pin in symbol.Active("PIN").Where(r=>r.Id.Length>0&&Str(r.Fields,"partId")==part)){
                var numberRecords=numbers[pin.Id].Where(r=>Str(r.Fields,"partId")==part).ToArray();
                var values=numberRecords.Select(r=>Str(r.Fields,"value")).Distinct(StringComparer.Ordinal).ToArray();
                if(values.Length>1){
                    Issue("native.pin_number_ambiguous",memberRef,new[]{entry.Key,pin.Id},new[]{pin.Location()});continue;
                }
                Map location=pin.Location(pin.Select("partId"));
                string id=Entity("Pin",new[]{member.Id,entry.Key,symbol.Id,pin.Id},location,"nativeMemberRef",memberRef,
                    "number",values.Length==1?values[0]:"");
                var origins=new[]{record.Location(record.Select("partId"))}.Concat(links.Select(AttributeLocation))
                    .Concat(new[]{location}).Concat(numberRecords.Select(r=>r.Location(r.Select("parentId","key","value","partId"))));
                Fact("componentHasPin",entry.Value.Item1,id,memberRef,origins);
            }
        }
    }
    internal static NativeFacts Parse(string file,string project,string document){
        if(String.IsNullOrWhiteSpace(project)||String.IsNullOrWhiteSpace(document))throw new InvalidDataException("Missing project/document identity.");
        string extension=Path.GetExtension(file).ToLowerInvariant();
        if((extension!=".epro"&&extension!=".epro2")||new FileInfo(file).Length>NativeFactSource.Budget)
            throw new InvalidDataException("Expected a native archive within the read budget.");
        var raw=File.ReadAllBytes(file);
        if(raw.Length>NativeFactSource.Budget)throw new InvalidDataException("Native archive exceeds read budget.");
        var source=NativeFactSource.Read(raw);
        var package=new NativeFacts(project,document,raw,source);
        var refs=package.EmitMembers(source);
        foreach(var member in source.Order.Where(m=>refs.ContainsKey(m.Key)&&(m.Kind=="PCB"||m.Kind=="SCH_PAGE"))){
            string id=refs[member.Key];
            var components=package.EmitComponents(member,id);
            if(member.Kind=="PCB")package.EmitPcb(source,member,id,components);
            else package.EmitPins(source,member,id,components);
        }
        return package;
    }
    Map SameNet(string left,string right){
        if(OrdinalEquals(left,right))return null;
        var pads=new[]{left,right}.Select(id=>entities.SingleOrDefault(e=>Str(e,"id")==id&&Str(e,"kind")=="Pad")).ToArray();
        if(pads.Any(p=>p==null)||Str(pads[0],"nativeMemberRef")!=Str(pads[1],"nativeMemberRef"))return null;
        string member=Str(pads[0],"nativeMemberRef");
        var assignments=new[]{left,right}.Select(id=>facts.Where(f=>Str(f,"subjectRef")==id&&Str(f,"nativeMemberRef")==member
            &&Str(f,"predicate")=="padOnNet"&&Str(f,"validationStatus")=="verified").ToArray()).ToArray();
        if(assignments.Any(a=>a.Length!=1)||Str(assignments[0][0],"objectRef")!=Str(assignments[1][0],"objectRef"))return null;
        return Obj("predicate","sameNet","nativeMemberRef",member,"netRef",Str(assignments[0][0],"objectRef"),
            "derivation","derived","factRefs",assignments.Select(a=>Str(a[0],"factId")).ToArray());
    }
    internal static void Command(string[] args){
        bool export=args[0]=="--native-facts-export", verify=args[0]=="--native-facts-verify", query=args[0]=="--native-facts-same-net";
        if(!(export&&args.Length==5||verify&&args.Length==6||query&&args.Length==7)){
            Environment.ExitCode=2;return;
        }
        string output=args[args.Length-1];string encoded;
        ManagedProject.RequireUnmanagedDestination(output);
        try{
            var facts=Parse(args[1],args[2],args[3]);
            if(query)encoded=NativeFactJson.Encode(Obj("ok",true,"result",facts.SameNet(args[4],args[5])));
            else{
                var package=facts.Package();
                encoded=NativeFactJson.Encode(package);
                if(verify){
                    using(var input=new StreamReader(args[4],new UTF8Encoding(false,true))){
                        if(encoded!=input.ReadLine()||input.ReadLine()!=null)throw new InvalidDataException("Fact package differs from the original source or identity.");
                    }
                    encoded=NativeFactJson.Encode(Obj("ok",true,"fingerprint",package["fingerprint"]));
                }
            }
        }catch(Exception ex){
            Environment.ExitCode=1;encoded=NativeFactJson.Encode(Obj("ok",false,"message",ex.GetBaseException().Message));
        }
        using(var file=new FileStream(output,FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var writer=new StreamWriter(file,Encoding.ASCII)){writer.NewLine="\n";writer.WriteLine(encoded);}
    }
}
}
