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

### MySQL on your computer

1. Start your MySQL server. In the project folder, copy `.env.example` to `.env` and enter your Lab 9 MySQL connection details. The app also accepts the same `P9_MYSQL_*` environment variables used by the Lab 9 notebook. Environment values take precedence over the file.
2. Select **MySQL**. The application connects to `christpark_p9_2647223.parking_records` using the configured account. The account needs SELECT, INSERT, UPDATE, and DELETE permissions on that table.
3. For a fresh MySQL installation, create the `christpark_p9_2647223` database and select it in MySQL Workbench or the MySQL client. Run `mysql_schema.sql` in that database to create the table and import the nine sample records. An existing Lab 9 database needs no import.

### MySQL on Streamlit Community Cloud

1. Use a MySQL server reachable from Streamlit Community Cloud. On the deployed app, `127.0.0.1` refers to Streamlit's server. Select the hosted database in your MySQL client and run `mysql_schema.sql` if it needs the Lab 9 table and sample rows.
2. In your Streamlit app, open **App settings → Secrets** and add the settings below using your provider's values. Set `database` to the actual database name. Use a database account with SELECT, INSERT, UPDATE, and DELETE access to `parking_records`.

```toml
[connections.mysql]
host = "mysql.example.com"
port = 3306
database = "christpark_p9_2647223"
username = "your_app_user"
password = "your_database_password"
```

Remote connections verify the server's TLS certificate and hostname. If your provider supplies its own CA certificate, add it to the same secrets section as a multiline TOML string named `ssl_ca_pem`.

3. Save the settings, open the app, and select **MySQL → Read**. The saved settings take precedence over the local `P9_MYSQL_*` configuration. [Streamlit Community Cloud secrets guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)

## Use the record manager

- **Read** shows every record by default. Filter by parking zone, type a record ID for an exact match, or search by part of a zone name.
- **Create** takes a unique ID, zone, date, time, capacity, and occupied bay count. Capacity must be positive and occupied bays must fall between zero and capacity.
- **Update** loads the selected record into an editable form. The record ID stays fixed.
- **Delete** displays the selected record and requires confirmation before removing it.

The app uses Python's `sqlite3` and MySQL Connector/Python DB-API drivers. The functions in `db.py` bind user inputs as SQL parameters, commit successful writes, roll back failures, and close their cursors and connections.
