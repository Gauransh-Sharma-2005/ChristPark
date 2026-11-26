"""Charts shared by the ChristPark dashboard views."""

import altair as alt

from analytics import DAYS, PASS_TYPES, SLOT_LABELS

TEAL = "#52e7c2"
BLUE = "#7cabff"
GOLD = "#ffca78"
TEXT = "#aabbd0"
GRID = "#24384c"
ZONE_COLORS = [TEAL, BLUE, GOLD, "#be9bfd", "#f38a9a"]


def finish(chart, height):
    return (
        chart.properties(height=height, background="transparent")
        .configure_view(stroke=None)
        .configure_axis(
            domain=False, gridColor=GRID, tickColor=GRID, labelColor=TEXT,
            titleColor=TEXT, labelFontSize=12, titleFontSize=12, labelPadding=9,
        )
        .configure_legend(labelColor=TEXT, titleColor=TEXT, labelFontSize=12)
    )


def percent_axis():
    return alt.Axis(values=[0, 25, 50, 75, 100], labelExpr="datum.value + '%'")


def occupancy_trend(daily, threshold):
    base = alt.Chart(daily).encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", tickCount=7, grid=False))
    )
    scale = alt.Scale(domain=[0, 100])
    average = alt.Y("mean_pct:Q", title=None, scale=scale, axis=percent_axis())
    area = base.mark_area(
        color=alt.Gradient(
            gradient="linear", x1=0, x2=0, y1=0, y2=1,
            stops=[alt.GradientStop(color="#258a7b", offset=0),
                   alt.GradientStop(color="#122435", offset=1)],
        ),
        opacity=.65,
    ).encode(y=average)
    line = base.mark_line(color=TEAL, strokeWidth=3, point={"size": 36, "filled": True}).encode(
        y=average,
        tooltip=[
            alt.Tooltip("date:T", title="Day", format="%d %b %Y"),
            alt.Tooltip("mean_pct:Q", title="Average occupied (%)", format=".1f"),
            alt.Tooltip("peak_pct:Q", title="Peak occupied (%)", format=".1f"),
        ],
    )
    peak = base.mark_line(color=BLUE, strokeDash=[4, 4], strokeWidth=2).encode(
        y=alt.Y("peak_pct:Q", title=None, scale=scale, axis=percent_axis())
    )
    target = alt.Chart(alt.Data(values=[{"threshold": threshold}])).mark_rule(
        color=GOLD, strokeDash=[4, 5], opacity=.7
    ).encode(y="threshold:Q")
    return finish(area + line + peak + target, 255)


def weekday_heatmap(slots):
    data = slots.assign(
        day=slots["slot"].dt.dayofweek.map(dict(enumerate(DAYS))),
        time=slots["slot"].dt.strftime("%H:%M"),
    ).groupby(["day", "time"], as_index=False)["occupancy_pct"].mean()
    chart = alt.Chart(data).mark_rect(cornerRadius=3, stroke="#122130", strokeWidth=2).encode(
        x=alt.X("time:O", title=None, sort=SLOT_LABELS, axis=alt.Axis(
            values=SLOT_LABELS[::4], labelAngle=0, ticks=False
        )),
        y=alt.Y("day:O", title=None, sort=DAYS, axis=alt.Axis(ticks=False)),
        color=alt.Color(
            "occupancy_pct:Q", title="Occupied (%)",
            scale=alt.Scale(domain=[0, 100], range=["#1e344e", "#247f84", TEAL, GOLD]),
            legend=alt.Legend(orient="bottom", gradientLength=150, values=[0, 50, 100]),
        ),
        tooltip=["day:N", "time:N", alt.Tooltip("occupancy_pct:Q", title="Average occupied (%)", format=".1f")],
    )
    return finish(chart, 200)


def pass_mix(snapshots):
    data = snapshots.groupby("zone", sort=False)[PASS_TYPES].mean().reset_index().melt(
        id_vars="zone", var_name="pass_type", value_name="vehicles"
    )
    chart = alt.Chart(data).mark_bar(cornerRadius=3).encode(
        x=alt.X("vehicles:Q", title="Average vehicles per snapshot", stack="zero"),
        y=alt.Y("zone:N", title=None, sort=None),
        color=alt.Color("pass_type:N", title=None, scale=alt.Scale(
            domain=PASS_TYPES, range=[TEAL, BLUE, GOLD]
        ), legend=alt.Legend(orient="bottom")),
        order=alt.Order("pass_type:N"),
        tooltip=[alt.Tooltip("zone:N", title="Zone"), alt.Tooltip("pass_type:N", title="Pass"),
                 alt.Tooltip("vehicles:Q", title="Average vehicles", format=".1f")],
    )
    return finish(chart, 215)


def ev_trend(daily, zone_names):
    chart = alt.Chart(daily).mark_line(strokeWidth=2.5, point=True).encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", tickCount=8, grid=False)),
        y=alt.Y("ev_pct:Q", title="Active ports (%)", scale=alt.Scale(domain=[0, 100]), axis=percent_axis()),
        color=alt.Color("zone:N", title=None, scale=alt.Scale(
            domain=zone_names, range=ZONE_COLORS[:len(zone_names)]
        ), legend=alt.Legend(orient="bottom")),
        tooltip=[alt.Tooltip("date:T", title="Day", format="%d %b %Y"), alt.Tooltip("zone:N", title="Zone"),
                 alt.Tooltip("ev_pct:Q", title="Average active (%)", format=".1f")],
    )
    return finish(chart, 275)


def forecast_chart(profile, zone, threshold):
    base = alt.Chart(profile).encode(x=alt.X(
        "time:O", title="Time of day", sort=SLOT_LABELS,
        axis=alt.Axis(labelAngle=0, values=SLOT_LABELS[::2], grid=False),
    ))
    scale = alt.Scale(domain=[0, 100])
    interval = base.mark_area(color=TEAL, opacity=.20).encode(
        y=alt.Y("scenario_lower:Q", title="Occupied bays (%)", scale=scale, axis=percent_axis()),
        y2="scenario_upper:Q",
    )
    baseline = base.mark_line(strokeDash=[4, 4], color=BLUE, opacity=.85).encode(y="expected:Q")
    expected = base.mark_line(color=TEAL, strokeWidth=3, point={"filled": True, "size": 42}).encode(
        y="scenario_pct:Q",
        tooltip=[
            alt.Tooltip("time:O", title="Time"), alt.Tooltip("expected:Q", title="Baseline (%)", format=".1f"),
            alt.Tooltip("scenario_pct:Q", title="Scenario (%)", format=".1f"),
            alt.Tooltip("scenario_free:Q", title="Estimated free bays"),
            alt.Tooltip("samples:Q", title="Matching observations"),
        ],
    )
    watch = alt.Chart(alt.Data(values=[{"threshold": threshold}])).mark_rule(
        color=GOLD, strokeDash=[5, 5]
    ).encode(y="threshold:Q")
    return finish(interval + baseline + expected + watch, 310)
