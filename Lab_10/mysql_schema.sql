-- Run on a fresh MySQL 8 server to reproduce Lab 9's post-exercise data.
CREATE DATABASE IF NOT EXISTS christpark_p9_2647223;
USE christpark_p9_2647223;

CREATE TABLE IF NOT EXISTS parking_records (
    record_id INTEGER PRIMARY KEY,
    zone VARCHAR(40) NOT NULL,
    recorded_at DATETIME NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    occupied INTEGER NOT NULL,
    CHECK (occupied BETWEEN 0 AND capacity)
);

INSERT INTO parking_records (record_id, zone, recorded_at, capacity, occupied)
VALUES
    (1, 'Central Block B1', '2016-10-04 08:00:00', 160, 46),
    (2, 'Central Block B2', '2016-10-04 08:00:00', 132, 32),
    (3, 'Main Gate',        '2016-10-04 08:00:00',  96, 35),
    (4, 'South Gate',       '2016-10-04 08:00:00',  88,  8),
    (5, 'Visitor Lot',      '2016-10-04 08:00:00',  64, 11),
    (6, 'Central Block B1', '2016-10-04 08:30:00', 160, 60),
    (7, 'Central Block B2', '2016-10-04 08:30:00', 132, 39),
    (8, 'Main Gate',        '2016-10-04 08:30:00',  96, 39),
    (9, 'South Gate',       '2016-10-04 08:30:00',  88, 10)
ON DUPLICATE KEY UPDATE record_id = parking_records.record_id;
