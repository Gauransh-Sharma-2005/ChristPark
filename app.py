"""ChristPark Streamlit application."""

from html import escape
from pathlib import Path
from time import monotonic

import numpy as np
import pandas as pd
import streamlit as st

from analytics import (
    DATA_PATH, PASS_TYPES, SOURCE_URL, WATCH_THRESHOLD, ZONES, ZONE_NAMES,
    backtest, build_snapshots, campus_series, complete_slots, forecast_profile,
    load_observations,
)
from charts import ev_trend, forecast_chart, occupancy_trend, pass_mix, weekday_heatmap

APP_DIR = Path(__file__).parent
REPLAY_SECONDS = 5

st.set_page_config(
    page_title="ChristPark | Campus Parking & EV Analytics",
    page_icon="🅿️",
    layout="wide",
    initial_sidebar_state="auto",
)
st.html(APP_DIR / "style.css")


@st.cache_data
def get_data():
    raw, readings = load_observations()
    return raw, readings, build_snapshots(readings)


@st.cache_data
def get_backtest(history, zones):
    return backtest(history, zones)


def format_slot(slot):
    return slot.strftime("%d %b %Y · %H:%M")


def metric_grid(metrics):
    cards = "".join(f"""
        <div class="cp-metric {escape(tone)}">
            <div class="cp-metric-label">{escape(label)}</div>
            <div class="cp-metric-value">{escape(value)}</div>
            <div class="cp-metric-detail">{escape(detail)}</div>
        </div>
    """ for label, value, detail, tone in metrics)
    st.html(f'<div class="cp-metric-grid">{cards}</div>')


def chart(figure):
    st.altair_chart(figure, width="stretch", theme=None)


def chart_key(items):
    labels = "".join(
        f'<span><i class="{color}"></i>{escape(label)}</span>' for color, label in items
    )
    st.html(f'<div class="cp-key">{labels}</div>')


def zone_status(snapshot):
    rows = []
    for zone in ZONES:
        if zone.name not in snapshot.index:
            continue
        item = snapshot.loc[zone.name]
        pct = item["occupancy_pct"]
        tone = "busy" if pct >= WATCH_THRESHOLD else "open"
        rows.append(f"""
            <div class="cp-zone">
              <div class="cp-zone-heading">
                <strong>{escape(zone.name)}</strong><strong>{pct:.0f}%</strong>
              </div>
              <div class="cp-meter {tone}" role="meter" aria-label="{escape(zone.name)} occupancy"
                   aria-valuemin="0" aria-valuemax="100" aria-valuenow="{pct:.1f}">
                <span style="width:{pct:.2f}%"></span>
              </div>
              <div class="cp-zone-detail">
                <span>{escape(zone.kind)}</span>
                <span>{item["available"]:.0f} of {zone.capacity} free</span>
              </div>
            </div>
        """)
    st.html(f'<div class="cp-zones">{"".join(rows)}</div>')


def show_snapshot(snapshots, series, dates, replay):
    slots = series["slot"]
    if replay:
        step = int((monotonic() - st.session_state["replay_started"]) / REPLAY_SECONDS)
        selected_slot = slots.iloc[step % len(slots)]
    else:
        # Prefer the midday reading on the latest day in the selected window.
        last_day = slots.loc[slots.dt.normalize().eq(slots.max().normalize())]
        midday = last_day.dt.normalize().max() + pd.Timedelta(hours=12)
        default_slot = last_day.loc[(last_day - midday).abs().idxmin()]
        if st.session_state.get("snapshot_slot") not in set(slots):
            st.session_state["snapshot_slot"] = default_slot
        selected_slot = st.select_slider(
            "Snapshot time", options=slots.tolist(), format_func=format_slot,
            key="snapshot_slot",
        )

    subset = snapshots.loc[snapshots["slot"].eq(selected_slot)].set_index("zone")
    current = series.loc[series["slot"].eq(selected_slot)].iloc[0]
    watch = subset["occupancy_pct"].ge(WATCH_THRESHOLD).sum()

    if replay:
        st.html(f'<p class="cp-replay">● Replaying · {format_slot(selected_slot)} · '
                f'Advances every {REPLAY_SECONDS} seconds</p>')

    metric_grid([
        ("Parking occupancy", f'{current["occupancy_pct"]:.1f}%',
         f'{current["occupied"]:,} occupied bays', "teal"),
        ("Available bays", f'{current["capacity"] - current["occupied"]:,}',
         f'of {current["capacity"]:,} demo parking bays', "teal"),
        ("EV ports available", f'{current["ports"] - current["active_ports"]:,}',
         f'{current["active_ports"]} of {current["ports"]} in use · simulated', "blue"),
        ("Zones at capacity risk", f"{watch} / {len(subset)}",
         f"At least {WATCH_THRESHOLD}% occupied", "gold"),
    ])

    trend, status = st.columns([1.75, 1], gap="medium")
    with trend, st.container(border=True):
        st.subheader("Occupancy over time")
        st.caption(f'{dates[0]:%d %b} – {dates[1]:%d %b %Y} · Complete snapshots across selected zones')
        daily = series.groupby("date", as_index=False)["occupancy_pct"].agg(
            mean_pct="mean", peak_pct="max"
        )
        chart(occupancy_trend(daily, WATCH_THRESHOLD))
        chart_key([("teal", "Daily average"), ("blue", "Daily peak"), ("gold", f"{WATCH_THRESHOLD}% watch threshold")])
    with status, st.container(border=True):
        st.subheader("Zone availability")
        st.caption(f"{format_slot(selected_slot)} · Source clock")
        zone_status(subset)


def overview(snapshots, series, dates, replay):
    snapshot_panel = st.fragment(show_snapshot, run_every=REPLAY_SECONDS if replay else None)
    snapshot_panel(snapshots, series, dates, replay)
    heatmap, passes = st.columns([1.15, 1], gap="medium")
    with heatmap, st.container(border=True):
        st.subheader("When parking fills up")
        st.caption("Average occupancy by weekday and half-hour")
        chart(weekday_heatmap(series))
    with passes, st.container(border=True):
        st.subheader("Who is parking")
        st.caption("Simulated pass mix by zone across the selected period")
        chart(pass_mix(snapshots))


def forecast(snapshots, zones):
    st.subheader("Occupancy forecast")
    st.caption("Estimate parking demand for a future day on the demo timeline.")
    last_date = snapshots["date"].max().date()
    start = last_date + pd.Timedelta(days=1)
    options = st.columns([1, 1, 1.4])
    with options[0]:
        day = st.date_input("Forecast date", value=start, min_value=start,
                            max_value=last_date + pd.Timedelta(days=30))
    with options[1]:
        zone = st.selectbox("Forecast zone", zones)
    with options[2]:
        adjustment = st.slider("Demand change", -30, 50, 0, step=5, format="%d%%",
                               help="Change relative to the baseline forecast.")

    profile = forecast_profile(snapshots, day, [zone])
    if profile.empty:
        st.info("The source has no earlier observations for this zone and weekday.")
        return
    factor = 1 + adjustment / 100
    for original, scenario in (("expected", "scenario_pct"), ("lower", "scenario_lower"),
                               ("upper", "scenario_upper")):
        profile[scenario] = (profile[original] * factor).clip(0, 100)
    profile["scenario_free"] = profile["capacity"] - np.rint(
        profile["scenario_pct"] / 100 * profile["capacity"]
    ).astype(int)

    peak = profile.loc[profile["scenario_pct"].idxmax()]
    watch = profile.loc[profile["scenario_pct"].ge(WATCH_THRESHOLD)]
    error, sample_count = get_backtest(snapshots, [zone])
    error_label = f"{error:.1f} pp" if error is not None else "—"
    metric_grid([
        ("Peak occupancy", f'{peak["scenario_pct"]:.1f}%', f'At {peak["time"]}', "teal"),
        ("Free bays at peak", f'{peak["scenario_free"]:,}', f'of {peak["capacity"]} demo bays', "teal"),
        ("High-demand slots", f"{len(watch)} / {len(profile)}", f"{WATCH_THRESHOLD}% occupied or above", "gold"),
        ("Holdout MAE", error_label, f"Based on {sample_count:,} zone snapshots", "blue"),
    ])

    with st.container(border=True):
        st.subheader(f"{zone} · {day:%A, %d %B %Y}")
        chart(forecast_chart(profile, zone, WATCH_THRESHOLD))
        chart_key([("teal", "Demand scenario"), ("blue", "Historical baseline"),
                   ("band", "Historical 10th–90th percentile"), ("gold", f"{WATCH_THRESHOLD}% watch threshold")])
    st.caption(
        "The baseline is the median occupancy for this weekday and time. The shaded range uses "
        "historical percentiles adjusted for the demand setting. The mean absolute error (MAE) uses "
        "the last seven recorded dates and a model fitted only to earlier data."
    )
    with st.expander("Forecast by half-hour"):
        table = profile[["time", "expected", "scenario_pct", "scenario_free", "samples"]].round(1)
        st.dataframe(table, hide_index=True, column_config={
            "time": "Time", "expected": "Baseline (%)", "scenario_pct": "Scenario (%)",
            "scenario_free": "Estimated free bays", "samples": "Historical samples",
        })


def ev_and_passes(snapshots, series, zones):
    st.subheader("EV charging & vehicle passes")
    st.caption("Simulated availability and pass allocations for the selected zones.")
    slot = st.select_slider(
        "EV and pass snapshot", options=series["slot"].tolist(),
        value=series["slot"].iloc[-1], format_func=format_slot,
    )
    current = snapshots.loc[snapshots["slot"].eq(slot)].copy()
    ports = current["ports"].sum()
    active = current["active_ports"].sum()
    detail = f"{active / ports:.0%} of installed ports active" if ports else "Selected zones have no EV ports"
    pass_metrics = [
        (f"{pass_type} passes", f'{current[pass_type].sum():,}', "Simulated vehicles parked", "teal")
        for pass_type in PASS_TYPES
    ]
    metric_grid([("Active charging ports", f"{active} / {ports}", detail, "blue"), *pass_metrics])

    charging, passes = st.columns([1.2, 1], gap="medium")
    with charging, st.container(border=True):
        st.subheader("EV port utilization")
        configured = snapshots.loc[snapshots["ports"].gt(0)].copy()
        if configured.empty:
            st.info("The selected zones have no simulated charging ports.")
        else:
            configured["ev_pct"] = configured["active_ports"] / configured["ports"] * 100
            daily = configured.groupby(["zone", "date"], as_index=False)["ev_pct"].mean()
            chart(ev_trend(daily, [zone for zone in zones if zone in set(daily["zone"])]))
    with passes, st.container(border=True):
        st.subheader("Vehicle passes by zone")
        category = st.selectbox("Pass category", ["All pass categories", *PASS_TYPES])
        columns = PASS_TYPES if category == "All pass categories" else [category]
        st.dataframe(current[["zone", *columns]], hide_index=True,
                     column_config={"zone": "Zone"}, width="stretch")

    with st.container(border=True):
        st.subheader("Charger availability by zone")
        current["free_ports"] = current["ports"] - current["active_ports"]
        current["status"] = np.select(
            [current["ports"].eq(0), current["free_ports"].eq(0)],
            ["No chargers", "All ports in use"], default="Ports available",
        )
        st.dataframe(current[["zone", "ports", "active_ports", "free_ports", "status"]],
                     hide_index=True, width="stretch", column_config={
                         "zone": "Zone", "ports": "Installed", "active_ports": "In use",
                         "free_ports": "Available", "status": "Status",
                     })


def data_view(raw, readings, snapshots, filtered):
    st.subheader("Data & methodology")
    st.markdown(
        "**Parking Birmingham** contains historical occupancy counts collected in Birmingham, UK. "
        "ChristPark groups those car parks into five demo campus zones and applies each group’s "
        "occupancy pattern to an illustrative capacity. Zone capacities, vehicle pass categories, "
        "and charger availability are simulated for this assignment."
    )
    st.markdown(f"[UCI Parking Birmingham dataset]({SOURCE_URL}) · "
                "Daniel Stolfi · DOI 10.24432/C51K5Z · CC BY 4.0")
    metric_grid([
        ("Original readings", f"{len(raw):,}", "UCI source rows", "teal"),
        ("Readings used", f"{len(readings):,}", "After cleaning and alignment", "teal"),
        ("Filtered readings", f"{len(filtered):,}", "With current zone and date filters", "blue"),
        ("Demo snapshots", f"{len(snapshots):,}", "Zone × half-hour rows across the dataset", "gold"),
    ])
    with st.expander("Cleaning, zone mapping and simulation"):
        st.markdown(
            "Duplicate readings and occupancy counts outside 0–capacity are removed. Readings are "
            "rounded to the nearest 30 minutes and restricted to 08:00–16:30. Within each time "
            "slot, each contributing source lot receives equal weight in its demo zone. Campus-wide "
            "charts use slots with a reading for every selected zone. Pass counts use the sample "
            "pass proportions configured per zone plus time and weekday adjustments. EV port "
            "occupancy uses a repeatable model based on parking occupancy and time of day."
        )
        st.dataframe(pd.DataFrame([
            {"Zone": zone.name, "Type": zone.kind, "Demo bays": zone.capacity, "Demo EV ports": zone.ports,
             "Source lot IDs": ", ".join(zone.source_ids)}
            for zone in ZONES
        ]), hide_index=True, width="stretch")
    st.subheader("Source readings")
    row_limit = st.selectbox("Preview rows", [100, 500, 1000])
    st.dataframe(filtered.head(row_limit), hide_index=True, width="stretch", column_config={
        "recorded_at": "Source timestamp", "zone": "Demo zone", "source_lot": "Birmingham lot ID",
        "source_capacity": "Source capacity", "source_occupied": "Source occupied", "slot": "Aligned slot",
        "source_occupancy": st.column_config.NumberColumn("Source occupied fraction", format="%.3f"),
    })
    downloads = st.columns(2)
    downloads[0].download_button("Download filtered source CSV", filtered.to_csv(index=False),
                                 "christpark-filtered-readings.csv", "text/csv", on_click="ignore")
    downloads[1].download_button("Download original dataset ZIP", DATA_PATH.read_bytes(),
                                 DATA_PATH.name, "application/zip", on_click="ignore")


def hero():
    st.html("""
      <div class="cp-hero">
        <div class="cp-hero-content">
          <p class="cp-eyebrow">CAMPUS MOBILITY ANALYTICS</p>
          <h1>ChristPark<span>.</span></h1>
          <p class="cp-intro">Smart Campus Parking &amp; EV Charging</p>
        </div>
        <div class="cp-source">
          <span class="cp-source-state"><i></i> Historical demo</span>
          <span>UCI Parking Birmingham</span>
        </div>
      </div>
    """)


def sidebar(snapshots, view):
    first, last = snapshots["date"].min().date(), snapshots["date"].max().date()
    with st.sidebar:
        st.html('<div class="cp-brand"><span aria-hidden="true">P</span> ChristPark</div>')
        st.subheader("Filters")
        zone_filter = st.multiselect("Parking zones", ZONE_NAMES, placeholder="All campus zones")
        zones = [zone for zone in ZONE_NAMES if zone in zone_filter] if zone_filter else ZONE_NAMES
        replay = False
        dates = (first, last)
        forecasting = view == "Forecast"
        period = st.selectbox(
            "History window", ["Last 14 recorded days", "Last 7 recorded days", "All dates", "Custom"],
            disabled=forecasting, help="The forecast uses all eligible historical readings.",
        )
        days = snapshots["date"].drop_duplicates().sort_values()
        if period == "Last 14 recorded days":
            dates = (days.iloc[-14].date(), last)
        elif period == "Last 7 recorded days":
            dates = (days.iloc[-7].date(), last)
        elif period == "Custom":
            dates = st.date_input("Source date range", (first, last), min_value=first, max_value=last,
                                  disabled=forecasting)
        if view == "Overview":
            st.divider()
            replay = st.toggle("Auto-play snapshots", key="replay")
            if replay:
                restart = st.button("Restart replay")
                if "replay_started" not in st.session_state or restart:
                    st.session_state["replay_started"] = monotonic()
            else:
                st.session_state.pop("replay_started", None)
        st.divider()
        st.caption(f"Source coverage\n\n{first:%d %b} – {last:%d %b %Y}")
        st.caption("Historical parking readings with simulated campus capacities, passes and EV charging.")
    return zones, dates, replay


def main():
    raw, readings, snapshots = get_data()
    hero()
    view = st.segmented_control(
        "Dashboard view", ["Overview", "Forecast", "EV & Passes", "Data"],
        default="Overview", required=True, label_visibility="collapsed", key="view",
    )
    zones, dates, replay = sidebar(snapshots, view)
    if view == "Forecast":
        forecast(snapshots, zones)
        return
    if not dates or len(dates) != 2:
        st.info("Select both a start date and an end date.")
        return
    start, end = map(pd.Timestamp, dates)
    if view == "Data":
        filtered = readings.loc[readings["zone"].isin(zones) & readings["slot"].dt.normalize().between(start, end)]
        data_view(raw, readings, snapshots, filtered)
        return

    window = snapshots.loc[snapshots["date"].between(start, end)]
    available = complete_slots(window, zones)
    if available.empty:
        st.info("No complete parking snapshots match these dates and zones.")
        return
    series = campus_series(available)
    if view == "Overview":
        overview(available, series, dates, replay)
    else:
        ev_and_passes(available, series, zones)


if __name__ == "__main__":
    main()
