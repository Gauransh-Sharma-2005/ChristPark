"""DB-API operations for the ChristPark parking_records table from Lab 9."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import sqlite3

from dotenv import dotenv_values
from mysql import connector
from mysql.connector.constants import ClientFlag

ROOT = Path(__file__).resolve().parent
SQLITE_PATH = ROOT / "data" / "christpark_p9_2647223.sqlite3"
MYSQL_DATABASE = "christpark_p9_2647223"
BACKENDS = ("SQLite", "MySQL")
MAX_INTEGER = 2_147_483_647

SELECT_RECORDS = """
    SELECT record_id, zone, recorded_at, capacity, occupied
    FROM parking_records
"""


@dataclass(frozen=True)
class ParkingRecord:
    record_id: int
    zone: str
    recorded_at: datetime
    capacity: int
    occupied: int

    @classmethod
    def from_row(cls, row):
        record_id, zone, recorded_at, capacity, occupied = row
        return cls(record_id, zone, datetime.fromisoformat(str(recorded_at)), capacity, occupied)

    def validate(self):
        if not 1 <= self.record_id <= MAX_INTEGER:
            raise ValueError("Enter a positive record ID within the supported range.")
        if not self.zone.strip() or len(self.zone.strip()) > 40:
            raise ValueError("Enter a parking zone of 1–40 characters.")
        if not 1000 <= self.recorded_at.year <= 9999:
            raise ValueError("Enter a date with a year from 1000 to 9999.")
        if not 1 <= self.capacity <= MAX_INTEGER:
            raise ValueError("Capacity must be at least one bay.")
        if not 0 <= self.occupied <= self.capacity:
            raise ValueError("Occupied bays must be between zero and capacity.")

    def values(self):
        return (
            self.zone.strip(), self.recorded_at.isoformat(sep=" ", timespec="seconds"),
            self.capacity, self.occupied,
        )


class ConfigurationError(Exception):
    """Connection settings need to be corrected."""


DATABASE_ERRORS = (sqlite3.Error, connector.Error, ConfigurationError)
INTEGRITY_ERRORS = (sqlite3.IntegrityError, connector.IntegrityError)


def settings():
    return {**dotenv_values(ROOT / ".env"), **os.environ}


def connect(backend):
    config = settings()
    if backend == "SQLite":
        path = Path(config.get("P10_SQLITE_PATH") or SQLITE_PATH)
        if not path.is_absolute():
            path = ROOT / path
        return sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
    if backend != "MySQL":
        raise ValueError(f"Unsupported database: {backend}")

    try:
        port = int(config.get("P9_MYSQL_PORT") or "3306")
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError as error:
        raise ConfigurationError("Set P9_MYSQL_PORT to a number from 1 to 65535.") from error
    return connector.connect(
        host=config.get("P9_MYSQL_HOST") or "127.0.0.1",
        port=port,
        user=config.get("P9_MYSQL_USER") or "root",
        password=config.get("P9_MYSQL_PASSWORD") or "",
        database=MYSQL_DATABASE,
        connection_timeout=5,
        client_flags=[ClientFlag.FOUND_ROWS],
    )


def parameter(backend):
    return "?" if backend == "SQLite" else "%s"


@contextmanager
def database_cursor(backend, *, write=False):
    with closing(connect(backend)) as connection, closing(connection.cursor()) as cursor:
        try:
            yield cursor
            if write:
                connection.commit()
        except Exception:
            connection.rollback()
            raise


def create_record(backend, record):
    record.validate()
    placeholders = ", ".join([parameter(backend)] * 5)
    with database_cursor(backend, write=True) as cursor:
        cursor.execute(
            f"""INSERT INTO parking_records (record_id, zone, recorded_at, capacity, occupied)
                VALUES ({placeholders})""",
            (record.record_id, *record.values()),
        )


def list_zones(backend):
    with database_cursor(backend) as cursor:
        cursor.execute("SELECT DISTINCT zone FROM parking_records ORDER BY zone")
        return [row[0] for row in cursor.fetchall()]


def read_records(backend, zone=None, search=""):
    marker = parameter(backend)
    clauses, values = [], []
    if zone is not None:
        clauses.append(f"zone = {marker}")
        values.append(zone)
    search = search.strip()
    if search:
        if search.isascii() and search.isdecimal() and len(search) <= 10:
            clauses.append(f"record_id = {marker}")
            values.append(min(int(search), MAX_INTEGER + 1))
        else:
            literal = search.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
            clauses.append(f"LOWER(zone) LIKE {marker} ESCAPE '!'")
            values.append(f"%{literal}%")

    filter_sql = " WHERE " + " AND ".join(clauses) if clauses else ""
    with database_cursor(backend) as cursor:
        cursor.execute(SELECT_RECORDS + filter_sql + " ORDER BY record_id", tuple(values))
        return [ParkingRecord.from_row(row) for row in cursor.fetchall()]


def update_record(backend, record):
    record.validate()
    marker = parameter(backend)
    with database_cursor(backend, write=True) as cursor:
        cursor.execute(
            f"""UPDATE parking_records SET zone = {marker}, recorded_at = {marker},
                    capacity = {marker}, occupied = {marker}
                WHERE record_id = {marker}""",
            (*record.values(), record.record_id),
        )
        return cursor.rowcount == 1


def delete_record(backend, record_id):
    with database_cursor(backend, write=True) as cursor:
        cursor.execute(
            f"DELETE FROM parking_records WHERE record_id = {parameter(backend)}",
            (record_id,),
        )
        return cursor.rowcount == 1
