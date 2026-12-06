using System;
using System.IO;
using System.Threading;

namespace LayerDesk {
internal static class CoordinationProbe {
    internal static void Hit(string step){
        string barrier=Environment.GetEnvironmentVariable("NRTS_COORDINATION_TEST_BARRIER");
        if(String.IsNullOrEmpty(barrier)||step!=Environment.GetEnvironmentVariable("NRTS_COORDINATION_TEST_STEP"))return;
        if(Environment.GetEnvironmentVariable("NRTS_COORDINATION_TEST_ACTION")=="io")
            throw new IOException("Synthetic coordination write or capacity failure at "+step);
        File.WriteAllText(barrier,step);
        while(!File.Exists(barrier+".release"))Thread.Sleep(20);
    }
}
}
