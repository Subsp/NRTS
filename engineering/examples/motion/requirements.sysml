package Trial {
    attribute def RunSummary {
        attribute starts : ScalarValues::Integer;
        attribute endedIdle : ScalarValues::Boolean;
    }
    requirement def ReturnToIdle {
        subject observation : RunSummary;
        assume constraint { observation.starts >= 1 }
        require constraint { observation.endedIdle == true }
    }
}
