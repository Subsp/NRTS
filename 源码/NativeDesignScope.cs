using System;
using System.Linq;

namespace LayerDesk {
public sealed class NativeDesignRevision {
    public string value,member,field;
    public int recordLine;
}
public sealed class NativeDesignNode {
    public string kind,id,title,ownedBy;
    public NativeDesignRevision[] revisions;
}
public sealed class NativeDesignScope {
    public string format;
    public NativeDesignNode[] chain;
    internal static bool Same(NativeDesignScope a,NativeDesignScope b){
        if(a==null||b==null)return a==b;
        return a.format==b.format&&a.chain!=null&&b.chain!=null&&a.chain.Length==b.chain.Length&&
            a.chain.Zip(b.chain,SameNode).All(equal=>equal);
    }
    static bool SameNode(NativeDesignNode a,NativeDesignNode b){
        return a!=null&&b!=null&&a.kind==b.kind&&a.id==b.id&&a.title==b.title&&a.ownedBy==b.ownedBy&&
            a.revisions!=null&&b.revisions!=null&&a.revisions.Length==b.revisions.Length&&
            a.revisions.Zip(b.revisions,SameRevision).All(equal=>equal);
    }
    static bool SameRevision(NativeDesignRevision a,NativeDesignRevision b){
        return a!=null&&b!=null&&a.value==b.value&&a.member==b.member&&a.field==b.field&&a.recordLine==b.recordLine;
    }
}
internal sealed class NativeDesignRange {
    public int start,end;
    public NativeDesignScope scope;
}
internal sealed class NativeDesignSnapshot {
    internal readonly string[] Lines;
    readonly NativeDesignRange[] ranges;
    internal NativeDesignSnapshot(string output){
        int headerLength=output.IndexOf('\n');
        Project.Check(headerLength>=0,"原生设计资料缺少结构化范围。");
        ranges=Project.Decode<NativeDesignRange[]>(output.Substring(0,headerLength));
        Lines=output.Substring(headerLength+1).TrimEnd('\n').Split('\n');
    }
    internal bool Matches(int start,int end,NativeDesignScope expected){
        if(expected==null||ranges==null)return false;
        foreach(var span in ranges)
            if(span.start<=start&&end<=span.end)
                return NativeDesignScope.Same(span.scope,expected);
        return false;
    }
}
}
