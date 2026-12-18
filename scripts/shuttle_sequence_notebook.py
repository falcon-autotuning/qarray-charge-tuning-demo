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

    from sortable_waypoints import SortableWaypoints

    _scripts_dir = str(Path(__file__).resolve().parent)
    if _scripts_dir not in sys.path:
        sys.path.insert(0, _scripts_dir)

    import generate_device_config

    return (
        ChargeSensedDotArray,
        Path,
        WhiteNoise,
        SortableWaypoints,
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
Click any point $(x, y)$ on the **2D $|\\nabla\\text{CSD}|$** selector plot to record $P_{k+1}$ in raw gate voltages,
inspect **sensor retuning** and **1D ray blips**, advance slides, and **load/edit/export** full JSON documents conforming to
`schemas/device.schema.json`, `schemas/static-2D.schema.json`, and `schemas/shuttle-configuration.schema.json`.
        """
    )


@app.cell
def _(mo):
    device_selector = mo.ui.radio(
        options={"3-dot (1 sensor)": 3, "6-dot (2 sensors)": 6},
        value="3-dot (1 sensor)",
        label="Device Architecture",
    )
    seed_input = mo.ui.number(
        value=42, start=0, stop=99999, step=1, label="Config Seed"
    )
    regen_btn = mo.ui.run_button(label="Regenerate Device")
    load_config_file = mo.ui.file(
        filetypes=[".yml", ".yaml", ".json"],
        multiple=False,
        label="Load Device or Shuttle Config (JSON/YAML)",
    )
    mo.hstack(
        [device_selector, seed_input, regen_btn, load_config_file], align="center"
    )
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
    _n_dots_ui = int(device_selector.value)

    def _from_device_schema(dev_doc: dict) -> tuple[dict, dict]:
        _geom = dev_doc["geometry"]
        _phys = dev_doc["physics"]
        _caps = _phys["capacitances"]
        _sens = dev_doc["sensors"]
        _noise = dev_doc["noise"]
        _gen = dev_doc["generation"]
        _cfg = generate_device_config.generate_device_config(
            n_dots=int(_geom["n_dots"]),
            seed=_gen.get("seed"),
            charging_energy=float(_phys["charging_energy"]["mean"]),
            charging_energy_std=float(_phys["charging_energy"].get("std", 0.0)),
            dot_dot_cap=float(_caps["dot_dot"]["mean"]),
            dot_dot_cap_std=float(_caps["dot_dot"].get("std", 0.0)),
            dot_dot_diag_cap=float(_caps["dot_dot_diagonal"]["mean"]),
            dot_dot_diag_cap_std=float(_caps["dot_dot_diagonal"].get("std", 0.0)),
            dot_sensor_cap=float(_caps["dot_sensor"]["mean"]),
            dot_sensor_cap_std=float(_caps["dot_sensor"].get("std", 0.0)),
            sensor_gate_dot_cap=float(_caps["sensor_gate_dot"]["mean"]),
            sensor_gate_dot_cap_std=float(_caps["sensor_gate_dot"].get("std", 0.0)),
            noise_amplitude=float(_noise["amplitude"]["mean"]),
            noise_amplitude_std=float(_noise["amplitude"].get("std", 0.0)),
            temperature=float(_phys["temperature"]),
            coulomb_peak_width=float(_sens["coulomb_peak_width"]),
            charge_carrier=str(_phys["charge_carrier"]),
        )
        return _cfg, dev_doc

    def _to_device_schema(cfg: dict) -> dict:
        _p = cfg.get("physical_parameters", {})
        _stds = _p.get("stds", {})
        _n_d = int(cfg.get("n_dots", 3))
        _n_s = (_n_d - 1) // 3 + 1
        return {
            "name": cfg.get("name", f"QArrayDevice_{_n_d}dot"),
            "geometry": {
                "n_dots": _n_d,
                "dots_per_sensor": 3,
            },
            "physics": {
                "charge_carrier": str(_p.get("charge_carrier", "electrons")),
                "temperature": float(_p.get("temperature", 0.1)),
                "charging_energy": {
                    "mean": float(_p.get("charging_energy", 0.013)),
                    "std": float(_stds.get("charging_energy_std", 0.0)),
                },
                "capacitances": {
                    "dot_dot": {
                        "mean": float(
                            _p.get(
                                "dot_dot_cap",
                                generate_device_config.DEFAULT_PARAMS["dot_dot_cap"],
                            )
                        ),
                        "std": float(_stds.get("dot_dot_cap_std", 0.0)),
                    },
                    "dot_dot_diagonal": {
                        "mean": float(
                            _p.get(
                                "dot_dot_diag_cap",
                                generate_device_config.DEFAULT_PARAMS[
                                    "dot_dot_diag_cap"
                                ],
                            )
                        ),
                        "std": float(_stds.get("dot_dot_diag_cap_std", 0.0)),
                    },
                    "dot_sensor": {
                        "mean": float(
                            _p.get(
                                "dot_sensor_cap",
                                generate_device_config.DEFAULT_PARAMS["dot_sensor_cap"],
                            )
                        ),
                        "std": float(_stds.get("dot_sensor_cap_std", 0.0)),
                    },
                    "sensor_gate_dot": {
                        "mean": float(
                            _p.get(
                                "sensor_gate_dot_cap",
                                generate_device_config.DEFAULT_PARAMS[
                                    "sensor_gate_dot_cap"
                                ],
                            )
                        ),
                        "std": float(_stds.get("sensor_gate_dot_cap_std", 0.0)),
                    },
                },
            },
            "sensors": {
                "coupling_factors": list(
                    cfg.get("coupling_factors", [0.85, 0.95, 0.75][: min(3, _n_d)])
                )
                or [0.85],
                "coulomb_peak_width": float(_p.get("coulomb_peak_width", 0.0005)),
            },
            "noise": {
                "amplitude": {
                    "mean": float(_p.get("noise_amplitude", 0.05)),
                    "std": float(_stds.get("noise_amplitude_std", 0.0)),
                }
            },
            "generation": {
                "seed": _p.get("seed", None),
            },
        }

    active_device_config = None
    active_device_schema = None
    uploaded_points_from_file = None

    if load_config_file.value:
        _cfg_file = load_config_file.value[0]
        _raw = _cfg_file.contents.decode("utf-8")
        try:
            _parsed = (
                json.loads(_raw)
                if _cfg_file.name.endswith(".json")
                else yaml.safe_load(_raw)
            )
            if isinstance(_parsed, dict):
                if "device" in _parsed and "points" in _parsed:
                    # shuttle-configuration.schema.json
                    active_device_config, active_device_schema = _from_device_schema(
                        _parsed["device"]
                    )
                    uploaded_points_from_file = _parsed["points"]
                elif "geometry" in _parsed and "physics" in _parsed:
                    # device.schema.json
                    active_device_config, active_device_schema = _from_device_schema(
                        _parsed
                    )
                elif "n_dots" in _parsed and "capacitances" in _parsed:
                    # legacy generate_device_config format
                    active_device_config = _parsed
                    active_device_schema = _to_device_schema(_parsed)
        except Exception as _e:
            print(f"Failed to parse uploaded config: {_e}")

    if (
        active_device_config is None
        or (
            uploaded_points_from_file is None
            and active_device_schema is None
            and int(active_device_config.get("n_dots", -1)) != _n_dots_ui
        )
        or (
            not load_config_file.value
            and int(active_device_config.get("n_dots", -1)) != _n_dots_ui
        )
    ):
        active_device_config = generate_device_config.generate_device_config(
            n_dots=_n_dots_ui,
            seed=int(seed_input.value),
        )
        active_device_schema = _to_device_schema(active_device_config)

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
        charge_carrier=str(phys.get("charge_carrier", "electrons")),
        coulomb_peak_width=float(phys.get("coulomb_peak_width", 0.0005)),
        T=float(phys.get("temperature", 0.1)),
        noise_model=WhiteNoise(amplitude=noise_amplitude),
    )
    carrier_sign = -1 if active_device.charge_carrier == "electrons" else 1

    return (
        active_device,
        active_device_schema,
        all_gate_names,
        carrier_sign,
        charging_energy,
        n_dots,
        n_sensors,
        plunger_names,
        sensor_names,
        uploaded_points_from_file,
    )


@app.cell
def _(all_gate_names, charging_energy, mo, plunger_names, uploaded_points_from_file):
    def _init_unloaded_pt() -> dict[str, float]:
        return {
            g: (round(-4.0 * charging_energy, 5) if g.startswith("P") else 0.0)
            for g in all_gate_names
        }

    def _init_measurement_point() -> dict:
        _p0 = _init_unloaded_pt()
        _x0 = {g: (1.0 if i == 0 else 0.0) for i, g in enumerate(all_gate_names)}
        _y0 = {g: (1.0 if i == 1 else 0.0) for i, g in enumerate(all_gate_names)}
        return {
            "primary_gate": plunger_names[0],
            "static_cache": {
                "v0": dict(_p0),
                "x": _x0,
                "y": _y0,
                "x_min": round(-2.0 * charging_energy, 4),
                "x_max": round(6.0 * charging_energy, 4),
                "y_min": round(-2.0 * charging_energy, 4),
                "y_max": round(6.0 * charging_energy, 4),
            },
            "point": _p0,
        }

    _initial_wps = (
        uploaded_points_from_file
        if uploaded_points_from_file and len(uploaded_points_from_file) >= 1
        else [_init_measurement_point()]
    )

    get_waypoints, set_waypoints = mo.state(_initial_wps)
    get_slide_idx, set_slide_idx = mo.state(0)
    get_last_click, set_last_click = mo.state(None)
    get_reorder_revision, set_reorder_revision = mo.state(0)

    primary_gate_selector = mo.ui.dropdown(
        options=plunger_names,
        value=plunger_names[0],
        label="Primary Gate",
    )

    _x_dict = {}
    _y_dict = {}
    for _i, _g in enumerate(all_gate_names):
        _x_dict[_g] = mo.ui.number(
            value=1.0 if _i == 0 else 0.0, step=0.05, debounce=True
        )
        _y_dict[_g] = mo.ui.number(
            value=1.0 if _i == 1 else 0.0, step=0.05, debounce=True
        )

    x_controls = mo.ui.dictionary(_x_dict)
    y_controls = mo.ui.dictionary(_y_dict)

    _header = mo.hstack(
        [mo.md("**Axis**").center()]
        + [mo.md(f"**{_g}**").center() for _g in all_gate_names],
        widths="equal",
    )
    _x_row = mo.hstack(
        [mo.md(r"$\mathbf{X}$").center()]
        + [x_controls[_g].center() for _g in all_gate_names],
        widths="equal",
    )
    _y_row = mo.hstack(
        [mo.md(r"$\mathbf{Y}$").center()]
        + [y_controls[_g].center() for _g in all_gate_names],
        widths="equal",
    )

    x_min = mo.ui.number(
        value=round(-2.0 * charging_energy, 4), step=0.005, label="x min"
    )
    x_max = mo.ui.number(
        value=round(6.0 * charging_energy, 4), step=0.005, label="x max"
    )
    y_min = mo.ui.number(
        value=round(-2.0 * charging_energy, 4), step=0.005, label="y min"
    )
    y_max = mo.ui.number(
        value=round(6.0 * charging_energy, 4), step=0.005, label="y max"
    )
    csd_res = mo.ui.slider(35, 105, step=10, value=55, label="2D CSD Resolution")
    retune_span = mo.ui.slider(
        0.005, 0.05, step=0.005, value=0.02, label="Sensor Retune Span (±V)"
    )
    blip_prominence = mo.ui.slider(
        0.5, 20.0, step=0.5, value=3.0, label="Blip Prominence (|dI/dλ|)"
    )

    mo.vstack(
        [
            mo.md(
                r"### Virtual Gate Basis: $\mathbf{V} = P_k + x\,\mathbf{X} + y\,\mathbf{Y}$"
            ),
            _header,
            _x_row,
            _y_row,
            mo.hstack(
                [
                    primary_gate_selector,
                    x_min,
                    x_max,
                    y_min,
                    y_max,
                    csd_res,
                    retune_span,
                    blip_prominence,
                ]
            ),
        ]
    )
    return (
        blip_prominence,
        csd_res,
        get_last_click,
        get_slide_idx,
        get_waypoints,
        get_reorder_revision,
        set_reorder_revision,
        primary_gate_selector,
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
    _wps_init = get_waypoints()
    slide_idx = min(get_slide_idx(), len(_wps_init) - 1)
    p_curr = _wps_init[slide_idx]["point"]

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
        _z = (_csd_out[:, _s_pos] if _csd_out.ndim == 2 else _csd_out).reshape(
            _res, _res
        )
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
                marker={
                    "color": "#00ff00",
                    "size": 12,
                    "line": {"color": "black", "width": 2},
                },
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
            xaxis={
                "range": [float(x_min.value), float(x_max.value)],
                "constrain": "domain",
            },
            yaxis={
                "range": [float(y_min.value), float(y_max.value)],
                "scaleanchor": "x",
                "scaleratio": 1,
            },
            legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0.0},
            height=430,
            width=480,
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
    primary_gate_selector,
    retuned_v_curr,
    set_last_click,
    set_waypoints,
    slide_idx,
    x_max,
    x_min,
    x_vec,
    y_max,
    y_min,
    y_vec,
):
    def _build_measurement_point(
        pt_vec: np.ndarray,
        v0_vec: np.ndarray,
        p_gate: str,
        name: str = "",
    ) -> dict:
        return {
            "name": name,
            "primary_gate": p_gate,
            "static_cache": {
                "v0": {
                    g: round(float(v0_vec[i]), 5) for i, g in enumerate(all_gate_names)
                },
                "x": {
                    g: round(float(x_vec[i]), 5) for i, g in enumerate(all_gate_names)
                },
                "y": {
                    g: round(float(y_vec[i]), 5) for i, g in enumerate(all_gate_names)
                },
                "x_min": float(x_min.value),
                "x_max": float(x_max.value),
                "y_min": float(y_min.value),
                "y_max": float(y_max.value),
            },
            "point": {
                g: round(float(pt_vec[i]), 5) for i, g in enumerate(all_gate_names)
            },
        }

    for _sel in csd_charts.value:
        if _sel and isinstance(_sel, list) and len(_sel) > 0:
            _grid_pts = [
                p
                for p in _sel
                if isinstance(p, dict)
                and p.get("curveNumber") == 1
                and "x" in p
                and "y" in p
            ]
            _pts = (
                _grid_pts
                if _grid_pts
                else [p for p in _sel if isinstance(p, dict) and "x" in p and "y" in p]
            )
            if _pts:
                _cx = float(np.mean([float(p["x"]) for p in _pts]))
                _cy = float(np.mean([float(p["y"]) for p in _pts]))
                if get_last_click() != (_cx, _cy):
                    set_last_click((_cx, _cy))
                    _wps = list(get_waypoints())
                    _idx = min(slide_idx, len(_wps) - 1)
                    _wps[_idx] = _build_measurement_point(
                        retuned_v_curr,
                        retuned_v_curr,
                        _wps[_idx].get("primary_gate", primary_gate_selector.value),
                        name=_wps[_idx].get("name", f"Waypoint {_idx}"),
                    )
                    _new_vec = retuned_v_curr + _cx * x_vec + _cy * y_vec
                    _next_entry = _build_measurement_point(
                        _new_vec,
                        retuned_v_curr,
                        primary_gate_selector.value,
                        name=f"Waypoint {_idx + 1}",
                    )
                    if _idx + 1 < len(_wps):
                        _wps[_idx + 1] = _next_entry
                    else:
                        _wps.append(_next_entry)
                    set_waypoints(_wps)
                    break


@app.cell
def _(
    all_gate_names,
    get_slide_idx,
    get_waypoints,
    mo,
    primary_gate_selector,
    retuned_v_curr,
    set_last_click,
    set_slide_idx,
    set_waypoints,
    x_max,
    x_min,
    x_vec,
    y_max,
    y_min,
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
        _sc_base = {
            "v0": {
                g: round(float(retuned_v_curr[i]), 5)
                for i, g in enumerate(all_gate_names)
            },
            "x": {g: round(float(x_vec[i]), 5) for i, g in enumerate(all_gate_names)},
            "y": {g: round(float(y_vec[i]), 5) for i, g in enumerate(all_gate_names)},
            "x_min": float(x_min.value),
            "x_max": float(x_max.value),
            "y_min": float(y_min.value),
            "y_max": float(y_max.value),
        }
        _wps[_idx] = {
            "name": _wps[_idx].get("name", f"Waypoint {_idx}"),
            "primary_gate": _wps[_idx].get("primary_gate", primary_gate_selector.value),
            "static_cache": _sc_base,
            "point": {
                g: round(float(retuned_v_curr[i]), 5)
                for i, g in enumerate(all_gate_names)
            },
        }
        _new_vec = (
            retuned_v_curr
            + float(manual_x.value) * x_vec
            + float(manual_y.value) * y_vec
        )
        _new_name = (
            _wps[_idx + 1].get("name", f"Waypoint {_idx + 1}")
            if _idx + 1 < len(_wps)
            else f"Waypoint {_idx + 1}"
        )

        _next_entry = {
            "name": _new_name,
            "primary_gate": primary_gate_selector.value,
            "static_cache": _sc_base,
            "point": {
                g: round(float(_new_vec[i]), 5) for i, g in enumerate(all_gate_names)
            },
        }
        if _idx + 1 < len(_wps):
            _wps[_idx + 1] = _next_entry
        else:
            _wps.append(_next_entry)
        set_waypoints(_wps)

    prev_btn = mo.ui.button(label="← Previous Slide", on_click=_prev).style(
        {"width": "fit-content", "white-space": "nowrap"}
    )
    next_btn = mo.ui.button(label="Confirm & Next Slide →", on_click=_next).style(
        {"width": "fit-content", "white-space": "nowrap"}
    )
    reset_btn = mo.ui.button(label="Reset Sequence", on_click=_reset).style(
        {"width": "fit-content", "white-space": "nowrap"}
    )

    set_manual_btn = mo.ui.button(
        label="Set P_{k+1} from (x, y)", on_click=_apply_manual
    ).style({"width": "fit-content", "white-space": "nowrap"})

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
    _wps = get_waypoints()
    _p_next = _wps[slide_idx + 1]["point"] if slide_idx + 1 < len(_wps) else None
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
                f"{s} Selected Ray P{slide_idx}→P{slide_idx + 1}",
                f"{s} Retuning at P{slide_idx}",
                f"{s} 1D Ray Blips",
            )
        ],
    )

    for _row_i, _s_name in enumerate(sensor_names, start=1):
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
                marker=dict(
                    color="#00ff00", size=11, line=dict(color="black", width=2)
                ),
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

        # Calculate the exact xaxis name for (row=_row_i, col=1)
        _ax_idx = (_row_i - 1) * 3 + 1
        _x_anchor = "x" if _ax_idx == 1 else f"x{_ax_idx}"

        _live_fig.update_xaxes(
            range=[float(x_min.value), float(x_max.value)],
            constrain="domain",
            row=_row_i,
            col=1,
        )
        _live_fig.update_yaxes(
            range=[float(y_min.value), float(y_max.value)],
            scaleanchor=_x_anchor,
            scaleratio=1,
            constrain="domain",
            row=_row_i,
            col=1,
        )

        _vs_grid, _sig, _best_vs = retune_curves[_s_name]
        _live_fig.add_trace(
            go.Scatter(x=_vs_grid, y=_sig, mode="lines", showlegend=False),
            row=_row_i,
            col=2,
        )
        _live_fig.add_vline(
            x=_best_vs, line_dash="dash", line_color="red", row=_row_i, col=2
        )

        if _v_next is not None:
            _t_grid = np.linspace(0.0, 1.0, 150)
            _ray_vecs = (
                retuned_v_curr[None, :]
                + _t_grid[:, None] * (_v_next - retuned_v_curr)[None, :]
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

    _live_fig.update_layout(
        height=360 * _n_s, title_text="Step 2: Live Trajectory, Retuning & Ray Blips"
    )
    mo.ui.plotly(_live_fig)


@app.cell
def _(mo, SortableWaypoints):
    sortable_waypoints = mo.ui.anywidget(SortableWaypoints())

    return (sortable_waypoints,)


@app.cell
def _(
    active_device_schema,
    get_slide_idx,
    get_waypoints,
    json,
    mo,
    sortable_waypoints,
):
    _wps = get_waypoints()
    _idx = get_slide_idx()

    _shuttle_doc = {
        "device": active_device_schema,
        "points": _wps,
    }

    _shuttle_json_str = json.dumps(_shuttle_doc, indent=2)
    _device_json_str = json.dumps(active_device_schema, indent=2)

    json_editor = mo.ui.code_editor(
        value=_shuttle_json_str,
        language="json",
        label="Shuttle Configuration JSON (shuttle-configuration.schema.json)",
        min_height=260,
    )

    apply_json_btn = mo.ui.run_button(label="Apply / Load Shuttle JSON")

    download_shuttle_json = mo.download(
        data=_shuttle_json_str.encode("utf-8"),
        filename="shuttle_configuration.json",
        mimetype="application/json",
        label="Export shuttle_configuration.json",
    )

    download_device_json = mo.download(
        data=_device_json_str.encode("utf-8"),
        filename="device.json",
        mimetype="application/json",
        label="Export device.json",
    )

    _rows = [
        {
            "Sequence": i,
            "Waypoint": w.get("name", f"Waypoint {i}"),
            "Primary Gate": w.get("primary_gate", ""),
            "_active": i == _idx,
            **{k: round(float(v), 5) for k, v in w.get("point", {}).items()},
        }
        for i, w in enumerate(_wps)
    ]

    # Synchronize the widget with the current waypoint state.
    sortable_waypoints.widget.rows = _rows

    mo.vstack(
        [
            mo.md(
                "### Schema-Compliant Shuttle Configuration (Import / Edit / Export)"
            ),
            mo.md("Drag the ☰ handle to reorder waypoints."),
            sortable_waypoints,
            json_editor,
            mo.hstack(
                [
                    apply_json_btn,
                    download_shuttle_json,
                    download_device_json,
                ]
            ),
        ]
    )

    return apply_json_btn, json_editor


@app.cell
def _(
    sortable_waypoints,
    get_waypoints,
    get_slide_idx,
    get_reorder_revision,
    set_waypoints,
    set_slide_idx,
    set_last_click,
    set_reorder_revision,
):
    _revision = sortable_waypoints.value.get("revision", 0)
    _event = sortable_waypoints.value.get("event", {})

    if _revision > get_reorder_revision() and _event:
        _wps = list(get_waypoints())
        _idx = get_slide_idx()

        _type = _event.get("type")
        _changed = False

        if _type == "reorder":
            _order = _event.get("order", [])

            if len(_order) == len(_wps) and sorted(_order) == list(range(len(_wps))):
                _new_idx = _order.index(_idx)

                _wps = [_wps[i] for i in _order]
                _idx = _new_idx
                _changed = True

        elif _type == "delete":
            _delete_idx = _event.get("index", -1)

            if (
                isinstance(_delete_idx, int)
                and 0 <= _delete_idx < len(_wps)
                and len(_wps) > 1
            ):
                _wps.pop(_delete_idx)

                if _delete_idx < _idx:
                    _idx -= 1
                elif _delete_idx == _idx:
                    _idx = min(_idx, len(_wps) - 1)

                _changed = True

        elif _type == "rename":
            _rename_idx = _event.get("index", -1)
            _name = str(_event.get("name", "")).strip()

            if isinstance(_rename_idx, int) and 0 <= _rename_idx < len(_wps) and _name:
                _wps[_rename_idx] = {
                    **_wps[_rename_idx],
                    "name": _name,
                }

                _changed = True

        # Mark the event as handled.
        set_reorder_revision(_revision)

        if _changed:
            set_waypoints(_wps)
            set_slide_idx(_idx)
            set_last_click(None)


@app.cell
def _(
    all_gate_names,
    apply_json_btn,
    json,
    json_editor,
    plunger_names,
    set_last_click,
    set_slide_idx,
    set_waypoints,
):
    if apply_json_btn.value:
        try:
            _loaded = json.loads(json_editor.value)
            _pts_raw = (
                _loaded.get("points", [])
                if isinstance(_loaded, dict)
                else (_loaded if isinstance(_loaded, list) else [])
            )
            if isinstance(_pts_raw, list) and len(_pts_raw) >= 1:
                _normalized = []
                for _item in _pts_raw:
                    if (
                        isinstance(_item, dict)
                        and "point" in _item
                        and "static_cache" in _item
                    ):
                        _pt_dict = {
                            g: float(_item["point"].get(g, 0.0)) for g in all_gate_names
                        }
                        _sc = _item["static_cache"]
                        _normalized.append(
                            {
                                "name": str(
                                    _item.get("name", f"Waypoint {len(_normalized)}")
                                ),
                                "primary_gate": str(
                                    _item.get("primary_gate", plunger_names[0])
                                ),
                                "static_cache": {
                                    "v0": {
                                        g: float(_sc.get("v0", {}).get(g, 0.0))
                                        for g in all_gate_names
                                    },
                                    "x": {
                                        g: float(_sc.get("x", {}).get(g, 0.0))
                                        for g in all_gate_names
                                    },
                                    "y": {
                                        g: float(_sc.get("y", {}).get(g, 0.0))
                                        for g in all_gate_names
                                    },
                                    "x_min": _sc.get("x_min"),
                                    "x_max": _sc.get("x_max"),
                                    "y_min": _sc.get("y_min"),
                                    "y_max": _sc.get("y_max"),
                                },
                                "point": _pt_dict,
                            }
                        )
                if _normalized:
                    set_waypoints(_normalized)
                    set_slide_idx(0)
                    set_last_click(None)
        except Exception as _e:
            print(f"Invalid JSON sequence: {_e}")


if __name__ == "__main__":
    app.run()
