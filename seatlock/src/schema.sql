PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS reservations (
    id          TEXT PRIMARY KEY,
    owner       TEXT NOT NULL,
    request_key TEXT NOT NULL,
    show_id     TEXT NOT NULL,
    seat_list   TEXT NOT NULL CHECK (json_valid(seat_list)),
    total       INTEGER NOT NULL CHECK (total > 0),
    state       TEXT NOT NULL CHECK (state IN ('held','booked','expired','released')),
    created_at  INTEGER NOT NULL,
    expires_at  INTEGER NOT NULL CHECK (expires_at > created_at),
    UNIQUE (owner, request_key),
    UNIQUE (id, show_id)
) STRICT;

CREATE UNIQUE INDEX IF NOT EXISTS one_hold_per_session_and_show
    ON reservations(owner, show_id) WHERE state = 'held';
CREATE INDEX IF NOT EXISTS pending_expiry
    ON reservations(expires_at) WHERE state = 'held';
CREATE INDEX IF NOT EXISTS my_tickets
    ON reservations(owner, show_id, created_at DESC) WHERE state = 'booked';

-- One row per occupied seat. Historical seat_list survives a release or expiry.
CREATE TABLE IF NOT EXISTS claims (
    show_id        TEXT NOT NULL,
    seat           TEXT NOT NULL,
    reservation_id TEXT NOT NULL,
    PRIMARY KEY (show_id, seat),
    FOREIGN KEY (reservation_id, show_id) REFERENCES reservations(id, show_id)
) STRICT;

CREATE INDEX IF NOT EXISTS by_reservation ON claims(reservation_id);

CREATE TRIGGER IF NOT EXISTS free_seats
AFTER UPDATE OF state ON reservations
WHEN NEW.state IN ('released', 'expired')
BEGIN
    DELETE FROM claims WHERE reservation_id = NEW.id;
END;
