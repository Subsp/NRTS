using System;
using Map=System.Collections.Generic.Dictionary<string,object>;

namespace LayerDesk {
internal static class KnowledgeStoreFaultFixture {
    internal static Action<Map,string> OnRecordWrite;
    internal static Action<Map,string> OnEventWrite;

    internal static void BeforeRecordWrite(Map record,string destination){
        var callback=OnRecordWrite;
        if(callback!=null)callback(record,destination);
    }

    internal static void BeforeEventWrite(Map entry,string destination){
        var callback=OnEventWrite;
        if(callback!=null)callback(entry,destination);
    }
}
}
