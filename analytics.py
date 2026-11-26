"""Prepare public parking observations and generate ChristPark demo metrics."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DATA_PATH = Path(__file__).parent / "data" / "parking-birmingham.zip"
SOURCE_URL = "https://archive.ics.uci.edu/dataset/482/parking%2Bbirmingham"
WATCH_THRESHOLD = 85
PASS_TYPES = ["Student", "Faculty", "Visitor"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


@dataclass(frozen=True)
class Zone:
    name: str
    kind: str
    capacity: int
    ports: int
    pass_mix: tuple[float, float, float]
    source_ids: tuple[str, ...]


ZONES = (
    Zone("Central Block B1", "Basement", 160, 12, (.27, .65, .08), (
        "BHMBCCSNH01", "BHMBRCBRG01", "BHMEURBRD01", "BHMMBMMBX01",
        "BHMNCPLDH01", "Others-CCCPS135a",
    )),
    Zone("Central Block B2", "Basement", 132, 8, (.73, .22, .05), (
        "BHMBRCBRG02", "BHMNCPHST01", "BHMNCPNHS01", "BHMNCPNST01",
        "Others-CCCPS133", "Others-CCCPS8",
    )),
    Zone("Main Gate", "Open-air", 96, 4, (.67, .22, .11), (
        "BHMBCCTHL01", "BHMEURBRD02", "BHMNCPRAN01", "Broad Street",
        "Others-CCCPS105a", "Shopping",
    )),
    Zone("South Gate", "Open-air", 88, 0, (.76, .17, .07), (
        "BHMBCCMKT01", "BHMBRCBRG03", "BHMNCPPLS01", "NIA Car Parks",
        "NIA North", "Others-CCCPS119a",
    )),
    Zone("Visitor Lot", "Open-air", 64, 6, (.10, .12, .78), (
        "BHMBCCPST01", "BHMBRTARC01", "Bull Ring", "NIA South",
        "Others-CCCPS202", "Others-CCCPS98",
    )),
)
ZONE_NAMES = [zone.name for zone in ZONES]
SOURCE_TO_ZONE = {
    source_id: zone.name for zone in ZONES for source_id in zone.source_ids
}
SLOT_LABELS = [
    f"{minute // 60:02d}:{minute % 60:02d}" for minute in range(480, 991, 30)
]


def load_observations():
    raw = pd.read_csv(DATA_PATH)
    raw["LastUpdated"] = pd.to_datetime(raw["LastUpdated"], errors="coerce")
    valid = raw.dropna().drop_duplicates()
    valid = valid.loc[
        valid["Capacity"].gt(0) & valid["Occupancy"].between(0, valid["Capacity"])
    ].rename(columns={
        "SystemCodeNumber": "source_lot",
        "LastUpdated": "recorded_at",
        "Capacity": "source_capacity",
        "Occupancy": "source_occupied",
    })
    valid["slot"] = valid["recorded_at"].dt.round("30min")
    valid["zone"] = valid["source_lot"].map(SOURCE_TO_ZONE)
    valid = valid.loc[
        valid["zone"].notna() & valid["slot"].dt.strftime("%H:%M").isin(SLOT_LABELS)
    ].copy()
    valid["source_occupancy"] = valid["source_occupied"] / valid["source_capacity"]
    return raw, valid.sort_values(["recorded_at", "source_lot"])


def build_snapshots(readings):
    """Pool source-lot occupancy proportions before applying demo capacities."""
    per_lot = readings.groupby(["zone", "slot", "source_lot"])[
        "source_occupancy"
    ].mean()
    pooled = per_lot.groupby(["zone", "slot"]).mean()
    frames = []
    for zone_number, zone in enumerate(ZONES):
        frame = pooled.loc[zone.name].rename("source_ratio").reset_index()
        frame["zone"] = zone.name
        frame["capacity"] = zone.capacity
        frame["occupied"] = np.rint(frame.pop("source_ratio") * zone.capacity).astype(int)
        frame["available"] = frame["capacity"] - frame["occupied"]
        frame["occupancy_pct"] = frame["occupied"] / frame["capacity"] * 100
        frame["ports"] = zone.ports

        hours = frame["slot"].dt.hour + frame["slot"].dt.minute / 60
        minute = (hours * 60).astype(int)
        day = frame["slot"].dt.dayofyear
        weights = np.tile(zone.pass_mix, (len(frame), 1))
        weights[:, 0] *= np.where(frame["slot"].dt.dayofweek < 5, 1.0, .64)
        weights[:, 2] *= 1 + .20 * np.sin((hours - 10) / 2)
        weights /= weights.sum(axis=1, keepdims=True)
        occupied = frame["occupied"].to_numpy()
        frame["Student"] = np.rint(occupied * weights[:, 0]).astype(int)
        frame["Faculty"] = np.minimum(
            np.rint(occupied * weights[:, 1]).astype(int), occupied - frame["Student"]
        )
        frame["Visitor"] = occupied - frame["Student"] - frame["Faculty"]

        charging_load = (
            .64 * frame["occupancy_pct"] / 100
            + .18 * np.exp(-((hours - 12.5) / 2.6) ** 2)
            + .10 * np.sin(day * 1.23 + minute / 120 + zone_number)
        )
        frame["active_ports"] = np.minimum(
            np.rint(zone.ports * charging_load.clip(0, 1)).astype(int), occupied
        )
        frame["date"] = frame["slot"].dt.normalize()
        frame["time"] = frame["slot"].dt.strftime("%H:%M")
        frame["weekday"] = frame["slot"].dt.dayofweek
        frames.append(frame)
    return pd.concat(frames, ignore_index=True).sort_values(["slot", "zone"])


def complete_slots(snapshots, zones):
    """Use synchronized snapshots so a missing zone cannot look like free bays."""
    selected = snapshots.loc[snapshots["zone"].isin(zones)]
    coverage = selected.groupby("slot")["zone"].transform("size")
    return selected.loc[coverage.eq(len(zones))]


def campus_series(snapshots):
    series = snapshots.groupby("slot", as_index=False)[
        ["occupied", "capacity", "ports", "active_ports", *PASS_TYPES]
    ].sum()
    series["occupancy_pct"] = series["occupied"] / series["capacity"] * 100
    series["ev_pct"] = (series["active_ports"] / series["ports"] * 100).fillna(0)
    series["date"] = series["slot"].dt.normalize()
    return series


def forecast_profile(history, day, zone_names):
    """Estimate each zone from matching weekday and clock-time observations."""
    horizon = pd.Timestamp(day).normalize()
    eligible = history.loc[history["date"].lt(horizon) & history["zone"].isin(zone_names)]
    matches = eligible.loc[eligible["weekday"].eq(horizon.dayofweek)]
    keys = ["zone", "time"]
    profile = matches.groupby(keys)["occupancy_pct"].agg(
        expected="median",
        lower=lambda values: values.quantile(.1),
        upper=lambda values: values.quantile(.9),
        samples="size",
    )
    result = pd.MultiIndex.from_product([zone_names, SLOT_LABELS], names=keys).to_frame(index=False)
    result = result.join(profile, on=keys).dropna(subset=["expected"])
    result["slot"] = pd.to_datetime(horizon.strftime("%Y-%m-%d") + " " + result["time"])
    result["capacity"] = result["zone"].map({zone.name: zone.capacity for zone in ZONES})
    return result


def backtest(history, zone_names):
    """Evaluate the weekday profile against the last seven recorded dates."""
    dates = history["date"].drop_duplicates().sort_values()
    if len(dates) < 14:
        return None, 0
    holdout = dates.iloc[-7:]
    train = history.loc[history["date"].lt(holdout.iloc[0])]
    actual = history.loc[history["date"].isin(holdout) & history["zone"].isin(zone_names)]
    predictions = pd.concat([forecast_profile(train, day, zone_names) for day in holdout])
    aligned = actual.merge(predictions[["zone", "slot", "expected"]], on=["zone", "slot"])
    errors = (aligned["occupancy_pct"] - aligned["expected"]).abs()
    return (float(errors.mean()), len(errors)) if len(errors) else (None, 0)
