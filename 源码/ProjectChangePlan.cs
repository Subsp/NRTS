using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
public partial class Project {
    internal string PlanRelative(string path){return Relative(NormalPath(path));}
    internal string RootedPlanFile(string relative){return DiskPath(Within(relative));}
    internal IEnumerable<string> CandidateMetadataPaths(){
        return Items.Values.Select(i=>Path.Combine(i.Dir,ObjectFile)).Concat(new[]{Path.Combine(Root,DimensionFile)});
    }
    internal string CandidateDimensionFingerprint(){return D.Hash(NativeFactJson.Read(Json(Registry)));}
    Port ExactDesignTerminal(string scope,Map operation,Map terminal){
        string owner=D.Text(terminal,"objectId"),id=D.Text(terminal,"portId");
        D.Require(Items.ContainsKey(owner)&&(owner==scope||Items[owner].Parent==scope),"candidate.endpoint_scope",
            "Formal endpoints must be existing ports on objects of the selected layer.");
        var port=Items[owner].Part.ports.SingleOrDefault(p=>p.id==id&&p.dimension==Electric);
        var native=port==null?null:port.nativeTerminal;
        D.Require(native!=null&&native.artifactId==D.Text(operation,"artifactId")&&native.snapshotId==D.Text(operation,"snapshotId")&&
            native.memberRef==D.Text(operation,"memberRef")&&native.entityId==D.Text(terminal,"nativePadId"),
            "candidate.endpoint_mapping_unknown","The existing port lacks the exact native terminal mapping required by this operation.");
        new RefinementRow{name=port.name,terminalKind=port.terminalKind,members=port.members}.CheckTerminals();
        D.Require(port.terminalKind=="单脚","candidate.unsupported_operation","The initial same-net operation requires one exact pad per port.");
        return port;
    }
    static void RequireScopedSameNet(IEnumerable<PinMember> pins,string name,string connection){
        Check(pins.All(pin=>(pin.net??"").Trim()==name.Trim()),
            "同网关系与端口逐脚记录的作用域网名不一致："+connection);
    }
    internal Map PlanNativeSameNet(string scope,IEnumerable<Map> proofs){
        D.Require(Dimension(Electric),"candidate.unsupported_operation","The engineering project has no electronic rule.");
        var rule=Registry.dimensions[Electric];
        D.Require(rule.types.Contains("同网连接")&&rule.basis.Contains("文本网络表"),"candidate.unsupported_operation",
            "The active engineering rule does not admit a same-net relation with the native netlist basis.");
        var links=LinkText==null?new Map():Raw(Decode<Map>(LinkText));
        var edges=Entries(links,"edges");var effects=new List<Map>();
        var pairs=new HashSet<string>(StringComparer.Ordinal);
        foreach(var proof in proofs){
            var op=D.MapAt(proof,"operation");var from=D.MapAt(op,"from");var to=D.MapAt(op,"to");
            var source=ExactDesignTerminal(scope,op,from);var target=ExactDesignTerminal(scope,op,to);
            var a=new End{node=D.Text(from,"objectId"),port=source.id};var b=new End{node=D.Text(to,"objectId"),port=target.id};
            Check(!a.Same(b),"连线的两端必须不同。");
            string name="同网连接",carrier=D.Text(proof,"netName");
            D.Require(!String.IsNullOrWhiteSpace(carrier),"candidate.basis_mismatch","The exact native network has no usable engineering designation.");
            RequireScopedSameNet(source.members.Concat(target.members),carrier,name);
            CheckVersions(ObjectVersionSources(a.node,true).Concat(ObjectVersionSources(b.node,true))
                .Concat(source.sources??new List<EvidenceSource>()).Concat(target.sources??new List<EvidenceSource>())
                .Where(p=>p!=null).Select(p=>p.versionScope));
            var pair=new[]{D.Json(D.Obj("node",a.node,"port",a.port)),D.Json(D.Obj("node",b.node,"port",b.port))}
                .OrderBy(x=>x,StringComparer.Ordinal).ToArray();
            D.Require(pairs.Add(D.Hash(pair)),"candidate.competing_operations","Two operations address the same formal endpoints.");
            D.Require(!Links.edges.Any(e=>e.dimension==Electric&&(e.from.Same(a)&&e.to.Same(b)||e.from.Same(b)&&e.to.Same(a))),
                "candidate.relation_exists","The formal endpoints already have a relation; the initial operation never overwrites it.");
            string id=D.Id("FormalDesignSameNet/1",RootId,scope,pair,D.Text(op,"artifactId"),D.Text(op,"snapshotId"),
                D.Text(op,"memberRef"),D.Text(proof,"netId"));
            D.Require(!Links.edges.Any(e=>e.id==id),"candidate.id_conflict","The planned relation ID already belongs to an existing relation.");
            GraphNames.CheckNew(new RefinementRow{kind="edge",name=name,relationType=name,basis="文本网络表",
                evidence=new List<RefinementProof>()},Electric,rule.types);
            var review=new EdgeReview{name=name,dimension=Electric,from=a,to=b,relationType=name,direction="无向",pathKind="直接",
                variant="参考构型",carrier=carrier,basis="文本网络表",claimLevel="设计",
                sources=new List<EvidenceSource>()};
            var edge=Raw(new Edge{id=id,name=name,dimension=Electric,from=a,to=b,review=review});
            var remarks=(Map)edge["review"];
            remarks["nativeDesignBasis"]=D.Obj("artifactId",D.Text(op,"artifactId"),"snapshotId",D.Text(op,"snapshotId"),
                "memberRef",D.Text(op,"memberRef"),"netRef",D.Text(proof,"netId"),
                "fromNativePadId",D.Text(from,"nativePadId"),"toNativePadId",D.Text(to,"nativePadId"));
            edges.Add(edge);
            effects.Add(D.Obj("operationKey",D.Text(op,"operationKey"),"relationId",id,"nativeMemberRef",D.Text(op,"memberRef"),
                "nativeNetId",D.Text(proof,"netId"),"from",from,"to",to));
        }
        string serialized=Json(links);
        ReadLinks(serialized);
        return D.Obj("links",serialized,"effects",effects.ToArray());
    }
}
}
