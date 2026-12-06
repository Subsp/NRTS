using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Map=System.Collections.Generic.Dictionary<string,object>;

namespace LayerDesk {
// Independent native archive reader. It never invokes the Python parser.
internal sealed class NativeFactSource {
    internal const int Budget=768*1024*1024;
    internal static readonly StringComparer Ordinal=StringComparer.Ordinal;
    static readonly IComparer<string> ScalarOrder=Comparer<string>.Create(CompareScalars);
    internal static readonly Regex MemberId=new Regex(@"\A(?:[0-9a-fA-F]{16}|[0-9a-fA-F]{32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})\z");
    internal static readonly HashSet<string> Types=new HashSet<string>{"BOARD","SCH","SCH_PAGE","PCB"};
    static readonly Dictionary<string,string[]> Libraries=new Dictionary<string,string[]>{
        {"SYMBOL",new[]{"ATTR","PIN","DELETE_DOC"}},{"DEVICE",new[]{"META","DELETE_DOC"}},{"FOOTPRINT",new[]{"PAD","DELETE_DOC"}}
    };
    internal static readonly Dictionary<string,string> ParentKinds=new Dictionary<string,string>{{"SCH","BOARD"},{"SCH_PAGE","SCH"},{"PCB","BOARD"}};
    static readonly Dictionary<string,string> Fields=new Dictionary<string,string>{
        {"META","title board schematic source zIndex"},{"COMPONENT","partId x y rotation angle attrs"},{"ATTR","parentId key value partId"},
        {"WIRE","locked"},{"LINE","lineGroup startX startY endX endY"},{"TEXT","value x y"},{"NET","differentialName"},
        {"PAD_NET","padNet"},{"PAD","num netName"},{"STRING","value text"},{"DELETE_DOC","isDelete"},{"PIN","partId"}
    };
    static readonly UTF8Encoding Utf8=new UTF8Encoding(false,true);
    // Match the existing text projection for Unicode archive names and client IDs.
    static int CompareScalars(string left,string right){
        int a=0,b=0;
        while(a<left.Length&&b<right.Length){
            int x=Char.IsSurrogatePair(left,a)?Char.ConvertToUtf32(left,a):left[a];
            int y=Char.IsSurrogatePair(right,b)?Char.ConvertToUtf32(right,b):right[b];
            if(x!=y)return x.CompareTo(y);
            a+=x>0xffff?2:1;b+=y>0xffff?2:1;
        }
        return (left.Length-a).CompareTo(right.Length-b);
    }
    internal static Map Obj(params object[] entries){
        var result=new Map(Ordinal);
        for(int n=0;n<entries.Length;n+=2)result.Add((string)entries[n],entries[n+1]);
        return result;
    }
    internal static object Val(Map obj,string key){object value;return obj!=null&&obj.TryGetValue(key,out value)?value:null;}
    internal static string Str(object value){return value as string??"";}
    internal static string Str(Map obj,string key){return Str(Val(obj,key));}
    static object At(List<object> row,int index){return index<row.Count?row[index]:null;}
    static string Number(object value){return value is long?Convert.ToString(value,CultureInfo.InvariantCulture):Str(value);}
    static string Pointer(string name){return name.Replace("~","~0").Replace("/","~1");}
    static bool Present(object value){return value!=null&&!Object.Equals(value,"")&&(!(value is Map)||((Map)value).Count>0);}
    internal static string MemberKey(string kind,string id){return kind+"\n"+id;}

    internal sealed class Row {
        internal string Kind,Id,Archive,Client;
        internal long Ticket;
        internal bool HasTicket;
        internal int? Line,Normalized;
        internal Map Fields;
        internal Map Select(params string[] keys){
            if(Fields==null)return Obj();
            return keys.Where(Fields.ContainsKey).Distinct().ToDictionary(k=>k,k=>Fields[k],Ordinal);
        }
        internal Map Location(Map fields=null){
            var value=Obj("archiveMember",Archive,"recordId",Id,"recordLine",Line,"rawFields",fields??Fields);
            if(HasTicket)value.Add("editTicket",Ticket);
            if(Normalized.HasValue){value["normalizedLineStart"]=Normalized;value["normalizedLineEnd"]=Normalized;}
            return value;
        }
    }
    internal sealed class Parent {
        internal string Kind,Id;
        internal Row Row;
        internal string Key {get{return MemberKey(Kind,Id);}}
    }
    internal sealed class Member {
        internal string Kind,Id,Title="";
        internal Row Header;
        internal bool Deleted;
        internal readonly SortedSet<string> Versions=new SortedSet<string>(ScalarOrder);
        internal readonly List<Row> Rows=new List<Row>();
        internal readonly Dictionary<string,int> Positions=new Dictionary<string,int>(Ordinal);
        internal readonly Dictionary<string,List<Row>> MetaTies=new Dictionary<string,List<Row>>(Ordinal);
        internal readonly List<Parent> Parents=new List<Parent>();
        internal string Key {get{return MemberKey(Kind,Id);}}
        internal IEnumerable<Row> Active(string kind){return Rows.Where(r=>r.Kind==kind&&r.Fields!=null);}
        internal string SingleParent(bool projection){
            if(Parents.Count==0||MetaTies.Count>0)return null;
            var first=Parents[0];
            if(first.Id.Length==0||Parents.Any(p=>p.Key!=first.Key))return null;
            if(projection&&Parents.Count>1){
                var projected=FieldsForMeta(first.Row);
                if(Parents.Skip(1).Any(p=>FieldsForMeta(p.Row)!=projected))return null;
            }
            return first.Key;
        }
    }
    static string FieldsForMeta(Row row){return NativeFactJson.Encode(row.Select(Fields["META"].Split(' ')));}
    internal readonly Dictionary<string,Member> Members=new Dictionary<string,Member>(Ordinal);
    internal readonly List<Member> Order=new List<Member>();
    internal string Manifest,Format;

    internal static NativeFactSource Read(byte[] bytes){
        var result=new NativeFactSource();
        using(var stream=new MemoryStream(bytes,false))
        using(var zip=new ZipArchive(stream,ZipArchiveMode.Read)){
            bool modern=zip.GetEntry("project2.json")!=null;
            result.Manifest=modern?"project2.json":"project.json";
            result.Format=modern?"epro2":"epro";
            var rows=zip.Entries.Where(z=>modern?Ends(z.FullName,".epru"):Ends(z.FullName,".epcb")||Ends(z.FullName,".esch"))
                .OrderBy(e=>e.FullName,ScalarOrder).ToArray();
            var entries=zip.Entries.Where(z=>z.FullName==result.Manifest).ToArray();
            if(entries.Length!=1||rows.Length==0||rows.Select(e=>e.FullName).Distinct(Ordinal).Count()!=rows.Length)
                throw new InvalidDataException("Missing or duplicate native archive member.");
            if(rows.Sum(z=>z.Length)+entries[0].Length>Budget)throw new InvalidDataException("Expanded native archive exceeds read budget.");
            Map manifest;
            using(var reader=new StreamReader(entries[0].Open(),Utf8))manifest=(Map)NativeFactJson.Read(reader.ReadToEnd());
            if(modern)result.ReadModern(rows);else result.ReadLegacy(rows,manifest);
        }
        return result;
    }
    static bool Ends(string value,string extension){return value.EndsWith(extension,StringComparison.OrdinalIgnoreCase);}
    Member Add(string kind,string id,Row heading){
        var member=new Member{Kind=kind,Id=id,Header=heading};
        Members.Add(member.Key,member);Order.Add(member);
        return member;
    }
    internal bool Active(Member member,bool projection=false){
        if(member.Deleted)return false;
        string parent=member.SingleParent(projection);
        Member linked;
        while(parent!=null&&Members.TryGetValue(parent,out linked)){
            if(linked.Deleted)return false;
            parent=linked.SingleParent(projection);
        }
        return true;
    }
    void ReadModern(IEnumerable<ZipArchiveEntry> entries){
        foreach(var entry in entries){
            Member current=null;string client="";
            using(var input=new StreamReader(entry.Open(),Utf8)){
                int number=0;
                for(string line;(line=input.ReadLine())!=null;){
                    number++;
                    if(String.IsNullOrWhiteSpace(line))continue;
                    int sep=line.IndexOf("||",StringComparison.Ordinal);
                    if(sep<0)throw new InvalidDataException("Invalid native record.");
                    var header=(Map)NativeFactJson.Read(line.Substring(0,sep));
                    string kind=(string)header["type"];
                    string raw=line.Substring(sep+2);
                    if(raw.EndsWith("|",StringComparison.Ordinal))raw=raw.Substring(0,raw.Length-1);
                    if(kind=="DOCHEAD"){
                        var doc=(Map)NativeFactJson.Read(raw);
                        var type=Val(doc,"docType") as string;var uid=Val(doc,"uuid") as string;
                        if(type==null||uid==null)throw new InvalidDataException("Missing native document type or ID.");
                        client=Str(doc,"client");current=null;
                        if(Types.Contains(type)||Libraries.ContainsKey(type)){
                            if(uid.Length==0||(Types.Contains(type)&&!MemberId.IsMatch(uid)))throw new InvalidDataException("Invalid native design member ID.");
                            object ticket=Val(header,"ticket");
                            if(ticket!=null&&(!(ticket is long)||(long)ticket<0))throw new InvalidDataException("Invalid edit ticket.");
                            if(!Members.TryGetValue(MemberKey(type,uid),out current))current=Add(type,uid,
                                new Row{Kind=kind,Id=kind,Archive=entry.FullName,Line=number,Fields=Obj("docType",type,"uuid",uid),
                                    HasTicket=ticket!=null,Ticket=ticket==null?0:(long)ticket});
                            string version=Str(doc,"version");
                            if(version.Length>0)current.Versions.Add(version);
                        }
                        continue;
                    }
                    if(current==null||!Fields.ContainsKey(kind))continue;
                    string[] allowed;
                    if(Libraries.TryGetValue(current.Kind,out allowed)?!allowed.Contains(kind):
                        kind=="PIN"||kind=="LINE"&&current.Kind!="SCH_PAGE")continue;
                    RecordModern(current,entry.FullName,number,client,kind,header,raw);
                }
            }
        }
        foreach(var member in Order){
            var metas=member.Active("META").Concat(member.MetaTies.Values.SelectMany(x=>x)).ToArray();
            var titles=metas.Select(r=>Str(r.Fields,"title")).Distinct(Ordinal).ToArray();
            member.Title=titles.Length==1?titles[0]:"";
            member.Deleted=member.Active("DELETE_DOC").Any(r=>Object.Equals(Val(r.Fields,"isDelete"),true));
            string parent;
            if(ParentKinds.TryGetValue(member.Kind,out parent)){
                string attr=parent=="SCH"?"schematic":"board";
                foreach(var meta in metas)member.Parents.Add(new Parent{Kind=parent,Id=Str(meta.Fields,attr),Row=meta});
            }
        }
        if(Order.Any(m=>m.MetaTies.Count>0))return; // No compatible line projection exists.
        int normalized=1;
        foreach(var member in Order.Where(m=>Types.Contains(m.Kind)&&Active(m,true))){
            member.Header.Normalized=++normalized;
            foreach(var item in member.Rows.Where(r=>r.Kind!="DELETE_DOC"&&r.Fields!=null))item.Normalized=++normalized;
        }
    }
    static void RecordModern(Member member,string archive,int line,string client,string kind,Map header,string raw){
        object key=header.ContainsKey("id")?header["id"]:"";
        object rank=header.ContainsKey("ticket")?header["ticket"]:0L;
        if(!(key is string)||!(rank is long)||(long)rank<0)throw new InvalidDataException("Invalid native record ID or edit ticket.");
        string id=(string)key;long ticket=(long)rank;
        string slot=MemberKey(kind,id);
        int index;
        bool exists=member.Positions.TryGetValue(slot,out index);
        var previous=exists?member.Rows[index]:null;
        if(exists&&(ticket<previous.Ticket||ticket==previous.Ticket&&CompareScalars(client,previous.Client)>0))return;
        object data=String.IsNullOrWhiteSpace(raw)?null:NativeFactJson.Read(raw);
        Map fields=null;
        if(data!=null&&!Object.Equals(data,"")){
            var obj=(Map)data;
            fields=Fields[kind].Split(' ').Where(k=>Present(Val(obj,k))).ToDictionary(k=>k,k=>obj[k],Ordinal);
            var attributes=Val(obj,"attributes") as Map;
            if(kind=="META"&&attributes!=null)
                foreach(string k in new[]{"Symbol","Footprint"})
                    if(Str(attributes,k).Length>0)fields[k]=attributes[k];
        }
        var row=new Row{Kind=kind,Id=id,Archive=archive,Line=line,Fields=fields,Ticket=ticket,HasTicket=header.ContainsKey("ticket"),Client=client};
        if(exists&&ticket==previous.Ticket&&client==previous.Client&&NativeFactJson.Encode(fields)!=NativeFactJson.Encode(previous.Fields)){
            if(kind!="META"||!ParentKinds.ContainsKey(member.Kind))throw new InvalidDataException("Conflicting native record.");
            List<Row> ties;
            if(!member.MetaTies.TryGetValue(slot,out ties)){ties=new List<Row>();member.MetaTies.Add(slot,ties);}
            if(!ties.Any(r=>NativeFactJson.Encode(r.Fields)==NativeFactJson.Encode(fields)))ties.Add(row);
            return;
        }
        if(!exists||ticket!=previous.Ticket||client!=previous.Client)member.MetaTies.Remove(slot);
        if(exists)member.Rows[index]=row;
        else{member.Positions.Add(slot,member.Rows.Count);member.Rows.Add(row);}
    }
    Member AddLegacy(string kind,string id,string title,string path,Map fields,string version,int? line){
        if(id.Length==0||kind!="BOARD"&&!MemberId.IsMatch(id))throw new InvalidDataException("Invalid legacy design member ID.");
        var result=Add(kind,id,new Row{Kind="MANIFEST",Id=path,Archive=Manifest,Fields=fields,Normalized=line});
        result.Title=title;
        if(version.Length>0)result.Versions.Add(version);
        return result;
    }
    static IEnumerable<KeyValuePair<string,object>> Group(Map manifest,string name){
        var node=Val(manifest,name);
        if(node==null)return Enumerable.Empty<KeyValuePair<string,object>>();
        var values=(NativeFactJson.SourceObject)node;
        return values.SourceOrder.Select(key=>new KeyValuePair<string,object>(key,values[key]));
    }
    void ReadLegacy(ZipArchiveEntry[] entries,Map manifest){
        var paths=new Dictionary<string,Member>(Ordinal);
        var ownership=new List<Tuple<string,string,Parent>>();
        int line=1;
        foreach(var pair in Group(manifest,"boards")){
            string path="/boards/"+Pointer(pair.Key);
            AddLegacy("BOARD",pair.Key,pair.Key,path,Obj("name",pair.Key),"",++line);
            var board=pair.Value as Map;
            if(board==null)continue;
            foreach(string field in new[]{"schematic","pcb"}){
                string id=Str(board,field);
                if(id.Length==0)continue;
                var row=new Row{Kind="MANIFEST",Id=path+"/"+field,Archive=Manifest,Fields=Obj(field,id,"board",pair.Key)};
                ownership.Add(Tuple.Create(field=="pcb"?"PCB":"SCH",id,new Parent{Kind="BOARD",Id=pair.Key,Row=row}));
            }
        }
        foreach(var pair in Group(manifest,"schematics")){
            var sch=(Map)pair.Value;string id=pair.Key,path="/schematics/"+Pointer(id);
            AddLegacy("SCH",id,Str(sch,"name"),path,Obj("id",id,"name",Str(sch,"name")),Str(sch,"version"),null);
            int i=-1;
            foreach(Map sheet in (List<object>)(Val(sch,"sheets")??new List<object>())){
                i++;line++;
                if(Val(sheet,"uuid")==null)continue;
                string uid=(string)sheet["uuid"],loc=path+"/sheets/"+i,number=Number(Val(sheet,"id"));
                var page=AddLegacy("SCH_PAGE",uid,Str(sheet,"name"),loc,Obj("uuid",uid,"id",number,"name",Str(sheet,"name")),Str(sheet,"version"),line);
                var record=new Row{Kind="MANIFEST",Archive=Manifest,Id=loc,Fields=Obj("schematic",id,"uuid",uid),Normalized=line};
                page.Parents.Add(new Parent{Kind="SCH",Id=id,Row=record});
                if(number.Length>0&&!number.Contains("/"))paths.Add("SHEET/"+id+"/"+number+".esch",page);
            }
        }
        foreach(var pair in Group(manifest,"pcbs")){
            string id=pair.Key,title=pair.Value is Map?Str((Map)pair.Value,"title"):Str(pair.Value);
            var pcb=AddLegacy("PCB",id,title,"/pcbs/"+Pointer(id),Obj("id",id,"title",title),"",++line);
            paths.Add("PCB/"+id+".epcb",pcb);
        }
        foreach(var item in ownership){
            Member target;
            if(Members.TryGetValue(MemberKey(item.Item1,item.Item2),out target))target.Parents.Add(item.Item3);
        }
        foreach(var entry in entries){
            line++;
            Member member;paths.TryGetValue(entry.FullName,out member);
            using(var input=new StreamReader(entry.Open(),Utf8)){
                int at=0;
                for(string raw;(raw=input.ReadLine())!=null;){
                    at++;
                    if(String.IsNullOrWhiteSpace(raw))continue;
                    var record=(List<object>)NativeFactJson.Read(raw);
                    string kind=(string)record[0];
                    if(!Fields.ContainsKey(kind)||kind=="PIN"||kind=="DELETE_DOC"||kind=="LINE"&&Ends(entry.FullName,".epcb"))continue;
                    line++;
                    if(member!=null)member.Rows.Add(LegacyRow(member.Kind,entry.FullName,at,line,kind,record));
                }
            }
        }
    }
    static Row LegacyRow(string member,string archive,int line,int normalized,string kind,List<object> record){
        string key=Str(At(record,1));
        var fields=Obj();
        switch(kind){
            case "ATTR":
                int parent=member=="PCB"?3:2,name=member=="PCB"?7:3;
                fields=Obj("parentId",Str(At(record,parent)),"key",Str(At(record,name)),"value",Str(At(record,name+1)));
                break;
            case "PAD_NET":
                key=NativeFactJson.Encode(new[]{kind,At(record,1),At(record,2),At(record,4)});
                fields=Obj("padNet",At(record,3));break;
            case "NET":key=NativeFactJson.Encode(new[]{kind,key});break;
        }
        return new Row{Kind=kind,Id=key,Archive=archive,Line=line,Normalized=normalized,Fields=fields};
    }
}
}
