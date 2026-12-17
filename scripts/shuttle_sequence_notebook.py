import marimo

__generated_with = "0.10.0"
app = marimo.App(width="full")


@app.cell
def _():
    import json
    import sys
    from pathlib import Path

    import marimo as mo
    import numpy as np
    import plotly.graph_objects as go
    import yaml
    from plotly.subplots import make_subplots
    from qarray import ChargeSensedDotArray
    from qarray.noise_models import WhiteNoise
    from scipy.signal import find_peaks

    _scripts_dir = str(Path(__file__).resolve().parent)
    if _scripts_dir not in sys.path:
        sys.path.insert(0, _scripts_dir)

    import generate_device_config

    return (
        ChargeSensedDotArray,
        Path,
        WhiteNoise,
        find_peaks,
        generate_device_config,
        go,
        json,
        make_subplots,
        mo,
        np,
        yaml,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        """
# Interactive Virtual-Space Shuttling Sequence

Define the **Virtual Gate Basis** ($\\mathbf{V} = P_k + x\\,\\mathbf{X} + y\\,\\mathbf{Y}$) matching `qarray_battle_test_notebook.py`.
Click any point $(x, y)$ on the **2D $|\\nabla\\text{CSD}|$** selector plot to set $P_{k+1}$ in raw gate voltages,
see the **live ray overlay + sensor retuning + 1D ray blips** update immediately,
click **Confirm & Next Slide →** to advance to $P_{k+1}$, and **import/edit/export** the full raw-voltage JSON.
        """
    )
    return


@app.cell
def _(mo):
    device_selector = mo.ui.radio(
        options={"3-dot (1 sensor)": 3, "6-dot (2 sensors)": 6},
        value="3-dot (1 sensor)",
        label="Device Architecture",
    )
    seed_input = mo.ui.number(value=42, start=0, stop=99999, step=1, label="Config Seed")
    regen_btn = mo.ui.run_button(label="Regenerate Device")
    load_config_file = mo.ui.file(
        filetypes=[".yml", ".yaml", ".json"],
        multiple=False,
        label="Optional: Load Device Config (YAML/JSON)",
    )
    mo.hstack([device_selector, seed_input, regen_btn, load_config_file], align="center")
    return device_selector, load_config_file, regen_btn, seed_input


@app.cell
def _(
    ChargeSensedDotArray,
    WhiteNoise,
    device_selector,
    generate_device_config,
    json,
    load_config_file,
    np,
    regen_btn,
    seed_input,
    yaml,
):
    _ = regen_btn.value
    n_dots = int(device_selector.value)

    active_device_config = None
    if load_config_file.value:
        _cfg_file = load_config_file.value[0]
        _raw = _cfg_file.contents.decode("utf-8")
        try:
            active_device_config = (
                json.loads(_raw) if _cfg_file.name.endswith(".json") else yaml.safe_load(_raw)
            )
        except Exception as _e:
            print(f"Failed to parse uploaded config: {_e}")

    if active_device_config is None or int(active_device_config.get("n_dots", -1)) != n_dots:
        active_device_config = generate_device_config.generate_device_config(
            n_dots=n_dots,
            seed=int(seed_input.value),
        )

    n_dots = int(active_device_config["n_dots"])
    n_plungers = n_dots
    n_sensors = (n_dots - 1) // 3 + 1

    plunger_names = [f"P{i + 1}" for i in range(n_plungers)]
    sensor_names = [f"S{i + 1}" for i in range(n_sensors)]
    all_gate_names = plunger_names + sensor_names

    caps = active_device_config["capacitances"]
    cdd = np.array(caps["Cdd"], dtype=float)
    cgd = np.array(caps["Cgd"], dtype=float)
    cds = np.array(caps["Cds"], dtype=float)
    cgs = np.array(caps["Cgs"], dtype=float)

    phys = active_device_config.get("physical_parameters", {})
    charging_energy = float(phys.get("charging_energy", 0.013))
    noise_amplitude = float(phys.get("noise_amplitude", 0.05))

    active_device = ChargeSensedDotArray(
        Cdd=cdd,
        Cgd=cgd,
        Cds=cds,
        Cgs=cgs,
        charge_carrier="electrons",
        coulomb_peak_width=0.0005,
        T=0.1,
        noise_model=WhiteNoise(amplitude=noise_amplitude),
    )
    carrier_sign = -1 if active_device.charge_carrier == "electrons" else 1

    return (
        active_device,
        all_gate_names,
        carrier_sign,
        charging_energy,
        n_dots,
        n_sensors,
        plunger_names,
        sensor_names,
    )


@app.cell
def _(all_gate_names, charging_energy, mo):
    # Clear unloaded state: plungers at -4 * Ec (0 electrons), sensors at 0.0 V
    def _init_unloaded() -> dict[str, float]:
        return {
            g: (round(-4.0 * charging_energy, 5) if g.startswith("P") else 0.0)
            for g in all_gate_names
        }

    get_waypoints, set_waypoints = mo.state([_init_unloaded()])
    get_slide_idx, set_slide_idx = mo.state(0)
    get_last_click, set_last_click = mo.state(None)

    _x_dict = {}
    _y_dict = {}
    for _i, _g in enumerate(all_gate_names):
        _x_dict[_g] = mo.ui.number(value=1.0 if _i == 0 else 0.0, step=0.05, debounce=True)
        _y_dict[_g] = mo.ui.number(value=1.0 if _i == 1 else 0.0, step=0.05, debounce=True)

    x_controls = mo.ui.dictionary(_x_dict)
    y_controls = mo.ui.dictionary(_y_dict)

    _header = mo.hstack(
        [mo.md("**Axis**").center()] + [mo.md(f"**{_g}**").center() for _g in all_gate_names],
        widths="equal",
    )
    _x_row = mo.hstack(
        [mo.md(r"$\mathbf{X}$").center()] + [x_controls[_g].center() for _g in all_gate_names],
        widths="equal",
    )
    _y_row = mo.hstack(
        [mo.md(r"$\mathbf{Y}$").center()] + [y_controls[_g].center() for _g in all_gate_names],
        widths="equal",
    )

    x_min = mo.ui.number(value=round(-2.0 * charging_energy, 4), step=0.005, label="x min")
    x_max = mo.ui.number(value=round(6.0 * charging_energy, 4), step=0.005, label="x max")
    y_min = mo.ui.number(value=round(-2.0 * charging_energy, 4), step=0.005, label="y min")
    y_max = mo.ui.number(value=round(6.0 * charging_energy, 4), step=0.005, label="y max")
    csd_res = mo.ui.slider(35, 105, step=10, value=55, label="2D CSD Resolution")
    retune_span = mo.ui.slider(0.005, 0.05, step=0.005, value=0.02, label="Sensor Retune Span (±V)")
    blip_prominence = mo.ui.slider(
        0.5, 20.0, step=0.5, value=3.0, label="Blip Prominence (|dI/dλ|)"
    )

    mo.vstack(
        [
            mo.md(r"### Virtual Gate Basis: $\mathbf{V} = P_k + x\,\mathbf{X} + y\,\mathbf{Y}$"),
            _header,
            _x_row,
            _y_row,
            mo.hstack([x_min, x_max, y_min, y_max, csd_res, retune_span, blip_prominence]),
        ]
    )
    return (
        blip_prominence,
        csd_res,
        get_last_click,
        get_slide_idx,
        get_waypoints,
        retune_span,
        set_last_click,
        set_slide_idx,
        set_waypoints,
        x_controls,
        x_max,
        x_min,
        y_controls,
        y_max,
        y_min,
    )


@app.cell
def _(
    active_device,
    all_gate_names,
    carrier_sign,
    csd_res,
    get_slide_idx,
    get_waypoints,
    go,
    mo,
    np,
    retune_span,
    sensor_names,
    x_controls,
    x_max,
    x_min,
    y_controls,
    y_max,
    y_min,
):
    # Compute base state for current slide_idx (only depends on slide_idx & virtual basis, NOT p_next)
    _wps_init = get_waypoints()
    slide_idx = min(get_slide_idx(), len(_wps_init) - 1)
    p_curr = _wps_init[slide_idx]

    gate_to_idx = {g: i for i, g in enumerate(all_gate_names)}
    n_gates = len(all_gate_names)

    v_curr = np.array([float(p_curr.get(g, 0.0)) for g in all_gate_names], dtype=float)
    x_vec = np.array([float(x_controls.value[g]) for g in all_gate_names], dtype=float)
    y_vec = np.array([float(y_controls.value[g]) for g in all_gate_names], dtype=float)

    # 1. Retune all sensors at v_curr
    retuned_v_curr = v_curr.copy()
    retune_curves = {}
    for _s_name in sensor_names:
        _s_idx = gate_to_idx[_s_name]
        _s_pos = sensor_names.index(_s_name)
        _vs_grid = np.linspace(
            v_curr[_s_idx] - float(retune_span.value),
            v_curr[_s_idx] + float(retune_span.value),
            101,
        )
        _sweep_vecs = np.tile(v_curr, (len(_vs_grid), 1))
        _sweep_vecs[:, _s_idx] = _vs_grid
        _out, _ = active_device.charge_sensor_open(carrier_sign * _sweep_vecs)
        _sig = _out[:, _s_pos] if _out.ndim == 2 else _out
        _grad = np.abs(np.gradient(_sig, _vs_grid))
        _best_i = int(np.argmax(_grad))
        retuned_v_curr[_s_idx] = float(_vs_grid[_best_i])
        retune_curves[_s_name] = (_vs_grid, _sig, float(_vs_grid[_best_i]))

    # 2. Compute 2D CSD in virtual-gate space: V = retuned_v_curr + x*X + y*Y
    _res = int(csd_res.value)
    vx = np.linspace(float(x_min.value), float(x_max.value), _res)
    vy = np.linspace(float(y_min.value), float(y_max.value), _res)
    _VX, _VY = np.meshgrid(vx, vy)
    _grid_vecs = (
        retuned_v_curr[None, None, :]
        + _VX[:, :, None] * x_vec[None, None, :]
        + _VY[:, :, None] * y_vec[None, None, :]
    ).reshape(-1, n_gates)
    _csd_out, _ = active_device.charge_sensor_open(carrier_sign * _grid_vecs)

    csd_2d_images = {}
    _chart_list = []
    for _s_pos, _s_name in enumerate(sensor_names):
        _z = (_csd_out[:, _s_pos] if _csd_out.ndim == 2 else _csd_out).reshape(_res, _res)
        _gx, _gy = np.gradient(_z)
        _d_csd = np.hypot(_gx, _gy)
        csd_2d_images[_s_name] = _d_csd

        _fig = go.Figure()
        _fig.add_trace(
            go.Heatmap(
                x=vx,
                y=vy,
                z=_d_csd,
                colorscale="Viridis",
                colorbar=dict(title="|∇CSD|"),
                hoverinfo="skip",
            )
        )
        _fig.add_trace(
            go.Scatter(
                x=_VX.ravel(),
                y=_VY.ravel(),
                mode="markers",
                marker=dict(size=18, color="rgba(0,0,0,0.01)"),
                showlegend=False,
                hovertemplate="x: %{x:.4f}<br>y: %{y:.4f}<extra></extra>",
            )
        )
        _fig.add_trace(
            go.Scatter(
                x=[0.0],
                y=[0.0],
                mode="markers+text",
                marker=dict(color="#00ff00", size=12, line=dict(color="black", width=2)),
                text=[f"P{slide_idx}"],
                textposition="top center",
                name=f"Start P{slide_idx} (0, 0)",
                hoverinfo="skip",
            )
        )
        _fig.update_layout(
            title=f"Slide {slide_idx} | {_s_name}: Click/Select (x, y) for P{slide_idx + 1}",
            xaxis_title="Virtual X",
            yaxis_title="Virtual Y",
            xaxis=dict(range=[float(x_min.value), float(x_max.value)]),
            yaxis=dict(range=[float(y_min.value), float(y_max.value)]),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0.0),
            height=430,
            clickmode="event+select",
            dragmode="select",
        )
        _chart_list.append(mo.ui.plotly(_fig))

    csd_charts = mo.ui.array(_chart_list)
    return (
        csd_2d_images,
        csd_charts,
        gate_to_idx,
        p_curr,
        retune_curves,
        retuned_v_curr,
        slide_idx,
        vx,
        vy,
        x_vec,
        y_vec,
    )


@app.cell
def _(
    all_gate_names,
    csd_charts,
    get_last_click,
    get_waypoints,
    np,
    retuned_v_curr,
    set_last_click,
    set_waypoints,
    slide_idx,
    x_vec,
    y_vec,
):
    # Read selection from csd_charts (which is NEVER destroyed on click)
    for _sel in csd_charts.value:
        if _sel and isinstance(_sel, list) and len(_sel) > 0:
            _grid_pts = [
                p for p in _sel if isinstance(p, dict) and p.get("curveNumber") == 1 and "x" in p and "y" in p
            ]
            _pts = _grid_pts if _grid_pts else [
                p for p in _sel if isinstance(p, dict) and "x" in p and "y" in p
            ]
            if _pts:
                _cx = float(np.mean([float(p["x"]) for p in _pts]))
                _cy = float(np.mean([float(p["y"]) for p in _pts]))
                if get_last_click() != (_cx, _cy):
                    set_last_click((_cx, _cy))
                    _wps = list(get_waypoints())
                    _idx = min(slide_idx, len(_wps) - 1)
                    _curr_updated = {
                        g: round(float(retuned_v_curr[i]), 5) for i, g in enumerate(all_gate_names)
                    }
                    _wps[_idx] = _curr_updated
                    _new_vec = retuned_v_curr + _cx * x_vec + _cy * y_vec
                    _new_pt = {
                        g: round(float(_new_vec[i]), 5) for i, g in enumerate(all_gate_names)
                    }
                    if _idx + 1 < len(_wps):
                        _wps[_idx + 1] = _new_pt
                    else:
                        _wps.append(_new_pt)
                    set_waypoints(_wps)
                    break
    return


@app.cell
def _(
    all_gate_names,
    get_slide_idx,
    get_waypoints,
    mo,
    retuned_v_curr,
    set_last_click,
    set_slide_idx,
    set_waypoints,
    x_vec,
    y_vec,
):
    def _prev(_):
        set_slide_idx(max(0, get_slide_idx() - 1))
        set_last_click(None)

    def _next(_):
        _wps = get_waypoints()
        _idx = get_slide_idx()
        if _idx + 1 < len(_wps):
            set_slide_idx(_idx + 1)
            set_last_click(None)

    def _reset(_):
        _wps = get_waypoints()
        set_waypoints([_wps[0]])
        set_slide_idx(0)
        set_last_click(None)

    manual_x = mo.ui.number(value=0.02, step=0.002, label="Manual x")
    manual_y = mo.ui.number(value=0.0, step=0.002, label="Manual y")

    def _apply_manual(_):
        _wps = list(get_waypoints())
        _idx = min(get_slide_idx(), len(_wps) - 1)
        _curr_updated = {
            g: round(float(retuned_v_curr[i]), 5) for i, g in enumerate(all_gate_names)
        }
        _wps[_idx] = _curr_updated
        _new_vec = retuned_v_curr + float(manual_x.value) * x_vec + float(manual_y.value) * y_vec
        _new_pt = {g: round(float(_new_vec[i]), 5) for i, g in enumerate(all_gate_names)}
        if _idx + 1 < len(_wps):
            _wps[_idx + 1] = _new_pt
        else:
            _wps.append(_new_pt)
        set_waypoints(_wps)

    prev_btn = mo.ui.button(label="← Previous Slide", on_click=_prev)
    next_btn = mo.ui.button(label="Confirm & Next Slide →", on_click=_next)
    reset_btn = mo.ui.button(label="Reset Sequence", on_click=_reset)
    set_manual_btn = mo.ui.button(label="Set P_{k+1} from (x, y)", on_click=_apply_manual)

    mo.hstack(
        [prev_btn, next_btn, reset_btn, manual_x, manual_y, set_manual_btn],
        align="center",
    )
    return manual_x, manual_y, next_btn, prev_btn, reset_btn, set_manual_btn


@app.cell
def _(csd_charts, mo):
    mo.vstack(
        [
            mo.md("### Step 1: Click/Select on 2D |∇CSD|"),
            mo.hstack(list(csd_charts), widths="equal"),
        ]
    )
    return


@app.cell
def _(
    active_device,
    all_gate_names,
    blip_prominence,
    carrier_sign,
    csd_2d_images,
    find_peaks,
    get_waypoints,
    go,
    make_subplots,
    mo,
    np,
    retune_curves,
    retuned_v_curr,
    sensor_names,
    slide_idx,
    vx,
    vy,
    x_max,
    x_min,
    x_vec,
    y_max,
    y_min,
    y_vec,
):
    # Live preview: updates IMMEDIATELY whenever waypoints change!
    _wps = get_waypoints()
    _p_next = _wps[slide_idx + 1] if slide_idx + 1 < len(_wps) else None
    _v_next = (
        np.array([float(_p_next.get(g, 0.0)) for g in all_gate_names], dtype=float)
        if _p_next is not None
        else None
    )

    _n_s = len(sensor_names)
    _live_fig = make_subplots(
        rows=_n_s,
        cols=3,
        subplot_titles=[
            item
            for s in sensor_names
            for item in (
                f"{s} Selected Ray P{slide_idx}→P{slide_idx+1}",
                f"{s} Retuning at P{slide_idx}",
                f"{s} 1D Ray Blips",
            )
        ],
    )

    for _row_i, _s_name in enumerate(sensor_names, start=1):
        # Col 1: 2D CSD + Start P_k + Selected Ray P_k -> P_{k+1}
        _live_fig.add_trace(
            go.Heatmap(
                x=vx,
                y=vy,
                z=csd_2d_images[_s_name],
                colorscale="Viridis",
                showscale=False,
            ),
            row=_row_i,
            col=1,
        )
        _live_fig.add_trace(
            go.Scatter(
                x=[0.0],
                y=[0.0],
                mode="markers+text",
                marker=dict(color="#00ff00", size=11, line=dict(color="black", width=2)),
                text=[f"P{slide_idx}"],
                textposition="top center",
                showlegend=False,
            ),
            row=_row_i,
            col=1,
        )
        if _v_next is not None:
            _dv = _v_next - retuned_v_curr
            _basis = np.column_stack([x_vec, y_vec])
            _coords, _, _, _ = np.linalg.lstsq(_basis, _dv, rcond=None)
            _live_fig.add_trace(
                go.Scatter(
                    x=[0.0, float(_coords[0])],
                    y=[0.0, float(_coords[1])],
                    mode="lines+markers+text",
                    line=dict(color="#ff4444", width=3),
                    marker=dict(color="#ff4444", size=10, symbol="x"),
                    text=["", f"P{slide_idx + 1}"],
                    textposition="top center",
                    showlegend=False,
                ),
                row=_row_i,
                col=1,
            )
        _live_fig.update_xaxes(range=[float(x_min.value), float(x_max.value)], row=_row_i, col=1)
        _live_fig.update_yaxes(range=[float(y_min.value), float(y_max.value)], row=_row_i, col=1)

        # Col 2: Sensor Retuning
        _vs_grid, _sig, _best_vs = retune_curves[_s_name]
        _live_fig.add_trace(
            go.Scatter(x=_vs_grid, y=_sig, mode="lines", showlegend=False),
            row=_row_i,
            col=2,
        )
        _live_fig.add_vline(x=_best_vs, line_dash="dash", line_color="red", row=_row_i, col=2)

        # Col 3: 1D Ray Blip Detection
        if _v_next is not None:
            _t_grid = np.linspace(0.0, 1.0, 150)
            _ray_vecs = (
                retuned_v_curr[None, :] + _t_grid[:, None] * (_v_next - retuned_v_curr)[None, :]
            )
            _ray_out, _ = active_device.charge_sensor_open(carrier_sign * _ray_vecs)
            _s_pos = sensor_names.index(_s_name)
            _r_sig = _ray_out[:, _s_pos] if _ray_out.ndim == 2 else _ray_out
            _r_grad = np.abs(np.gradient(_r_sig, _t_grid))
            _peaks, _ = find_peaks(_r_grad, prominence=float(blip_prominence.value))

            _live_fig.add_trace(
                go.Scatter(x=_t_grid, y=_r_grad, mode="lines", showlegend=False),
                row=_row_i,
                col=3,
            )
            if len(_peaks) > 0:
                _live_fig.add_trace(
                    go.Scatter(
                        x=_t_grid[_peaks],
                        y=_r_grad[_peaks],
                        mode="markers",
                        marker=dict(color="red", size=9, symbol="x"),
                        name=f"{_s_name} Blips ({len(_peaks)})",
                    ),
                    row=_row_i,
                    col=3,
                )

    _live_fig.update_layout(height=360 * _n_s, title_text="Step 2: Live Trajectory, Retuning & Ray Blips")
    mo.ui.plotly(_live_fig)
    return


@app.cell
def _(get_slide_idx, get_waypoints, json, mo):
    _wps = get_waypoints()
    _idx = get_slide_idx()
    _json_str = json.dumps(_wps, indent=2)

    json_editor = mo.ui.code_editor(
        value=_json_str,
        language="json",
        label="Raw Gate-Voltage Sequence JSON (Editable)",
        min_height=220,
    )
    apply_json_btn = mo.ui.run_button(label="Apply / Load JSON Sequence")
    download_json = mo.download(
        data=_json_str.encode("utf-8"),
        filename="shuttle_sequence_points.json",
        mimetype="application/json",
        label="Export JSON",
    )

    _rows = [
        {"Waypoint": f"P{i}" + (" (active)" if i == _idx else ""), **{k: round(v, 5) for k, v in w.items()}}
        for i, w in enumerate(_wps)
    ]
    mo.vstack(
        [
            mo.md("### Raw Gate-Voltage Sequence (Import / Edit / Export)"),
            mo.ui.table(_rows),
            json_editor,
            mo.hstack([apply_json_btn, download_json]),
        ]
    )
    return apply_json_btn, json_editor


@app.cell
def _(
    all_gate_names,
    apply_json_btn,
    json,
    json_editor,
    set_last_click,
    set_slide_idx,
    set_waypoints,
):
    if apply_json_btn.value:
        try:
            _loaded = json.loads(json_editor.value)
            if isinstance(_loaded, list) and len(_loaded) >= 1:
                _normalized = [
                    {g: float(pt.get(g, 0.0)) for g in all_gate_names} for pt in _loaded
                ]
                set_waypoints(_normalized)
                set_slide_idx(0)
                set_last_click(None)
        except Exception as _e:
            print(f"Invalid JSON sequence: {_e}")
    return


if __name__ == "__main__":
    app.run()
