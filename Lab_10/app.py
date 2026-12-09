"""ChristPark parking record manager for Lab 10."""

from datetime import date, datetime, time
from pathlib import Path
import sqlite3

import pandas as pd
import streamlit as st

from db import (
    BACKENDS,
    DATABASE_ERRORS,
    INTEGRITY_ERRORS,
    MAX_INTEGER,
    ConfigurationError,
    ParkingRecord,
    create_record,
    delete_record,
    list_zones,
    read_records,
    update_record,
)

VIEWS = ("Read", "Create", "Update", "Delete")
TABLE_COLUMNS = ("Record ID", "Parking zone", "Recorded at", "Capacity", "Occupied", "Available")


def record_table(records):
    rows = [
        (record.record_id, record.zone, record.recorded_at, record.capacity,
         record.occupied, record.capacity - record.occupied)
        for record in records
    ]
    st.dataframe(
        pd.DataFrame(rows, columns=TABLE_COLUMNS), hide_index=True, width="stretch",
        column_config={
            "Record ID": st.column_config.NumberColumn(format="%d"),
            "Recorded at": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm:ss"),
            "Capacity": st.column_config.NumberColumn(format="%d"),
            "Occupied": st.column_config.NumberColumn(format="%d"),
            "Available": st.column_config.NumberColumn(format="%d"),
        },
    )


def database_message(backend, error):
    if isinstance(error, ConfigurationError):
        return str(error)
    if backend == "MySQL":
        code = getattr(error, "errno", None)
        if code == 1045:
            return "MySQL rejected the login. Check the username and password in the app's connection settings."
        if code in (1049, 1146):
            return "The configured MySQL database or parking_records table is missing. See the MySQL setup in the README."
        if code in (1044, 1142):
            return "The MySQL user lacks access to the database or permission for this operation."
        if code in (2002, 2003, 2005):
            return "MySQL could not be reached. Verify that the configured host and port are reachable from Streamlit."
        if code in (2026, 3159):
            return "MySQL TLS failed. Check the server hostname and the provider's CA certificate in Streamlit Secrets."
        return f"The MySQL operation failed (error {code}). Check the connection settings and server logs."
    if isinstance(error, sqlite3.OperationalError):
        return "The SQLite operation failed. Check the database file, its table, and write permissions."
    return "The SQLite operation failed. Verify the database file and try again."


def fields(record=None):
    recorded_at = record.recorded_at if record else datetime.combine(date.today(), time(8, 0))
    zone = st.text_input("Parking zone", value=record.zone if record else "", max_chars=40,
                         placeholder="e.g. Main Gate")
    day, clock = st.columns(2)
    recorded_date = day.date_input("Recorded date", recorded_at.date(),
                                   min_value=date(1000, 1, 1), max_value=date(9999, 12, 31))
    recorded_time = clock.time_input("Recorded time", recorded_at.time(), step=60)
    # Retain seconds from a Lab 9 row when its displayed hour and minute stay the same.
    if record and recorded_time.replace(second=0) == recorded_at.time().replace(second=0):
        recorded_time = recorded_at.time()
    left, right = st.columns(2)
    capacity = left.number_input("Capacity", min_value=1, max_value=MAX_INTEGER,
                                 value=record.capacity if record else 96, step=1)
    occupied = right.number_input("Occupied bays", min_value=0, max_value=MAX_INTEGER,
                                  value=record.occupied if record else 0, step=1)
    return zone, datetime.combine(recorded_date, recorded_time), capacity, occupied


def show_read(backend):
    st.subheader("Read parking records")
    left, right = st.columns([1, 2])
    zone = left.selectbox("Filter by parking zone", [None, *list_zones(backend)],
                          format_func=lambda value: "All zones" if value is None else value,
                          key=f"filter:{backend}")
    search = right.text_input("Search by record ID or zone", placeholder="e.g. 3 or Main Gate",
                              key=f"search:{backend}")
    records = read_records(backend, zone=zone, search=search)
    if not records:
        st.info("No parking records match these filters.")
        return
    st.caption(f"{len(records)} {'record' if len(records) == 1 else 'records'} found")
    record_table(records)


def show_create(backend):
    st.subheader("Create a parking record")
    with st.form(f"create:{backend}", clear_on_submit=False):
        record_id = st.number_input("Record ID", min_value=1, max_value=MAX_INTEGER, value=None,
                                    step=1, placeholder="Enter a unique ID")
        zone, timestamp, capacity, occupied = fields()
        submitted = st.form_submit_button("Add record", type="primary")
    if not submitted:
        return
    if record_id is None:
        st.error("Enter a unique record ID.")
        return
    record = ParkingRecord(record_id, zone, timestamp, capacity, occupied)
    try:
        create_record(backend, record)
    except ValueError as error:
        st.error(str(error))
    except INTEGRITY_ERRORS:
        st.error(f"Record ID {record_id} is already in use or the database rejected the fields.")
    else:
        st.success(f"Record {record_id} added to {backend}.")
        record_table([record])


def select_record(backend, operation):
    records = {record.record_id: record for record in read_records(backend)}
    if not records:
        st.info("There are no parking records. Use Create to add one.")
        return None
    key = f"select:{operation}:{backend}"
    if operation == "delete":
        key += f":{st.session_state.get(f'delete_revision:{backend}', 0)}"
    record_id = st.selectbox(
        "Select record ID", list(records), index=None, placeholder="Choose a record",
        format_func=lambda key: f"{key} · {records[key].zone}",
        key=key,
    )
    return records.get(record_id)


def show_update(backend):
    st.subheader("Update a parking record")
    current = select_record(backend, "update")
    if current is None:
        return
    with st.form(f"update:{backend}:{current.record_id}"):
        zone, timestamp, capacity, occupied = fields(current)
        submitted = st.form_submit_button("Save changes", type="primary")
    if not submitted:
        return
    record = ParkingRecord(current.record_id, zone, timestamp, capacity, occupied)
    try:
        updated = update_record(backend, record)
    except ValueError as error:
        st.error(str(error))
    except INTEGRITY_ERRORS:
        st.error("The database rejected the updated parking values.")
    else:
        if updated:
            st.success(f"Record {record.record_id} updated in {backend}.")
            record_table([record])
        else:
            st.warning("That record is no longer available.")


def show_delete(backend):
    st.subheader("Delete a parking record")
    message = st.session_state.pop("deleted_record", None)
    if message and message[0] == backend:
        st.success(f"Record {message[1]} deleted from {backend}.")
    record = select_record(backend, "delete")
    if record is None:
        return
    record_table([record])
    with st.form(f"delete:{backend}:{record.record_id}"):
        confirmed = st.checkbox(f"Confirm deletion of record {record.record_id}")
        submitted = st.form_submit_button("Delete record", type="primary")
    if not submitted:
        return
    if not confirmed:
        st.warning("Select the confirmation checkbox before deleting this record.")
        return
    if delete_record(backend, record.record_id):
        st.session_state["deleted_record"] = (backend, record.record_id)
        key = f"delete_revision:{backend}"
        st.session_state[key] = st.session_state.get(key, 0) + 1
        st.rerun()
    st.warning("That record has already been removed.")


def main():
    st.set_page_config(
        page_title="ChristPark · Parking Record Manager", page_icon="🅿️", layout="wide",
    )
    st.html(Path(__file__).with_name("style.css"))
    st.html("""
        <div class="cp-hero">
            <div class="cp-parking-icon" aria-hidden="true">P</div>
            <div>
                <h1>ChristPark</h1>
                <p>Campus parking record manager</p>
            </div>
        </div>
    """)
    database_col, view_col = st.columns([1, 2], gap="medium")
    with database_col:
        backend = st.selectbox("Database", BACKENDS)
    with view_col:
        view = st.segmented_control("Operation", VIEWS, default="Read", required=True)

    panels = {"Read": show_read, "Create": show_create, "Update": show_update, "Delete": show_delete}
    with st.container(border=True):
        try:
            panels[view](backend)
        except DATABASE_ERRORS as error:
            st.error(database_message(backend, error))


if __name__ == "__main__":
    main()
