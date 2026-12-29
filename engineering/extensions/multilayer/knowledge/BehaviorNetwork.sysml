package BehaviorNetwork {
    private import ScalarValues::*;
    // 等效器件及试验电路。每个元件的 p1、p2 是第一对电端，受控原语 p3、p4 为控制端。
    // 节点名由电路绑定到端子、电源或局部中间点。没有任何可执行脚本或网表代码。
    port def ModelTerminal;
    part linearStage[1] {
        part nodes[1] {
            port errorNode : ModelTerminal;
            port referenceNode : ModelTerminal;
            port positiveInput : ModelTerminal;
            port negativeInput : ModelTerminal;
            port poleNode : ModelTerminal;
            port stageOutput : ModelTerminal;
        }
        part element1[1] {
            attribute primitiveCode : String = "E";
            attribute recordTag : String = "err";
            attribute valueKey : String = "dcGain";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
            port p3 : ModelTerminal;
            port p4 : ModelTerminal;
        }
        part element2[1] {
            attribute primitiveCode : String = "R";
            attribute recordTag : String = "dom";
            attribute valueKey : String = "equivalentResistance";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
        }
        part element3[1] {
            attribute primitiveCode : String = "C";
            attribute recordTag : String = "dom";
            attribute valueKey : String = "dominantCapacitance";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
        }
        part element4[1] {
            attribute primitiveCode : String = "E";
            attribute recordTag : String = "buf";
            attribute valueKey : String = "bufferGain";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
            port p3 : ModelTerminal;
            port p4 : ModelTerminal;
        }
        connection connection1 connect element1.p1 to nodes.errorNode;
        connection connection2 connect element1.p2 to nodes.referenceNode;
        connection connection3 connect element1.p3 to nodes.positiveInput;
        connection connection4 connect element1.p4 to nodes.negativeInput;
        connection connection5 connect element2.p1 to nodes.errorNode;
        connection connection6 connect element2.p2 to nodes.poleNode;
        connection connection7 connect element3.p1 to nodes.poleNode;
        connection connection8 connect element3.p2 to nodes.referenceNode;
        connection connection9 connect element4.p1 to nodes.stageOutput;
        connection connection10 connect element4.p2 to nodes.referenceNode;
        connection connection11 connect element4.p3 to nodes.poleNode;
        connection connection12 connect element4.p4 to nodes.referenceNode;
    }
    part switchCompare[1] {
        part nodes[1] {
            port stageOutput : ModelTerminal;
            port referenceNode : ModelTerminal;
            port negativeInput : ModelTerminal;
            port positiveInput : ModelTerminal;
        }
        part element1[1] {
            attribute primitiveCode : String = "S";
            attribute recordTag : String = "cmp";
            attribute valueKey : String = "switchModel";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
            port p3 : ModelTerminal;
            port p4 : ModelTerminal;
        }
        connection connection1 connect element1.p1 to nodes.stageOutput;
        connection connection2 connect element1.p2 to nodes.referenceNode;
        connection connection3 connect element1.p3 to nodes.negativeInput;
        connection connection4 connect element1.p4 to nodes.positiveInput;
    }
    part busRelease[1] {
        part nodes[1] {
            port powerNode : ModelTerminal;
            port referenceNode : ModelTerminal;
            port signalNode : ModelTerminal;
        }
        part element1[1] {
            attribute primitiveCode : String = "V";
            attribute recordTag : String = "cc";
            attribute valueKey : String = "testVoltage";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
        }
        part element2[1] {
            attribute primitiveCode : String = "R";
            attribute recordTag : String = "pull";
            attribute valueKey : String = "parallelResistors";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
        }
        part element3[1] {
            attribute primitiveCode : String = "C";
            attribute recordTag : String = "total";
            attribute valueKey : String = "loadCapacitance";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
        }
        connection connection1 connect element1.p1 to nodes.powerNode;
        connection connection2 connect element1.p2 to nodes.referenceNode;
        connection connection3 connect element2.p1 to nodes.powerNode;
        connection connection4 connect element2.p2 to nodes.signalNode;
        connection connection5 connect element3.p1 to nodes.signalNode;
        connection connection6 connect element3.p2 to nodes.referenceNode;
    }
    part inputProbe[1] {
        part nodes[1] {
            port sourceNode : ModelTerminal;
            port contactNode : ModelTerminal;
            port referenceNode : ModelTerminal;
        }
        part element1[1] {
            attribute primitiveCode : String = "R";
            attribute recordTag : String = "src";
            attribute valueKey : String = "sourceResistance";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
        }
        part element2[1] {
            attribute primitiveCode : String = "V";
            attribute recordTag : String = "in";
            attribute valueKey : String = "zeroOffset";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
        }
        connection connection1 connect element1.p1 to nodes.sourceNode;
        connection connection2 connect element1.p2 to nodes.contactNode;
        connection connection3 connect element2.p1 to nodes.sourceNode;
        connection connection4 connect element2.p2 to nodes.referenceNode;
    }
    part inputProbeDirect[1] {
        part nodes[1] {
            port contactNode : ModelTerminal;
            port referenceNode : ModelTerminal;
        }
        part element1[1] {
            attribute primitiveCode : String = "V";
            attribute recordTag : String = "in";
            attribute valueKey : String = "zeroOffset";
            port p1 : ModelTerminal;
            port p2 : ModelTerminal;
        }
        connection connection1 connect element1.p1 to nodes.contactNode;
        connection connection2 connect element1.p2 to nodes.referenceNode;
    }
}
