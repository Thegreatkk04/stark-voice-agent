-- Each simulator session is its own tenant. Only non-overlapping slots S1-S4 are seeded.
CREATE TABLE IF NOT EXISTS sessions (
    session_id text PRIMARY KEY,
    revision integer NOT NULL DEFAULT 0,
    state jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    session_id text REFERENCES sessions, customer_id text, name text NOT NULL,
    do_not_call boolean NOT NULL DEFAULT false, PRIMARY KEY (session_id, customer_id)
);
CREATE TABLE IF NOT EXISTS technicians (
    session_id text REFERENCES sessions, technician_id text, name text NOT NULL,
    PRIMARY KEY (session_id, technician_id)
);
CREATE TABLE IF NOT EXISTS slots (
    session_id text REFERENCES sessions, slot_id text, window_label text NOT NULL,
    PRIMARY KEY (session_id, slot_id), UNIQUE(session_id, window_label)
);
CREATE TABLE IF NOT EXISTS visits (
    session_id text REFERENCES sessions, visit_id text,
    customer_id text NOT NULL, appliance text NOT NULL,
    visit_date date NOT NULL, status text NOT NULL, review boolean NOT NULL,
    PRIMARY KEY(session_id, visit_id),
    FOREIGN KEY(session_id, customer_id) REFERENCES customers,
    CHECK (status IN ('pending_confirmation','cancelled','confirmed'))
);
CREATE TABLE IF NOT EXISTS waitlist (
    session_id text REFERENCES sessions, position integer, customer_id text NOT NULL,
    appliance text NOT NULL, preferred_slot_id text NOT NULL,
    PRIMARY KEY(session_id, position), UNIQUE(session_id, customer_id),
    FOREIGN KEY(session_id, customer_id) REFERENCES customers,
    FOREIGN KEY(session_id, preferred_slot_id) REFERENCES slots
);
CREATE TABLE IF NOT EXISTS schedule (
    session_id text REFERENCES sessions, visit_id text, technician_id text NOT NULL,
    visit_date date NOT NULL, slot_id text NOT NULL,
    PRIMARY KEY (session_id, visit_id),
    UNIQUE (session_id, technician_id, visit_date, slot_id),
    FOREIGN KEY(session_id, visit_id) REFERENCES visits,
    FOREIGN KEY(session_id, technician_id) REFERENCES technicians,
    FOREIGN KEY(session_id, slot_id) REFERENCES slots
);
CREATE TABLE IF NOT EXISTS call_responses (
    session_id text REFERENCES sessions, event_id text, visit_id text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    keypad text NOT NULL, outcome text NOT NULL, decision text NOT NULL,
    document jsonb NOT NULL, mirrored boolean NOT NULL DEFAULT false,
    PRIMARY KEY(session_id, event_id),
    FOREIGN KEY(session_id, visit_id) REFERENCES visits
);
