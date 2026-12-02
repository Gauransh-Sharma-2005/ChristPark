# ChristPark — Python Lab 10

A Streamlit interface for creating, reading, updating, and deleting campus parking records from the SQLite and MySQL databases used in Lab 9.

## Run the app

Use Python 3.11 or later. From this folder, run:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8510
```

Open [http://127.0.0.1:8510](http://127.0.0.1:8510) and choose a database and operation at the top of the page.

### SQLite

Select **SQLite**. The app uses the included Lab 9 file at `data/christpark_p9_2647223.sqlite3`. It contains the nine records remaining after Lab 9’s update and deletion exercises. To keep changes in a separate file, copy the SQLite file and set `P10_SQLITE_PATH` in a local `.env` to the path of that copy.

### MySQL

1. Start your MySQL server. In the project folder, copy `.env.example` to `.env` and enter your Lab 9 MySQL connection details. The app also accepts the same `P9_MYSQL_*` environment variables used by the Lab 9 notebook. Environment values take precedence over the file.
2. Select **MySQL**. The application connects to `christpark_p9_2647223.parking_records` using the configured account. The account needs SELECT, INSERT, UPDATE, and DELETE permissions on that table.
3. For a fresh MySQL 8 installation, run `mysql_schema.sql` in MySQL Workbench or from the MySQL client prompt with `SOURCE mysql_schema.sql`. It creates the Lab 9 schema and restores its nine retained sample records. An existing Lab 9 database needs no import.

## Use the record manager

- **Read** shows every record by default. Filter by parking zone, type a record ID for an exact match, or search by part of a zone name.
- **Create** takes a unique ID, zone, date, time, capacity, and occupied bay count. Capacity must be positive and occupied bays must fall between zero and capacity.
- **Update** loads the selected record into an editable form. The record ID stays fixed.
- **Delete** displays the selected record and requires confirmation before removing it.

The app uses Python's `sqlite3` and MySQL Connector/Python DB-API drivers. The functions in `db.py` bind user inputs as SQL parameters, commit successful writes, roll back failures, and close their cursors and connections.
