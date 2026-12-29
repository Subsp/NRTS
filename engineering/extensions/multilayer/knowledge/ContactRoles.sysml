package ContactRoles {
    private import ScalarValues::*;


    // 引脚角色与显式留空授权，在编译接点时执行。
    part role_p[1] {
        attribute shortCode : String = "p";
        attribute roleName : String = "passive";
        attribute mayFloat : Boolean = false;
    }
    part role_t[1] {
        attribute shortCode : String = "t";
        attribute roleName : String = "terminal";
        attribute mayFloat : Boolean = true;
    }
    part role_i[1] {
        attribute shortCode : String = "i";
        attribute roleName : String = "input";
        attribute mayFloat : Boolean = false;
    }
    part role_o[1] {
        attribute shortCode : String = "o";
        attribute roleName : String = "output";
        attribute mayFloat : Boolean = true;
    }
    part role_d[1] {
        attribute shortCode : String = "d";
        attribute roleName : String = "openDrain";
        attribute mayFloat : Boolean = true;
    }
    part role_g[1] {
        attribute shortCode : String = "g";
        attribute roleName : String = "return";
        attribute mayFloat : Boolean = false;
    }
    part role_v[1] {
        attribute shortCode : String = "v";
        attribute roleName : String = "supply";
        attribute mayFloat : Boolean = false;
    }
    part role_x[1] {
        attribute shortCode : String = "x";
        attribute roleName : String = "unclassified";
        attribute mayFloat : Boolean = false;
    }
    part role_b[1] {
        attribute shortCode : String = "b";
        attribute roleName : String = "externalBusPullup";
        attribute mayFloat : Boolean = false;
    }
    part role_u[1] {
        attribute shortCode : String = "u";
        attribute roleName : String = "optionalInternalPullup";
        attribute mayFloat : Boolean = true;
    }
}
