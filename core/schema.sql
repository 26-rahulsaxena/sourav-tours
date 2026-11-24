-- Sourav Tours & Travels: SQLite schema (WIP 3, step 1)
-- Sources: WIP3_Final_Project_Draft.md (section 8) and WIP3_Handoff_Workflow.md (sections 6 and 7).
-- All times are stored as ISO text in local time (Asia/Kolkata), e.g. '2026-11-24 19:30:00'.

PRAGMA foreign_keys = ON;

-- ---------- Master data ----------

CREATE TABLE IF NOT EXISTS staff (
    staff_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE,
    -- Auto-routing uses only role 'staff'. The proprietor takes urgent cases directly.
    role       TEXT NOT NULL DEFAULT 'staff' CHECK (role IN ('staff', 'proprietor')),
    active     INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE,
    passengers    TEXT NOT NULL,          -- text because some rows are "6 or 7", "12 or 16"
    standard_rate INTEGER NOT NULL CHECK (standard_rate > 0),   -- Rs per km
    -- Beyond agreed km is always standard + Rs 1, so it is computed, never typed.
    beyond_rate   INTEGER GENERATED ALWAYS AS (standard_rate + 1) VIRTUAL,
    active        INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS faqs (
    faq_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    question  TEXT NOT NULL UNIQUE,
    answer    TEXT NOT NULL,
    keywords  TEXT NOT NULL DEFAULT '',   -- comma separated, used for matching
    active    INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS canned_replies (
    reply_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    title     TEXT NOT NULL,
    text      TEXT NOT NULL,
    active    INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

-- ---------- Chat ----------

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at      TEXT NOT NULL,
    channel         TEXT NOT NULL DEFAULT 'Chatbot'
                    CHECK (channel IN ('Chatbot', 'Phone', 'WhatsApp', 'Walk-in')),
    status          TEXT NOT NULL DEFAULT 'Open'
                    CHECK (status IN ('Open', 'Handed over', 'Closed')),
    reference       TEXT                       -- case reference once a case exists
);

CREATE TABLE IF NOT EXISTS messages (
    message_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    sender          TEXT NOT NULL CHECK (sender IN ('customer', 'bot', 'staff', 'system')),
    text            TEXT NOT NULL,
    internal        INTEGER NOT NULL DEFAULT 0 CHECK (internal IN (0, 1)),  -- 1 = staff-only note
    created_at      TEXT NOT NULL,
    staff_id        INTEGER REFERENCES staff(staff_id),
    -- Customer messages: max 500 characters (hard rule).
    CHECK (sender <> 'customer' OR length(text) <= 500),
    -- Only staff can write internal notes.
    CHECK (internal = 0 OR sender = 'staff')
);

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id  INTEGER NOT NULL REFERENCES messages(message_id) ON DELETE CASCADE,
    rating      TEXT NOT NULL CHECK (rating IN ('up', 'down')),
    created_at  TEXT NOT NULL
);

-- ---------- Cases (the draft's "enquiries" become Booking-type cases) ----------

CREATE TABLE IF NOT EXISTS cases (
    case_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    reference         TEXT NOT NULL UNIQUE,              -- e.g. STS-0001
    conversation_id   INTEGER REFERENCES conversations(conversation_id) ON DELETE SET NULL,
    type              TEXT NOT NULL CHECK (type IN ('Query', 'Booking', 'Complaint')),
    status            TEXT NOT NULL DEFAULT 'New'
                      CHECK (status IN ('New', 'Assigned', 'In Progress',
                                        'Waiting for Customer', 'Resolved', 'Closed')),
    priority          TEXT NOT NULL DEFAULT 'Low' CHECK (priority IN ('High', 'Medium', 'Low')),
    handoff_reason    TEXT,
    assigned_staff_id INTEGER REFERENCES staff(staff_id),
    -- Booking stage only for Booking cases.
    booking_stage     TEXT CHECK (booking_stage IN ('Contacted', 'Quote Sent',
                                  'Booking Confirmed', 'Completed', 'Cancelled')),
    channel           TEXT NOT NULL DEFAULT 'Chatbot'
                      CHECK (channel IN ('Chatbot', 'Phone', 'WhatsApp', 'Walk-in')),
    after_hours       INTEGER NOT NULL DEFAULT 0 CHECK (after_hours IN (0, 1)),
    duplicate_flag    INTEGER NOT NULL DEFAULT 0 CHECK (duplicate_flag IN (0, 1)),
    system_flag       INTEGER NOT NULL DEFAULT 0 CHECK (system_flag IN (0, 1)),  -- AI/DB failure handoff

    -- Booking fields (from the draft, section 7.2). Empty for Query / Complaint.
    destination       TEXT,
    travel_date       TEXT,          -- 'YYYY-MM-DD'
    service_type      TEXT CHECK (service_type IN ('Local rental', 'Airport transfer',
                                  'Railway transfer', 'Outstation trip',
                                  'Corporate or event transport', 'Customised tour arrangement')),
    pickup_location   TEXT,
    pickup_time       TEXT,
    return_date       TEXT,
    passengers        INTEGER CHECK (passengers IS NULL OR passengers > 0),
    preferred_vehicle TEXT,
    agreed_km         INTEGER CHECK (agreed_km IS NULL OR agreed_km > 0),
    quote_amount      INTEGER CHECK (quote_amount IS NULL OR quote_amount >= 0),  -- Rs, set by staff
    notes             TEXT,
    summary           TEXT,          -- short summary written by the bot at handoff

    created_at        TEXT NOT NULL,
    first_response_at TEXT,
    resolved_at       TEXT,

    CHECK (booking_stage IS NULL OR type = 'Booking')
);

-- A case exists only after consent + at least one of mobile / email.
CREATE TABLE IF NOT EXISTS contacts (
    case_id       INTEGER PRIMARY KEY REFERENCES cases(case_id) ON DELETE CASCADE,
    customer_name TEXT,
    mobile        TEXT,          -- stored as text with country code, e.g. +919958155377
    email         TEXT,
    consent_given INTEGER NOT NULL CHECK (consent_given = 1),
    consent_at    TEXT NOT NULL,
    CHECK (mobile IS NOT NULL OR email IS NOT NULL)
);

-- ---------- Money and audit ----------

CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id    INTEGER NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
    stage      TEXT NOT NULL CHECK (stage IN ('token', 'pickup', 'final')),
    amount     INTEGER NOT NULL CHECK (amount >= 0),     -- Rs
    paid_on    TEXT,                                      -- empty until staff records it
    status     TEXT NOT NULL DEFAULT 'Due'
               CHECK (status IN ('Due', 'Paid', 'Refund due', 'Refunded')),
    UNIQUE (case_id, stage)
);

CREATE TABLE IF NOT EXISTS activity_log (
    log_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id   INTEGER REFERENCES cases(case_id) ON DELETE CASCADE,
    action    TEXT NOT NULL,       -- e.g. 'status', 'assign', 'payment', 'reply'
    old_value TEXT,
    new_value TEXT,
    by_user   TEXT NOT NULL,       -- staff name, 'bot' or 'system'
    at        TEXT NOT NULL
);

-- Indexes for the dashboard and the 90-day clean-up.
CREATE INDEX IF NOT EXISTS idx_messages_conv   ON messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_cases_status    ON cases(status);
CREATE INDEX IF NOT EXISTS idx_cases_staff     ON cases(assigned_staff_id);
CREATE INDEX IF NOT EXISTS idx_contacts_mobile ON contacts(mobile);
CREATE INDEX IF NOT EXISTS idx_conv_started    ON conversations(started_at);
