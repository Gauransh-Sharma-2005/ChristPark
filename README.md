# ChristPark

ChristPark is a Streamlit dashboard for a smart campus parking and EV charging demonstration. It models two Central Block basement levels, Main Gate, South Gate, and a Visitor Lot.

## Run locally

Use Python 3.11 or newer. From the project directory, run the following commands and open the local URL printed by Streamlit.

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The dataset is bundled with the app. It runs without a dataset download, API key, or external service after dependencies are installed.

## Explore the dashboard

- **Overview** shows occupied and available bays, EV port availability, a daily occupancy trend, a weekday heatmap, and vehicle pass mix. Select a timestamp or turn on auto-play to cycle through recorded half-hour slots every five seconds.
- **Forecast** lets you choose a zone, future date on the demo timeline, and change in demand. It shows predicted peak occupancy, available bays at peak, a historical percentile band, and a holdout error in percentage points.
- **EV & Passes** shows simulated port availability and student, faculty, and visitor vehicles. Select a snapshot and filter the pass table by category.
- **Data** shows the record counts, source-to-demo mapping, and download controls for the filtered CSV and original ZIP.

The sidebar filters the zones across the dashboard and the dates on historical views. An empty zone selection includes all zones. Setting the history window to **All dates** shows the full cleaned dataset in the Data view.

## Source and calculations

[Parking Birmingham](https://archive.ics.uci.edu/dataset/482/parking%2Bbirmingham) contains **35,717** real readings from 30 Birmingham car park IDs. Stolfi, D. (2017). *Parking Birmingham* [Dataset]. UCI Machine Learning Repository. [DOI 10.24432/C51K5Z](https://doi.org/10.24432/C51K5Z). UCI lists the dataset under CC BY 4.0.

The readings cover 4 October through 19 December 2016. The app keeps **35,095 readings** after removing duplicates and invalid counts and aligning observations to the nearest half-hour within 08:00–16:30. It averages each contributing Birmingham lot's occupancy proportion within the assigned demo zone and applies that proportion to an illustrative capacity. Campus charts use timestamps with coverage across every selected zone. The replay uses the source clock.

Campus capacities, vehicle pass counts, and charging port counts are illustrative. Pass allocations sum to occupied spaces in each demo zone. Simulated active ports depend on parking occupancy and time of day, with a repeatable time-based variation.

The forecast uses the historical median for the same zone, weekday, and half-hour. Its band shows the 10th–90th percentiles of matching historical readings. The demand control scales both the estimate and band and caps the results at 100%. Mean absolute error is calculated on the last seven recorded dates using only earlier observations for training.

The Analytics Dashboard template informed the dark palette and KPI-first layout. The [teacher’s Streamlit reference](https://streamlit.io/dashboards) informed the use of time filters, KPI cards, and interactive charts.
