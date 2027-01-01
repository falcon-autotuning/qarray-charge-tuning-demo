#!/usr/bin/env python3
"""Render Fish Viewer HDF5Adapter JSON measurements as a publication figure.

Inputs are JSON objects produced by HDF5Adapter::toJson/fromFile, one per
measurement. This deliberately does not reinterpret Falcon's HDF5 schema.
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def parse_array(value, context):
    """Read Fish Viewer comma-separated FArray serialization."""
    if isinstance(value, str):
        parts = value.split(",") if value else []
        try:
            return np.array([float(x.strip()) for x in parts], dtype=float)
        except ValueError as exc:
            raise ValueError(f"{context}: invalid numeric array") from exc
    if isinstance(value, list):
        try:
            return np.asarray(value, dtype=float).reshape(-1)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"{context}: invalid numeric array") from exc
    raise ValueError(f"{context}: expected comma-separated string or list")


def ordered_domains(measurement):
    dims = measurement.get("domains", {})
    if set(dims) != {"dim0"}:
        raise ValueError("Only 1D coupled sweeps (domains.dim0) are supported")
    domain = dims["dim0"]
    labels = domain.get("labels", {})
    order = domain.get("label_order", list(labels))
    if len(order) != len(set(order)) or set(order) != set(labels):
        raise ValueError("Invalid or incomplete domain label_order")
    return [(key, labels[key]) for key in order]


def load_measurement(path, selected_channels):
    with path.open(encoding="utf-8") as f:
        obj = json.load(f)
    dimensions = obj.get("dimensions", {})
    if set(dimensions) != {"dim0"}:
        raise ValueError(f"{path}: expected exactly one sweep dimension")
    length = dimensions["dim0"]
    if isinstance(length, dict):
        length = length.get("int")
    if not isinstance(length, int) or length < 2:
        raise ValueError(f"{path}: invalid dim0 length: {length}")
    ranges = obj.get("ranges", {})
    channels = selected_channels or list(ranges)
    if not channels:
        raise ValueError(f"{path}: no measured channels")
    traces = {}
    for name in channels:
        if name not in ranges:
            raise ValueError(
                f"{path}: missing measured channel {name!r}; available: {list(ranges)}"
            )
        record = ranges[name]
        data = parse_array(record["data"], f"{path}:{name}")
        if len(data) != length:
            raise ValueError(f"{path}:{name}: {len(data)} samples, expected {length}")
        traces[name] = (data, record.get("unit", ""))
    domains = ordered_domains(obj)
    for key, item in domains:
        if not all(
            isinstance(item.get(k), (int, float)) and math.isfinite(item[k])
            for k in ("start", "stop")
        ):
            raise ValueError(f"{path}: invalid sweep bounds for {key}")
    return {
        "path": path,
        "traces": traces,
        "domains": domains,
        "length": length,
        "title": obj.get("measurement_title", ""),
    }


def gate_label(key, domain):
    return domain.get("connection") or key


def acquisition_bounds(key, domain):
    """
    Return the voltage endpoints in acquisition order.

    Falcon's increasing metadata determines whether the
    coupled domain is traversed forward or backward.

    increasing=True:
        start -> stop

    increasing=False:
        stop -> start

    increasing=None:
        Preserve the original domain ordering because
        the acquisition direction is unspecified.
    """

    start = domain["start"]
    stop = domain["stop"]

    increasing = domain.get("increasing")

    if increasing is True:
        return start, stop

    if increasing is False:
        return stop, start

    if increasing is not None:
        raise ValueError(f"Invalid increasing value for {key}: {increasing!r}")

    # Direction was not explicitly recorded.
    return start, stop


def format_gate_parts(key, domain, digits):
    start, stop = acquisition_bounds(key, domain)

    unit = domain.get("unit", "V")

    # Convert voltage endpoints to mV.
    if unit == "V":
        start *= 1000
        stop *= 1000
        unit = "mV"

    elif unit in ("uV", "µV"):
        start /= 1000
        stop /= 1000
        unit = "mV"

    label_part = f"<b>{gate_label(key, domain)}:</b>"
    start_part = f"{start:.{digits}f}"
    stop_part = f"{stop:.{digits}f}"

    return label_part, start_part, stop_part, unit


def build_figure(measurements, args):
    n = len(measurements)
    if not n:
        raise ValueError("No measurements supplied")
    names = list(measurements[0]["traces"])
    for m in measurements:
        if list(m["traces"]) != names:
            raise ValueError(
                f"{m['path']}: channel labels/order differ; use --channels"
            )
    units = {unit for m in measurements for _, unit in m["traces"].values()}
    if len(units) != 1:
        raise ValueError(
            f"Cannot overlay channels with different units: {sorted(units)}"
        )
    unit = next(iter(units))

    # One global vertical span, but independently centered around each
    # measurement's combined channel extrema. No amplitude normalization.
    extrema = []
    for m in measurements:
        finite = [values[np.isfinite(values)] for values, _ in m["traces"].values()]
        finite = [values for values in finite if values.size]
        if not finite:
            raise ValueError(f"{m['path']}: all selected channel samples are nonfinite")
        low = min(float(np.min(v)) for v in finite)
        high = max(float(np.max(v)) for v in finite)
        extrema.append((low, high))
    largest_span = max(high - low for low, high in extrema)
    if largest_span <= 0:
        largest_span = max(max(abs(lo), abs(hi)) for lo, hi in extrema) * 0.1 or 1.0
    window_span = largest_span * 1.12

    width = args.width
    height = args.height or (330 + n * (112 if n > 6 else 155))
    fig = make_subplots(
        rows=n, cols=1, shared_xaxes=True, vertical_spacing=0.012 if n > 6 else 0.026
    )
    palette = ["#2166ac", "#b35806", "#238b45", "#7b3294", "#c51b7d", "#555555"]
    tickvals = [0, 0.2, 0.4, 0.6, 0.8, 1]
    for i, (m, (low, high)) in enumerate(zip(measurements, extrema), start=1):
        x = np.linspace(0.0, 1.0, m["length"])
        peak_x, peak_y, peak_names = [], [], []

        for j, (name, (values, _)) in enumerate(m["traces"].items()):
            fig.add_trace(
                go.Scatter(
                    x=x,
                    y=values,
                    mode="lines",
                    name=name,
                    legendgroup=name,
                    showlegend=(i == 1),
                    line={"color": palette[j % len(palette)], "width": 1.8},
                    connectgaps=False,
                    hovertemplate=f"{name}<br>t=%{{x:.3f}}<br>value=%{{y:.5g}}<extra></extra>",
                ),
                row=i,
                col=1,
            )

            # Locate the single peak for each trace on odd rows (M1, M3, M5, ...)
            if i % 2 == 1:
                finite_mask = np.isfinite(values)
                if np.any(finite_mask):
                    # Find the index of the largest absolute deviation, ignoring NaNs
                    safe_abs = np.where(finite_mask, np.abs(values), -np.inf)
                    peak_idx = int(np.argmax(safe_abs))
                    peak_x.append(x[peak_idx])
                    # Plot on the actual signed value, not abs(values)
                    peak_y.append(values[peak_idx])
                    peak_names.append(name)

        # Plot all collected peak markers for this row as a single scatter trace
        if peak_x:
            fig.add_trace(
                go.Scatter(
                    x=peak_x,
                    y=peak_y,
                    mode="markers",
                    name="Charge Transisition",
                    legendgroup="Peak",
                    showlegend=(i == 1),
                    marker={
                        "symbol": "x-thin",
                        "color": "#d62728",
                        "size": 7,
                        "line": {"width": 1.5, "color": "#d62728"},
                    },
                    customdata=peak_names,
                    hovertemplate="%{customdata} peak<br>t=%{x:.3f}<br>value=%{y:.5g}<extra></extra>",
                ),
                row=i,
                col=1,
            )
        center = (low + high) / 2
        fig.update_yaxes(
            row=i,
            col=1,
            range=[center - window_span / 2, center + window_span / 2],
            showline=True,
            linewidth=1.5,
            linecolor="#252525",
            ticks="outside",
            tickwidth=1.5,
            ticklen=5,
            tickfont={"size": 10},
            nticks=3,
            showgrid=False,
            zeroline=False,
            automargin=False,
        )
        fig.update_xaxes(
            row=i,
            col=1,
            range=[0, 1],
            tickmode="array",
            tickvals=tickvals,
            ticktext=["0", "0.2", "0.4", "0.6", "0.8", "1"],
            tickfont={"size": 10},
            ticks="outside",
            tickwidth=1.5,
            ticklen=5,
            showline=True,
            linewidth=1.5,
            linecolor="#252525",
            showgrid=False,
            zeroline=False,
        )

    fig.update_xaxes(
        title_text="Normalized sweep position, t",
        row=n,
        col=1,
        title_font={"size": 12},
        title_standoff=9,
    )
    fig.update_layout(
        width=width,
        height=height,
        paper_bgcolor="white",
        plot_bgcolor="white",
        font={"family": args.font, "size": 10, "color": "#252525"},
        margin={"l": 115, "r": 30, "t": 56, "b": 112},
        legend={
            "orientation": "h",
            "x": (0.045 + args.plot_fraction) / 2,
            "xanchor": "center",
            "y": -0.105,
            "yanchor": "top",
            "font": {"size": 11},
            "bgcolor": "rgba(255,255,255,0)",
        },
    )

    for i, m in enumerate(measurements, start=1):
        xaxis_name = "xaxis" + (str(i) if i > 1 else "")
        yaxis_name = "yaxis" + (str(i) if i > 1 else "")
        fig.layout[xaxis_name].domain = [0.045, args.plot_fraction]
        ydomain = fig.layout[yaxis_name].domain
        mid = (ydomain[0] + ydomain[1]) / 2
        fig.add_annotation(
            xref="paper",
            yref="paper",
            x=0.0,
            y=ydomain[1],
            yanchor="top",
            text=f"<b>M{i}</b>",
            showarrow=False,
            xanchor="left",
            font={"size": 12},
        )

        # Add a light grey divider line in the gap below row i (for all rows except the last)
        if i < n:
            next_yaxis_name = "yaxis" + str(i + 1)
            next_ydomain = fig.layout[next_yaxis_name].domain
            # Midpoint between the bottom of plot i and the top of plot i+1
            y_divider = (ydomain[0] + next_ydomain[1]) / 2

            fig.add_shape(
                type="line",
                xref="paper",
                yref="paper",
                x0=0.0,
                x1=0.9,  # Ends near the right edge of the figure
                y0=y_divider,
                y1=y_divider,
                line={
                    "color": "#d9d9d9",  # Light grey
                    "width": 1,
                },
            )

        domains = m["domains"]
        # Four gates: one compact column. Eight gates: two columns of four.
        columns_count = 1 if len(domains) <= 4 else 2
        per_column = math.ceil(len(domains) / columns_count)
        columns = [
            domains[k * per_column : (k + 1) * per_column] for k in range(columns_count)
        ]
        region_start = args.plot_fraction + 0.025
        # Use 0.96 instead of 1.0 to pull the right column slightly inward and tighten cell width
        region_width = 0.96 - region_start

        # Calculate horizontal spacing proportional to character count and font size
        char_w = (args.gate_font_size * 0.58) / width
        num_width = (
            args.digits + 5
        ) * char_w  # Fits sign + up to 3 integer digits + decimal
        arrow_half_w = 1.4 * char_w

        for col, group in enumerate(columns):
            col_width = region_width / columns_count
            x_colon = region_start + (col + 0.30) * col_width
            x_arrow = x_colon + num_width + arrow_half_w
            x_unit = x_arrow + arrow_half_w + num_width

            for j, (key, domain) in enumerate(group):
                step = min(
                    (ydomain[1] - ydomain[0]) / max(per_column, 1),
                    0.023 if n <= 6 else 0.013,
                )
                y = mid + ((len(group) - 1) / 2 - j) * step
                label_part, start_part, stop_part, unit_part = format_gate_parts(
                    key, domain, args.digits
                )

                # 1. Gate label + colon (right-aligned to x_colon)
                fig.add_annotation(
                    xref="paper",
                    yref="paper",
                    x=x_colon,
                    y=y,
                    text=label_part,
                    showarrow=False,
                    xanchor="right",
                    yanchor="middle",
                    font={"size": args.gate_font_size},
                )
                # 2. Start value (right-aligned just before the arrow)
                fig.add_annotation(
                    xref="paper",
                    yref="paper",
                    x=x_arrow - arrow_half_w,
                    y=y,
                    text=start_part,
                    showarrow=False,
                    xanchor="right",
                    yanchor="middle",
                    font={"size": args.gate_font_size},
                )
                # 3. Arrow (centered at x_arrow)
                fig.add_annotation(
                    xref="paper",
                    yref="paper",
                    x=x_arrow,
                    y=y,
                    text="→",
                    showarrow=False,
                    xanchor="center",
                    yanchor="middle",
                    font={"size": args.gate_font_size},
                )
                # 4. Stop value (right-aligned just before the unit)
                fig.add_annotation(
                    xref="paper",
                    yref="paper",
                    x=x_unit - (0.5 * char_w),
                    y=y,
                    text=stop_part,
                    showarrow=False,
                    xanchor="right",
                    yanchor="middle",
                    font={"size": args.gate_font_size},
                )
                # 5. Unit (left-aligned at x_unit)
                fig.add_annotation(
                    xref="paper",
                    yref="paper",
                    x=x_unit,
                    y=y,
                    text=unit_part,
                    showarrow=False,
                    xanchor="left",
                    yanchor="middle",
                    font={"size": args.gate_font_size},
                )
    fig.add_annotation(
        xref="paper",
        yref="paper",
        x=(args.plot_fraction + 0.025 + 0.96)
        / 2,  # Matches the exact center of the gate region
        y=1.027,
        text="<b>Control trajectory</b> (start → stop)",
        showarrow=False,
        font={"size": 15},
        xanchor="center",
    )
    fig.add_annotation(
        xref="paper",
        yref="paper",
        x=-0.06,
        y=0.5,
        text=f"Measured response ({unit})" if unit else "Measured response",
        textangle=-90,
        showarrow=False,
        font={"size": 15},
    )
    return fig


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "inputs",
        nargs="+",
        type=Path,
        help="Ordered HDF5Adapter JSON measurement files",
    )
    p.add_argument("-o", "--output", type=Path, required=True, help="Output PDF path")
    p.add_argument("--html", type=Path, help="Optional standalone interactive HTML")
    p.add_argument(
        "--channels", nargs="+", help="Measured range names to overlay, in legend order"
    )
    p.add_argument(
        "--width", type=int, default=1100, help="Figure width in Plotly pixels"
    )
    p.add_argument("--height", type=int, help="Figure height in Plotly pixels")
    p.add_argument(
        "--plot-fraction",
        type=float,
        default=0.62,
        help="Right edge of plot area (paper fraction)",
    )
    p.add_argument("--digits", type=int, default=2, help="Gate endpoint decimal places")
    p.add_argument("--gate-font-size", type=int, default=11)
    p.add_argument("--font", default="DejaVu Serif")
    args = p.parse_args()
    if not 0.3 <= args.plot_fraction <= 0.7:
        p.error("--plot-fraction must be between 0.3 and 0.7")
    if args.width < 600 or (args.height is not None and args.height < 300):
        p.error("Figure dimensions are too small")
    if not 0 <= args.digits <= 9:
        p.error("--digits must be 0..9")
    measurements = [load_measurement(path, args.channels) for path in args.inputs]
    fig = build_figure(measurements, args)
    if args.html:
        fig.write_html(str(args.html), include_plotlyjs=True, full_html=True)
        print(f"Wrote {args.html}")
    try:
        fig.write_image(str(args.output), format="pdf")
    except Exception as exc:
        raise SystemExit(
            "PDF export failed. Install plotly and kaleido, and ensure Chrome/Chromium is available.\n"
            + str(exc)
        ) from exc
    print(f"Wrote {args.output} ({len(measurements)} measurements)")


if __name__ == "__main__":
    main()
