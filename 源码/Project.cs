using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Security.Cryptography;
using System.Web.Script.Serialization;

namespace LayerDesk {
public class PinMember {
    public string pin {get;set;} public string role {get;set;} public string domain {get;set;} public string net {get;set;}
    public override string ToString(){return String.Join(" · ",new[]{pin,role,domain,net}.Where(s=>!String.IsNullOrWhiteSpace(s)));}
}
public class Port {
    public string id {get;set;} public string name {get;set;} public string dimension {get;set;}
    public string side {get;set;}
    public string terminalKind {get;set;} public List<PinMember> members {get;set;}
    public List<EvidenceSource> sources {get;set;}
}
public class Part {
    internal Part ForCanvas(){
        var copy=(Part)MemberwiseClone();copy.ports=ports.ToList();copy.literature=(literature??new List<EvidenceSource>()).ToList();return copy;
    }
    public string id {get;set;} public string name {get;set;} public string note {get;set;}
    public string kind {get;set;} public string preferredDimension {get;set;}
    public List<Port> ports {get;set;}
    public Dictionary<string,string[]> documentTags {get;set;}
    public Dictionary<string,FactSet> documentParameters {get;set;}
    public List<EvidenceSource> literature {get;set;}
    public List<EvidenceSource> nameSources {get;set;}
}
public class End {
    public string node {get;set;} public string port {get;set;}
    public bool Same(End b) { return b!=null && b.node==node && b.port==port; }
}
public class Edge {
    public string id {get;set;} public string dimension {get;set;} public string name {get;set;}
    public string sketchNote {get;set;}
    public string OverviewText(){return !String.IsNullOrWhiteSpace(sketchNote)?sketchNote:MatchesReview()?review.carrier:name;}
    public End from {get;set;} public End to {get;set;}
    public EdgeReview review {get;set;}
    public bool MatchesReview(){return review!=null&&review.name==name&&review.dimension==dimension&&from.Same(review.from)&&to.Same(review.to);}
}
public class EdgeReview {
    public string claimLevel {get;set;}
    public string relationType {get;set;} public string carrier {get;set;} public string pathKind {get;set;}
    public string variant {get;set;} public string condition {get;set;}
    public string name {get;set;} public string dimension {get;set;} public End from {get;set;} public End to {get;set;}
    public string direction {get;set;} public string note {get;set;} public List<EvidenceSource> sources {get;set;}
}
public class EvidenceSource {
    public RevisionScope versionScope {get;set;}
    public string observation {get;set;} public int[] region {get;set;}
    public string sourceId {get;set;}
    public string owner {get;set;} public string file {get;set;} public string location {get;set;}
    public string excerpt {get;set;} public string sha256 {get;set;}
}
public class RevisionScope {
    public string component,revision,anchor,file,owner,location,excerpt,sha256;
    public int start,end;
}
public class Relations { public List<Edge> edges {get;set;} public List<RefinementRow> layerSketches {get;set;} }
public class DiagramState {
    public Dictionary<string,int[]> positions {get;set;} public List<string> folded {get;set;}
    public Dictionary<string,int> sourceCodes {get;set;}
    public DiagramState(){positions=new Dictionary<string,int[]>(); folded=new List<string>();}
}
public class Item {
    public Part Part; public string Dir,Parent,Original; public List<string> Files=new List<string>();
}
public partial class Project {
    public const string ObjectFile="对象.json", LinksFile="关系.json", LayoutFile="视图.json";
    public const string Electric="电子", Mechanical="机械", DataFlow="数据流";
    public readonly string Root;
    public Dictionary<string,Item> Items=new Dictionary<string,Item>();
    public Dictionary<string,List<string>> Folders=new Dictionary<string,List<string>>(StringComparer.OrdinalIgnoreCase);
    public List<string> Order=new List<string>();
    readonly Dictionary<string,List<string>> children=new Dictionary<string,List<string>>();
    public Relations Links; public DiagramState Layout;
    public string LinkText,LayoutText,RootId;
    static readonly JavaScriptSerializer Serializer=new JavaScriptSerializer{MaxJsonLength=20000000,RecursionLimit=128};
    public static string Key(){return Guid.NewGuid().ToString("N");}
    public static T Decode<T>(string s){return Serializer.Deserialize<T>(s);}
    public static string Json(object value){
        string raw=Serializer.Serialize(value); var b=new StringBuilder(); int d=0;bool quote=false,escape=false;
        foreach(char c in raw){
            if(quote){b.Append(c); if(escape)escape=false;else if(c=='\\')escape=true;else if(c=='"')quote=false;continue;}
            if(c=='"'){quote=true;b.Append(c);}else if(c=='{'||c=='['){b.Append(c);b.AppendLine();b.Append(' ',++d*2);}
            else if(c=='}'||c==']'){b.AppendLine();b.Append(' ',--d*2);b.Append(c);}
            else if(c==','){b.Append(c);b.AppendLine();b.Append(' ',d*2);}else if(c==':')b.Append(": ");else b.Append(c);
        }return b.AppendLine().ToString();
    }
    static bool Eq(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    public static bool Reserved(string file){return new[]{ObjectFile,LinksFile,LayoutFile,DimensionFile}.Any(f=>Eq(f,file));}
    internal static string DiskPath(string path,bool force=false){
        if(path==null||path.StartsWith(@"\\?\")||(!force&&path.Length<238))return path;
        string full=Path.GetFullPath(path);
        return full.StartsWith(@"\\")?@"\\?\UNC\"+full.Substring(2):@"\\?\"+full;
    }
    static string NormalPath(string path){
        if(path.StartsWith(@"\\?\UNC\",StringComparison.OrdinalIgnoreCase))return @"\\"+path.Substring(8);
        return path.StartsWith(@"\\?\")?path.Substring(4):path;
    }
    static string Read(string f){f=DiskPath(f);return File.Exists(f)?File.ReadAllText(f,Encoding.UTF8):null;}
    static void MoveDirectory(string from,string to){
        bool extend=Math.Max(from.Length,to.Length)>=238;
        Directory.Move(DiskPath(from,extend),DiskPath(to,extend));
    }
    public static void Check(bool yes,string message){if(!yes)throw new InvalidDataException(message);}
    public bool Dimension(string d){return d!=null&&Registry.dimensions.ContainsKey(d);}
    public static void SafeName(string name){
        Check(!String.IsNullOrWhiteSpace(name)&&name==name.Trim()&&name.Length<=90&&name.IndexOfAny(Path.GetInvalidFileNameChars())<0&&!name.EndsWith(".")&&!System.Text.RegularExpressions.Regex.IsMatch(name,@"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])($|\.)",System.Text.RegularExpressions.RegexOptions.IgnoreCase),"请输入有效且不超过 90 字的 Windows 名称。");
    }
    static bool PlainFolderName(string name){
        return name==name.Trim()&&name.Length<=90&&name.IndexOfAny(Path.GetInvalidFileNameChars())<0&&
            !name.StartsWith(".")&&!name.EndsWith(".")&&!System.Text.RegularExpressions.Regex.IsMatch(name,
                @"^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])\s*($|\.)",System.Text.RegularExpressions.RegexOptions.IgnoreCase);
    }
    internal static string ObjectDirectory(string parent,string name){
        Check(!String.IsNullOrWhiteSpace(name)&&!name.Any(Char.IsControl),"对象名称为空或含控制字符。");
        int room=Math.Max(0,230-Path.GetFullPath(parent).Length);
        if(PlainFolderName(name)&&name.Length<=room)return Path.Combine(parent,name);
        string hash;
        using(var stream=new MemoryStream(Encoding.UTF8.GetBytes(name)))hash=SourceDocument.Hash(stream).Substring(0,16);
        var invalid=Path.GetInvalidFileNameChars();var readable=new string(name.Select(c=>invalid.Contains(c)?'_':c).ToArray()).Trim(' ','.');
        int length=Math.Min(readable.Length,Math.Min(52,Math.Max(0,room-18)));
        if(length>0&&Char.IsHighSurrogate(readable[length-1]))length--;
        return Path.Combine(parent,"_"+(length==0?"obj":readable.Substring(0,length))+"~"+hash);
    }
    internal static void WriteNew(string path,string text){
        using(var stream=new FileStream(DiskPath(path),FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var writer=new StreamWriter(stream,new UTF8Encoding(false)))writer.Write(text);
    }
    public static void Write(string file,string content,string expected){
        string hash; using(var sha=SHA256.Create()){hash=BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(Path.GetFullPath(file).ToUpperInvariant()))).Replace("-","");}
        using(var gate=new Mutex(false,"Local\\LayerDesk-"+hash)){
            bool locked=false;
            try{ try{locked=gate.WaitOne(3000);}catch(AbandonedMutexException){locked=true;}
                Check(locked,"其他进程正在保存此文件，请稍后重试。");
                Check(Read(file)==expected,"文件已在其他窗口中修改。请刷新并重新编辑。");
                string tmp=DiskPath(Path.Combine(Path.GetDirectoryName(file),".layer-"+Path.GetRandomFileName()));
                file=DiskPath(file);
                using(var stream=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    try{using(var writer=new StreamWriter(stream,new UTF8Encoding(false)))writer.Write(content);}
                    catch{stream.Dispose();File.Delete(tmp);throw;}
                }
                try{if(expected==null)File.Move(tmp,file);else File.Replace(tmp,file,null);}
                finally{if(File.Exists(tmp))File.Delete(tmp);}
            }finally{if(locked)gate.ReleaseMutex();}
        }
    }
    public Project(string root,bool repairLinks=false){
        Root=NormalPath(Path.GetFullPath(root)); Check(File.Exists(DiskPath(Path.Combine(Root,ObjectFile))),"请选择含有“对象.json”的工程根目录。");
        LoadDimensions();
        Scan(Root,null); RootId=Order[0]; LinkText=Read(Path.Combine(Root,LinksFile)); Links=ReadLinks(repairLinks?null:LinkText);
        LayoutText=Read(Path.Combine(Root,LayoutFile)); Layout=LayoutText==null?new DiagramState():Decode<DiagramState>(LayoutText);
        Check(Layout!=null&&Layout.positions!=null&&Layout.folded!=null,"视图文件格式无效。");
        foreach(var p in Layout.positions.Values)Check(p!=null&&p.Length==2&&p.All(x=>x>=0&&x<1000000),"视图坐标无效。");
    }
    void Scan(string directory,string parent){
        Folders[directory]=new List<string>();
        string file=Path.Combine(directory,ObjectFile),text=Read(file);
        if(text!=null){
            Part part;try{part=Decode<Part>(text);}catch(Exception e){throw new InvalidDataException(file+" 的对象格式无法读取："+e.Message);}
            Check(part!=null&&!String.IsNullOrWhiteSpace(part.id)&&!String.IsNullOrWhiteSpace(part.name),"对象缺少标识或名称："+file);
            Check(!Items.ContainsKey(part.id),"对象标识重复，请检查复制的目录："+directory);
            if(part.ports==null)part.ports=new List<Port>();
            var keys=new HashSet<string>();
            foreach(var p in part.ports)Check(p!=null&&!String.IsNullOrWhiteSpace(p.id)&&!String.IsNullOrWhiteSpace(p.name)&&Dimension(p.dimension)&&keys.Add(p.id),"端口无效或重复："+file);
            Items.Add(part.id,new Item{Part=part,Dir=directory,Parent=parent,Original=text});Order.Add(part.id);
            children.Add(part.id,new List<string>());if(parent!=null)children[parent].Add(part.id);parent=part.id;
        }
        foreach(string f in Directory.GetFiles(DiskPath(directory)).Select(NormalPath).OrderBy(x=>x)){
            if(!Reserved(Path.GetFileName(f))&&!Path.GetFileName(f).StartsWith(".")&&!IsLink(f))Items[parent].Files.Add(f);
        }
        foreach(string d in Directory.GetDirectories(DiskPath(directory)).Select(NormalPath).OrderBy(x=>x)){
            if(!Path.GetFileName(d).StartsWith(".")&&!IsLink(d)){Folders[directory].Add(d);Scan(d,parent);}
        }
    }
    static bool IsLink(string f){return (File.GetAttributes(DiskPath(f))&FileAttributes.ReparsePoint)!=0;}
    public string PortName(End e){return Items[e.node].Part.ports.First(x=>x.id==e.port).name;}
    public IList<string> Children(string id){List<string> result;return id!=null&&children.TryGetValue(id,out result)?new List<string>(result):new List<string>();}
    internal IEnumerable<EvidenceSource> ObjectVersionSources(string id,bool includeParents){
        for(string key=id;key!=null;key=includeParents?Items[key].Parent:null){
            var part=Items[key].Part;
            var sources=(part.nameSources??new List<EvidenceSource>()).Concat(part.literature??new List<EvidenceSource>());
            foreach(var source in sources.Where(s=>s!=null&&s.versionScope!=null)
                    .GroupBy(s=>new{s.versionScope.component,s.versionScope.revision,s.owner,s.file,s.location,s.sha256}).Select(g=>g.First()))
                yield return source;
        }
    }
    public bool Below(string id,string ancestor){for(string k=id;k!=null;k=Items[k].Parent)if(k==ancestor)return true;return false;}
    public Relations ReadLinks(string text){
        var r=text==null?new Relations{edges=new List<Edge>()}:Decode<Relations>(text);
        Check(r!=null&&r.edges!=null,"关系文件需要一个 edges 列表。");var ids=new HashSet<string>();
        foreach(Edge edge in r.edges){
            Check(edge!=null&&!String.IsNullOrWhiteSpace(edge.id)&&ids.Add(edge.id)&&Dimension(edge.dimension),"连线标识或维度无效。");
            foreach(End e in new[]{edge.from,edge.to})Check(e!=null&&e.node!=null&&Items.ContainsKey(e.node)&&Items[e.node].Part.ports.Any(p=>p.id==e.port&&p.dimension==edge.dimension),"关系 "+edge.id+" 的端口不存在或维度不匹配。");
            Check(!edge.from.Same(edge.to),"一条线的两个端点必须不同。");
        }return r;
    }
    public void SetLinks(string text){var r=ReadLinks(text);Write(Path.Combine(Root,LinksFile),text,LinkText);Links=r;LinkText=text;}
    public void SaveEdges(IEnumerable<Edge> edges){
        var data=LinkText==null?new Dictionary<string,object>():Decode<Dictionary<string,object>>(LinkText);
        var old=new Dictionary<string,Dictionary<string,object>>();
        if(data.ContainsKey("edges"))foreach(var item in (System.Collections.IEnumerable)data["edges"]){
            var raw=(Dictionary<string,object>)item;old[(string)raw["id"]]=raw;
        }
        var updated=new List<object>();foreach(var edge in edges){
            Dictionary<string,object> raw;if(!old.TryGetValue(edge.id,out raw))raw=new Dictionary<string,object>();
            raw["id"]=edge.id;raw["name"]=edge.name;raw["dimension"]=edge.dimension;
            if(edge.dimension=="示意图"){
                if(String.IsNullOrWhiteSpace(edge.sketchNote))raw.Remove("sketchNote");else raw["sketchNote"]=edge.sketchNote;
            }
            foreach(var pair in new[]{new KeyValuePair<string,End>("from",edge.from),new KeyValuePair<string,End>("to",edge.to)}){
                var end=raw.ContainsKey(pair.Key)?raw[pair.Key] as Dictionary<string,object>:null;
                if(end==null)end=new Dictionary<string,object>();
                end["node"]=pair.Value.node;end["port"]=pair.Value.port;raw[pair.Key]=end;
            }updated.Add(raw);
        }data["edges"]=updated;SetLinks(Json(data));
    }
    public void EditPart(string id,string name,string note){EditPart(id,name,note,null);}
    public void EditPart(string id,string name,string note,List<EvidenceSource> nameProofs){
        Check(!String.IsNullOrWhiteSpace(name),"请输入对象名称。");
        var item=Items[id];var obj=Decode<Dictionary<string,object>>(item.Original);obj["name"]=name.Trim();obj["note"]=note.Trim();
        if(nameProofs!=null)obj["nameSources"]=nameProofs;
        Write(Path.Combine(item.Dir,ObjectFile),Json(obj),item.Original);
    }
    public void TagDocument(string id,string file,string[] tags){
        var item=Items[id];Check(item.Files.Contains(file),"资料不属于此对象。");
        var obj=Decode<Dictionary<string,object>>(item.Original);var map=new Dictionary<string,string[]>(item.Part.documentTags??new Dictionary<string,string[]>());
        string key=file.Substring(item.Dir.Length+1).Replace('\\','/');map[key]=tags;obj["documentTags"]=map;
        Write(Path.Combine(item.Dir,ObjectFile),Json(obj),item.Original);
    }
    public static string DocumentKey(Item owner,string file){return file.Substring(owner.Dir.Length+1).Replace('\\','/');}
    static Dictionary<string,object> DocumentMap(Dictionary<string,object> data,string property){
        object obj;var map=data.TryGetValue(property,out obj)?obj as Dictionary<string,object>:null;
        return map==null?new Dictionary<string,object>(StringComparer.OrdinalIgnoreCase):new Dictionary<string,object>(map,StringComparer.OrdinalIgnoreCase);
    }
    public void SaveFacts(string id,string file,SourceDocument document,IList<Fact> facts){
        var owner=Items[id];Check(owner.Files.Contains(file)&&facts.Count>0,"请选择本对象的资料及待写入的参数。");
        var pages=facts.Select(f=>f.page).Distinct().Where(i=>i>=1&&i<=document.Pages.Length).ToDictionary(i=>i,i=>document.Pages[i-1]);
        Check(facts.All(f=>ParameterAgent.Grounded(f,pages)),"参数证据已失效，请重新提取。");
        using(var stream=new FileStream(DiskPath(file),FileMode.Open,FileAccess.Read,FileShare.Read)){
            Check(SourceDocument.Hash(stream)==document.Digest,"资料已经更换，请重新提取并核对。");
            string key=DocumentKey(owner,file);var data=Decode<Dictionary<string,object>>(owner.Original);var map=DocumentMap(data,"documentParameters");
            FactSet prev;var rows=new List<Fact>();
            if(owner.Part.documentParameters!=null&&owner.Part.documentParameters.TryGetValue(key,out prev)&&prev!=null&&prev.sha256==document.Digest&&prev.rows!=null)
                rows.AddRange(prev.rows);
            foreach(var fact in facts){rows.RemoveAll(f=>ParameterAgent.Identity(f)==ParameterAgent.Identity(fact));rows.Add(fact);}
            map[key]=new FactSet{sha256=document.Digest,rows=rows};data["documentParameters"]=map;
            Write(Path.Combine(owner.Dir,ObjectFile),Json(data),owner.Original);
        }
    }
    bool OwnsFolder(Item owner,string directory){
        for(string d=directory;d!=null&&Folders.ContainsKey(d);d=Path.GetDirectoryName(d)){
            if(Eq(d,owner.Dir))return true;
            if(Items.Values.Any(x=>Eq(x.Dir,d)))return false;
        }
        return false;
    }
    public string MoveDocument(string from,string file,string to,string directory){
        var source=Items[from];var dest=Items[to];directory=Path.GetFullPath(directory);file=Path.GetFullPath(file);
        Check(source.Files.Contains(file)&&OwnsFolder(dest,directory),"请选择工程里的资料及目标目录。");
        for(string d=directory;d!=null;d=Path.GetDirectoryName(d)){
            Check(!IsLink(d),"目标目录已更改，请刷新后重试。");if(Eq(d,Root))break;
        }
        for(string d=Path.GetDirectoryName(file);d!=null;d=Path.GetDirectoryName(d)){
            Check(!IsLink(d),"资料目录已更改，请刷新后重试。");if(Eq(d,Root))break;
        }
        var target=Path.Combine(directory,Path.GetFileName(file));
        Check(File.Exists(DiskPath(file))&&!IsLink(file)&&!Directory.Exists(DiskPath(target))&&!File.Exists(DiskPath(target)),"资料已移动，或目标已有同名文件。");
        string sourceMeta=Path.Combine(source.Dir,ObjectFile),destMeta=Path.Combine(dest.Dir,ObjectFile);
        Check(Read(sourceMeta)==source.Original&&Read(destMeta)==dest.Original,"对象资料已更改，请刷新后重试。");
        string fromKey=DocumentKey(source,file),toKey=DocumentKey(dest,target);
        var sourceData=Decode<Dictionary<string,object>>(source.Original);
        var destData=source==dest?sourceData:Decode<Dictionary<string,object>>(dest.Original);
        bool changeSource=false,changeDest=false;
        foreach(string property in new[]{"documentTags","documentParameters"}){
            var fromMap=DocumentMap(sourceData,property);var toMap=source==dest?fromMap:DocumentMap(destData,property);
            object value;bool present=fromMap.TryGetValue(fromKey,out value);
            if(present){fromMap.Remove(fromKey);sourceData[property]=fromMap;changeSource=true;}
            if(toMap.Remove(toKey)||present){if(present)toMap[toKey]=value;destData[property]=toMap;changeDest=true;}
        }
        string savedDest=null;
        File.Move(DiskPath(file),DiskPath(target));
        try{
            if(changeDest){
                string next=Json(destData);Write(destMeta,next,dest.Original);savedDest=next;
            }
            if(source!=dest&&changeSource){
                Write(sourceMeta,Json(sourceData),source.Original);
            }
        }catch{
            try{if(savedDest!=null)Write(destMeta,dest.Original,savedDest);}
            finally{File.Move(DiskPath(target),DiskPath(file));}
            throw;
        }
        return target;
    }
    public void SaveLayout(){string t=Json(Layout);Write(Path.Combine(Root,LayoutFile),t,LayoutText);LayoutText=t;}
    internal void RememberCodes(Dictionary<string,int> codes){
        if(canvasProjection)return;
        if(codes.Count==0)return;
        var previous=Layout.sourceCodes;
        if(previous!=null&&previous.Count==codes.Count&&codes.All(p=>previous.ContainsKey(p.Key)&&previous[p.Key]==p.Value))return;
        // Save just this property, leaving manual positions and unknown view settings intact.
        var data=LayoutText==null?new Dictionary<string,object>{{"positions",Layout.positions},{"folded",Layout.folded}}:Decode<Dictionary<string,object>>(LayoutText);
        data["sourceCodes"]=codes;string next=Json(data);
        try{Write(Path.Combine(Root,LayoutFile),next,LayoutText);LayoutText=next;}
        catch(UnauthorizedAccessException){/* A read-only project can still display sources. */}
        catch(InvalidDataException){/* A different view was saved between reading and writing. */}
        catch(IOException){/* The directory watcher will load a concurrently saved view. */}
        Layout.sourceCodes=codes;
    }
    public string AddPart(string parent,string name){return AddPart(parent,name,null);}
    public string AddPart(string parent,string name,List<EvidenceSource> sources){
        string dir=ObjectDirectory(Items[parent].Dir,name);
        Check(!Children(parent).Any(child=>Eq(Items[child].Part.name,name)),"同层已有此名称的对象。");
        Check(!Directory.Exists(DiskPath(dir))&&!File.Exists(DiskPath(dir)),"目标位置已存在同名文件或目录。");
        string id=Key();string stage=Path.Combine(Root,".layer-"+id);
        Directory.CreateDirectory(DiskPath(stage));
        string f=Path.Combine(stage,ObjectFile);
        try{WriteNew(f,Json(new Part{id=id,name=name,nameSources=sources,literature=sources,ports=new List<Port>()}));MoveDirectory(stage,dir);}
        finally{if(File.Exists(DiskPath(f)))File.Delete(DiskPath(f));if(Directory.Exists(DiskPath(stage)))Directory.Delete(DiskPath(stage));}
        return id;
    }
    public void AddPort(string id,string name,string dimension){AddPort(id,name,dimension,null);}
    public void AddPort(string id,string name,string dimension,List<EvidenceSource> sources){
        Check(!String.IsNullOrWhiteSpace(name)&&Dimension(dimension),"端口名称或维度无效。");var item=Items[id];
        Check(!item.Part.ports.Any(p=>p.dimension==dimension&&p.name==name),"同一维度已有同名端口。");
        var obj=Decode<Dictionary<string,object>>(item.Original);
        var raw=(obj.ContainsKey("ports")&&obj["ports"]!=null)?((System.Collections.IEnumerable)obj["ports"]).Cast<object>().ToList():new List<object>();
        raw.Add(new Port{id=Key(),name=name,dimension=dimension,sources=sources});obj["ports"]=raw;
        Write(Path.Combine(item.Dir,ObjectFile),Json(obj),item.Original);
    }
    public void Move(string id,string to){
        Check(id!=RootId&&id!=to&&!Below(to,id),"对象不能移入自身或自己的子目录。");
        var item=Items[id];string source=Path.GetFullPath(item.Dir);
        string target=Path.GetFullPath(Path.Combine(Items[to].Dir,Path.GetFileName(source)));
        string allowed=Root.TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
        Check(source.StartsWith(allowed,StringComparison.OrdinalIgnoreCase)&&target.StartsWith(allowed,StringComparison.OrdinalIgnoreCase),"目录超出工程范围。");
        if(Eq(target,source))return;
        Check(!Children(to).Any(child=>child!=id&&Eq(Items[child].Part.name,item.Part.name))&&!Directory.Exists(DiskPath(target))&&!File.Exists(DiskPath(target)),"目标已有同名对象、目录或文件。");
        Check(Read(Path.Combine(source,ObjectFile))==item.Original&&Read(Path.Combine(Items[to].Dir,ObjectFile))==Items[to].Original,"目录状态已变更，请刷新后重试。");
        MoveDirectory(source,target);
    }
    public static string Create(string path,string name){
        string dir=ObjectDirectory(path,name);
        Check(!Directory.Exists(DiskPath(dir))&&!File.Exists(DiskPath(dir)),"目标位置已有同名文件或目录。");
        string stage=Path.Combine(path,".layer-"+Key());Directory.CreateDirectory(DiskPath(stage));
        try{WriteNew(Path.Combine(stage,ObjectFile),Json(new Part{id=Key(),name=name,ports=new List<Port>()}));WriteNew(Path.Combine(stage,LinksFile),Json(new Relations{edges=new List<Edge>()}));MoveDirectory(stage,dir);}
        finally{if(Directory.Exists(DiskPath(stage))){foreach(string nameInStage in new[]{ObjectFile,LinksFile}){string f=DiskPath(Path.Combine(stage,nameInStage));if(File.Exists(f))File.Delete(f);}Directory.Delete(DiskPath(stage));}}
        return dir;
    }
}
}
