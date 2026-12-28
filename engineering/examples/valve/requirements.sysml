package Review {
    attribute def Reading {
        attribute openCount : ScalarValues::Integer;
        attribute isShut : ScalarValues::Boolean;
    }
    requirement def SafeStop {
        subject observation : Reading;
        assume constraint { observation.openCount >= 1 }
        require constraint { observation.isShut == true }
    }
}
