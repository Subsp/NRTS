using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;

namespace LayerDesk {
internal static class GraphNames {
    internal static readonly Regex Prefix=new Regex(@"^(?<doc>[A-Z][1-9][0-9]*):(?:(?<unit>[pPlL])(?<start>[0-9]+)(?:-(?<end>[0-9]+))?:)?(?<name>.+)$");
    static readonly Dictionary<string,string[]> terms=Load();
    static Dictionary<string,string[]> Load(){
        var file=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"建模规范","图名词表.json");
        return File.Exists(file)?Project.Decode<Dictionary<string,string[]>>(File.ReadAllText(file)):new Dictionary<string,string[]>();
    }
    internal static bool InQuote(string name,string quote){
        if(String.IsNullOrWhiteSpace(name)||String.IsNullOrEmpty(quote))return false;
        return Regex.IsMatch(quote,@"(?<![A-Za-z0-9_])"+Regex.Escape(name)+@"(?![A-Za-z0-9_])");
    }
    static bool Allowed(string caption,IEnumerable<string> quotes,string dimension,IEnumerable<string> types){
        return (types??new string[0]).Contains(caption)||terms.Where(p=>p.Key=="通用"||p.Key==dimension).Any(p=>p.Value.Contains(caption))
            ||quotes.Any(q=>InQuote(caption,q));
    }
    internal static string Caption(string name,IList<EvidenceSource> sources,string dimension,IEnumerable<string> types){
        if(sources==null||sources.Count==0)return name;
        var quotes=sources.Where(s=>s!=null&&!String.IsNullOrWhiteSpace(s.excerpt)).Select(s=>s.excerpt).ToArray();
        if(quotes.Length==0)return name;
        if(Allowed(name,quotes,dimension,types))return name;
        var match=Prefix.Match(name??"");string caption=name??"";
        if(match.Success){
            string code=match.Groups["doc"].Value;
            if(code[0]=='D'||sources.Any(s=>s!=null&&s.sourceId==code))caption=match.Groups["name"].Value;
            else return "—";
        }
        if(Allowed(caption,quotes,dimension,types))return caption;
        // Old records sometimes combined a real designator with an editorial description.
        foreach(Match m in Regex.Matches(caption,@"(?<![\w.-])[A-Za-z][A-Za-z0-9_]+(?![\w.-])"))
            if(quotes.Any(q=>InQuote(m.Value,q)))return m.Value;
        return "—";
    }
    internal static void CheckNew(RefinementRow row,string dimension,string[] types){
        var proofs=row.evidence.AsEnumerable();string name=row.name;var match=Prefix.Match(name);
        if(match.Success&&(match.Groups["unit"].Success||!proofs.Any(p=>InQuote(name,p.text)))){
            int a,b;var unit=match.Groups["unit"].Value.ToLowerInvariant();
            bool valid=int.TryParse(match.Groups["start"].Value,out a);
            if(!int.TryParse(match.Groups["end"].Value,out b))b=a;
            proofs=proofs.Where(p=>p.sourceId==match.Groups["doc"].Value&&(unit==""||
                valid&&a>0&&a<=b&&p.start<=a&&p.end>=b&&(unit=="p")==p.location.Contains("页")));
            Project.Check(proofs.Any(),"名称“"+row.name+"”中的来源编号或引用位置，与该建议的证据记录不一致。请核对名称前缀及对应的来源文件、页码或行号。");
            name=match.Groups["name"].Value;
        }
        Project.Check(Allowed(name,proofs.Select(p=>p.text),dimension,row.kind=="edge"||row.kind=="sketch"?types:null),
            "名称“"+row.name+"”在该建议的引用原文中找不到，也不在允许的术语列表中。请使用资料中的原名，或按当前图类型选用已有的规范术语。");
    }
    internal static List<EvidenceSource> CheckManual(Project project,string owner,string dimension,string name,bool relation=false){
        var part=project.Items[owner].Part;
        var known=project.Order.Select(id=>project.Items[id].Part.name)
            .Concat(part.ports.Where(p=>p.dimension==dimension).Select(p=>p.name));
        if(known.Contains(name))return new List<EvidenceSource>();
        var documents=LayerLiterature.Collect(project,owner);
        var citations=documents.SelectMany(d=>d.Citations).Where(s=>InQuote(name,s.excerpt)).ToList();
        if(citations.Count>0||Allowed(name,new string[0],dimension,relation?project.Registry.dimensions[dimension].types:null))return citations;
        foreach(var doc in documents.Where(d=>d.Path!=null)){
            bool text=SourceDocument.HasSourceLines(doc.Path);IEnumerable<string> passages;
            if(SourceDocument.IsEasyEda(doc.Path))passages=SourceDocument.DesignLines(File.ReadAllBytes(doc.Path));
            else if(text)passages=File.ReadLines(doc.Path);
            else if(SourceDocument.IsPresentation(doc.Path)||Path.GetExtension(doc.Path).Equals(".pdf",StringComparison.OrdinalIgnoreCase)){
                try{passages=SourceDocument.Open(doc.Path).Pages;}catch(InvalidDataException){continue;}
            }else continue;
            int at=0;foreach(string passage in passages){
                at++;if(!InQuote(name,passage))continue;
                using(var stream=File.OpenRead(doc.Path))return new List<EvidenceSource>{new EvidenceSource{owner=doc.Owner,file=doc.FileName,
                    location=text?"第"+at+"-"+at+"行":"第"+at+"页",excerpt=name,sha256=SourceDocument.Hash(stream)}};
            }
        }
        throw new InvalidDataException("找不到名称“"+name+"”的依据。请使用相关资料中的原名、位号或已收录的术语；功能描述可填在说明中。");
    }
}
}
