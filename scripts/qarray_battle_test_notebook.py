import marimo

__generated_with = "0.25.2"
app = marimo.App(width="full")


@app.cell
def _():
    import copy
    import json

    import marimo as mo
    import matplotlib.pyplot as plt
    import numpy as np
    import plotly.graph_objects as go
    import yaml
    from plotly.subplots import make_subplots
    from qarray import ChargeSensedDotArray
    from qarray.noise_models import WhiteNoise
    from scipy.signal import find_peaks

    import generate_device_config
    from sortable_waypoints import SortableWaypoints

    return (
        json,
        copy,
        yaml,
        np,
        plt,
        go,
        make_subplots,
        mo,
        find_peaks,
        ChargeSensedDotArray,
        WhiteNoise,
        generate_device_config,
        SortableWaypoints,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        "# Quantum-dot navigation and interactive shuttling\nOne shared device for Ray Navigation, Static 2D, and Shuttle Sequence."
    )


@app.cell
def _(mo):
    device_selector = mo.ui.radio(
        options={"2-Dot": 2, "3-Dot": 3, "5-Dot": 5, "6-Dot": 6},
        value="2-Dot",
        label="Device",
    )
    config_controls = mo.ui.dictionary(
        {
            "seed": mo.ui.number(value=42, step=1, label="Random Seed", debounce=True),
            "ec_mean": mo.ui.number(
                value=0.013, step=0.001, label="E_c Mean (V)", debounce=True
            ),
            "ec_std": mo.ui.number(
                value=0.0, step=0.0005, label="E_c Std (V)", debounce=True
            ),
            "dd_mean": mo.ui.number(
                value=12.5, step=0.5, label="C_interdot Mean", debounce=True
            ),
            "dd_std": mo.ui.number(
                value=0.0, step=0.5, label="C_interdot Std", debounce=True
            ),
            "ds_mean": mo.ui.number(
                value=6.25, step=0.25, label="C_dot_sensor Mean", debounce=True
            ),
            "ds_std": mo.ui.number(
                value=0.0, step=0.25, label="C_dot_sensor Std", debounce=True
            ),
            "noise_mean": mo.ui.number(
                value=0.05, step=0.01, label="Noise Amp Mean", debounce=True
            ),
            "noise_std": mo.ui.number(
                value=0.0, step=0.005, label="Noise Amp Std", debounce=True
            ),
        }
    )
    regen_btn = mo.ui.button(label="Regenerate Config", kind="warn")
    load_config_file = mo.ui.file(
        filetypes=[".json", ".yml", ".yaml"],
        multiple=False,
        label="Load Device / Shuttle Config",
    )
    view_mode = mo.ui.radio(
        options={
            "Ray Navigation": "ray",
            "Static 2D": "static",
            "Shuttle Sequence": "shuttle",
        },
        value="Ray Navigation",
        label="Mode",
    )
    resolution_slider = mo.ui.slider(
        start=40, stop=400, step=20, value=200, label="Resolution"
    )
    return (
        device_selector,
        config_controls,
        regen_btn,
        load_config_file,
        view_mode,
        resolution_slider,
    )


@app.cell
def _(generate_device_config):
    def to_device_schema(cfg):
        p = cfg.get("physical_parameters", {})
        std = p.get("stds", {})
        n = int(cfg.get("n_dots", 3))
        defaults = generate_device_config.DEFAULT_PARAMS

        def cap(name, std_name):
            return {
                "mean": float(p.get(name, defaults[name])),
                "std": float(std.get(std_name, 0.0)),
            }

        return {
            "name": cfg.get("name", f"QArrayDevice_{n}dot"),
            "geometry": {"n_dots": n, "dots_per_sensor": 3},
            "physics": {
                "charge_carrier": str(p.get("charge_carrier", "electrons")),
                "temperature": float(p.get("temperature", 0.1)),
                "charging_energy": {
                    "mean": float(p.get("charging_energy", 0.013)),
                    "std": float(std.get("charging_energy_std", 0.0)),
                },
                "capacitances": {
                    "dot_dot": cap("dot_dot_cap", "dot_dot_cap_std"),
                    "dot_dot_diagonal": cap("dot_dot_diag_cap", "dot_dot_diag_cap_std"),
                    "dot_sensor": cap("dot_sensor_cap", "dot_sensor_cap_std"),
                    "sensor_gate_dot": cap(
                        "sensor_gate_dot_cap", "sensor_gate_dot_cap_std"
                    ),
                },
            },
            "sensors": {
                "coupling_factors": list(
                    cfg.get("coupling_factors", [0.85, 0.95, 0.75][: min(3, n)])
                )
                or [0.85],
                "coulomb_peak_width": float(p.get("coulomb_peak_width", 0.0005)),
            },
            "noise": {
                "amplitude": {
                    "mean": float(p.get("noise_amplitude", 0.05)),
                    "std": float(std.get("noise_amplitude_std", 0.0)),
                }
            },
            "generation": {"seed": p.get("seed")},
        }

    def from_device_schema(doc):
        p = doc["physics"]
        c = p["capacitances"]
        return generate_device_config.generate_device_config(
            n_dots=int(doc["geometry"]["n_dots"]),
            seed=doc.get("generation", {}).get("seed"),
            charging_energy=float(p["charging_energy"]["mean"]),
            charging_energy_std=float(p["charging_energy"].get("std", 0)),
            dot_dot_cap=float(c["dot_dot"]["mean"]),
            dot_dot_cap_std=float(c["dot_dot"].get("std", 0)),
            dot_dot_diag_cap=float(c["dot_dot_diagonal"]["mean"]),
            dot_dot_diag_cap_std=float(c["dot_dot_diagonal"].get("std", 0)),
            dot_sensor_cap=float(c["dot_sensor"]["mean"]),
            dot_sensor_cap_std=float(c["dot_sensor"].get("std", 0)),
            sensor_gate_dot_cap=float(c["sensor_gate_dot"]["mean"]),
            sensor_gate_dot_cap_std=float(c["sensor_gate_dot"].get("std", 0)),
            noise_amplitude=float(doc["noise"]["amplitude"]["mean"]),
            noise_amplitude_std=float(doc["noise"]["amplitude"].get("std", 0)),
            temperature=float(p["temperature"]),
            coulomb_peak_width=float(doc["sensors"]["coulomb_peak_width"]),
            charge_carrier=str(p["charge_carrier"]),
        )

    return to_device_schema, from_device_schema


@app.cell
def _(
    ChargeSensedDotArray,
    WhiteNoise,
    config_controls,
    device_selector,
    from_device_schema,
    generate_device_config,
    json,
    load_config_file,
    np,
    regen_btn,
    to_device_schema,
    yaml,
):
    _ = regen_btn.value
    n_selected = int(device_selector.value)
    active_device_config = None
    active_device_schema = None
    uploaded_points_from_file = None
    upload_signature = None
    if load_config_file.value:
        _f = load_config_file.value[0]
        upload_signature = (_f.name, bytes(_f.contents))
        try:
            parsed = (
                json.loads(_f.contents.decode())
                if _f.name.lower().endswith(".json")
                else yaml.safe_load(_f.contents.decode())
            )
            if isinstance(parsed, dict):
                if "device" in parsed and "points" in parsed:
                    active_device_schema = parsed["device"]
                    active_device_config = from_device_schema(active_device_schema)
                    uploaded_points_from_file = parsed["points"]
                elif "geometry" in parsed and "physics" in parsed:
                    active_device_schema = parsed
                    active_device_config = from_device_schema(parsed)
                elif "n_dots" in parsed and "capacitances" in parsed:
                    active_device_config = parsed
        except Exception as e:
            print(f"Device import failed: {e}")
    if (
        active_device_config is None
        or int(active_device_config.get("n_dots", -1)) != n_selected
    ):
        c = config_controls.value
        active_device_config = generate_device_config.generate_device_config(
            n_dots=n_selected,
            seed=int(c["seed"]) if c["seed"] is not None else None,
            charging_energy=float(c["ec_mean"]),
            charging_energy_std=float(c["ec_std"]),
            dot_dot_cap=float(c["dd_mean"]),
            dot_dot_cap_std=float(c["dd_std"]),
            dot_sensor_cap=float(c["ds_mean"]),
            dot_sensor_cap_std=float(c["ds_std"]),
            noise_amplitude=float(c["noise_mean"]),
            noise_amplitude_std=float(c["noise_std"]),
        )
        active_device_schema = None
        uploaded_points_from_file = None
    if active_device_schema is None:
        active_device_schema = to_device_schema(active_device_config)
    n_dots = int(active_device_config["n_dots"])
    n_plungers = n_dots
    n_sensors = (n_dots - 1) // 3 + 1
    plunger_names = [f"P{_i + 1}" for _i in range(n_plungers)]
    sensor_names = [f"S{_i + 1}" for _i in range(n_sensors)]
    all_gate_names = plunger_names + sensor_names
    n_gates = len(all_gate_names)
    caps = active_device_config["capacitances"]
    Cdd, Cgd, Cds, Cgs = (
        np.array(caps[_k], dtype=float) for _k in ("Cdd", "Cgd", "Cds", "Cgs")
    )
    phys_params = active_device_config.get("physical_parameters", {})
    charging_energy = float(phys_params.get("charging_energy", 0.013))
    active_device = ChargeSensedDotArray(
        Cdd=Cdd,
        Cgd=Cgd,
        Cds=Cds,
        Cgs=Cgs,
        charge_carrier=str(phys_params.get("charge_carrier", "electrons")),
        coulomb_peak_width=float(phys_params.get("coulomb_peak_width", 0.0005)),
        T=float(phys_params.get("temperature", 0.1)),
        noise_model=WhiteNoise(
            amplitude=float(phys_params.get("noise_amplitude", 0.05))
        ),
    )
    carrier_sign = -1 if active_device.charge_carrier == "electrons" else 1
    device_key = json.dumps(active_device_schema, sort_keys=True)
    return (
        active_device_config,
        active_device_schema,
        uploaded_points_from_file,
        upload_signature,
        n_dots,
        n_plungers,
        n_sensors,
        n_gates,
        plunger_names,
        sensor_names,
        all_gate_names,
        Cdd,
        Cgd,
        Cds,
        Cgs,
        charging_energy,
        active_device,
        carrier_sign,
        device_key,
    )


@app.cell
def _(
    active_device_config,
    active_device_schema,
    config_controls,
    device_selector,
    json,
    load_config_file,
    mo,
    regen_btn,
    yaml,
):
    p = active_device_config.get("physical_parameters", {})
    n = active_device_config["n_dots"]

    def dl(data, filename, label, mimetype="application/json"):
        return mo.download(data=data, filename=filename, label=label, mimetype=mimetype)

    device_downloads = mo.hstack(
        [
            dl(
                json.dumps(active_device_config, indent=2).encode(),
                f"device_config_{n}dot.json",
                "Save Device Config JSON",
            ),
            dl(
                yaml.safe_dump(active_device_config).encode(),
                f"device_config_{n}dot.yml",
                "Save Device Config YAML",
                "text/yaml",
            ),
            dl(
                json.dumps(active_device_schema, indent=2).encode(),
                f"device_schema_{n}dot.json",
                "Save Device Schema",
            ),
        ]
    )
    config_panel = mo.accordion(
        {
            "Physical Parameters & Device Config": mo.vstack(
                [
                    mo.hstack(
                        [
                            device_selector,
                            config_controls["seed"],
                            regen_btn,
                            load_config_file,
                        ]
                    ),
                    mo.hstack(
                        [
                            config_controls[_k]
                            for _k in ("ec_mean", "ec_std", "noise_mean", "noise_std")
                        ]
                    ),
                    mo.hstack(
                        [
                            config_controls[_k]
                            for _k in ("dd_mean", "dd_std", "ds_mean", "ds_std")
                        ]
                    ),
                    device_downloads,
                    mo.md(
                        f"**Active:** {n} dots | seed {p.get('seed')} | E_c {p.get('charging_energy', 0.013):.4f} V"
                    ),
                ]
            )
        }
    )
    return (config_panel,)


@app.cell
def _(mo, charging_energy, plunger_names, n_sensors, resolution_slider):
    start_val = -4 * charging_energy
    end_val = 4 * charging_energy
    step_val = (end_val - start_val) / 50
    ray_dict = {}
    for _p in plunger_names:
        ray_dict[f"{_p}_start"] = mo.ui.slider(
            start=start_val,
            stop=end_val,
            step=step_val,
            value=0.0,
            label=f"{_p} Start (V)",
        )
        ray_dict[f"{_p}_end"] = mo.ui.slider(
            start=start_val,
            stop=end_val,
            step=step_val,
            value=-charging_energy if _p in ("P1", "P2") else 0.0,
            label=f"{_p} End (V)",
        )
    for _i in range(n_sensors):
        _p = f"S{_i + 1}"
        ray_dict[f"{_p}_start"] = mo.ui.slider(
            start=start_val,
            stop=end_val,
            step=step_val / 20,
            value=0.0,
            label=f"{_p} Start (V)",
        )
        ray_dict[f"{_p}_end"] = mo.ui.slider(
            start=start_val,
            stop=end_val,
            step=step_val / 20,
            value=0.0,
            label=f"{_p} End (V)",
        )
    ray_controls = mo.ui.dictionary(ray_dict)
    ray_axis = mo.ui.dropdown(
        options=plunger_names, value=plunger_names[0], label="Shared Axis"
    )
    commit_btn = mo.ui.run_button(label="Ray End is new start")
    ray_reset_btn = mo.ui.run_button(label="Reset State")
    ray_panel = mo.vstack(
        [
            mo.md("### Ray Navigation"),
            *[
                mo.hstack([ray_controls[f"{_p}_start"], ray_controls[f"{_p}_end"]])
                for _p in plunger_names + [f"S{_i + 1}" for _i in range(n_sensors)]
            ],
            mo.hstack([resolution_slider, commit_btn, ray_reset_btn, ray_axis]),
        ]
    )
    return ray_controls, ray_axis, commit_btn, ray_reset_btn, ray_panel


@app.cell
def _(mo):
    get_state, set_state = mo.state([])
    get_history, set_history = mo.state([])
    get_ray_revision, set_ray_revision = mo.state((None, 0, 0))
    return (
        get_state,
        set_state,
        get_history,
        set_history,
        get_ray_revision,
        set_ray_revision,
    )


@app.cell
def _(
    active_device,
    all_gate_names,
    carrier_sign,
    charging_energy,
    commit_btn,
    device_key,
    find_peaks,
    get_history,
    get_ray_revision,
    get_state,
    n_dots,
    n_gates,
    n_sensors,
    np,
    mo,
    plunger_names,
    ray_axis,
    ray_controls,
    ray_reset_btn,
    resolution_slider,
    set_history,
    set_ray_revision,
    set_state,
    plt,
    view_mode,
):
    ray_fig = None
    ray_summary = None
    if view_mode.value == "ray":
        values = ray_controls.value
        v_start = np.array(
            [values[f"{_g}_start"] for _g in all_gate_names], dtype=float
        )
        v_end = np.array([values[f"{_g}_end"] for _g in all_gate_names], dtype=float)
        lam = np.linspace(0, 1, int(resolution_slider.value))
        _vg = v_start[None, :] + lam[:, None] * (v_end - v_start)[None, :]
        sensor, ideal = active_device.charge_sensor_open(carrier_sign * _vg)
        final_charges = ideal[-1].astype(int)
        blip_signal = np.abs(np.gradient(sensor[:, 0], lam))
        threshold = max(0.18, float(np.median(blip_signal) + 2 * np.std(blip_signal)))
        _peaks, _ = find_peaks(
            blip_signal,
            height=threshold,
            prominence=0.12,
            distance=max(5, len(lam) // 20),
        )
        charge_configs = []
        for _q in ideal:
            qt = tuple(_q.astype(int))
            if not charge_configs or charge_configs[-1] != qt:
                charge_configs.append(qt)
        key, old_commit, old_reset = get_ray_revision()
        if key != device_key or ray_reset_btn.value != old_reset:
            set_state([0] * n_dots)
            set_history([])
            set_ray_revision((device_key, commit_btn.value, ray_reset_btn.value))
        elif commit_btn.value != old_commit:
            history = list(get_history())
            history.append(
                {
                    "step": len(history) + 1,
                    "start": list(get_state()[:n_dots]),
                    "end": final_charges.tolist(),
                    "plungers_end": v_end[:n_dots].round(2).tolist(),
                    "blips": len(_peaks),
                }
            )
            set_history(history)
            set_state(final_charges.tolist())
            set_ray_revision((device_key, commit_btn.value, ray_reset_btn.value))
        # Preserve old ray outputs: CSD slices, blip traces, and conduction-band profile.
        from matplotlib import gridspec

        _rows = 2 * n_sensors + 1
        ray_fig = plt.figure(figsize=(15, 3.2 * _rows))
        gs = gridspec.GridSpec(_rows, 3, width_ratios=[1, 1, 0.05], figure=ray_fig)
        _idx = plunger_names.index(ray_axis.value)
        pair_indices = [_i for _i in (_idx - 1, _idx) if 0 <= _i < n_dots - 1]
        p_grid = np.linspace(-5 * charging_energy, 2 * charging_energy, 255)
        px, py = np.meshgrid(p_grid, p_grid)
        for _s in range(n_sensors):
            images = []
            for _col, _i in enumerate(pair_indices):
                vg_slice = np.tile(v_end, (255, 255, 1))
                vg_slice[:, :, _i] = px
                vg_slice[:, :, _i + 1] = py
                _sig, _ = active_device.charge_sensor_open(
                    carrier_sign * vg_slice.reshape(-1, n_gates)
                )
                _z = _sig[:, _s].reshape(255, 255)
                _grad = np.hypot(*np.gradient(_z))
                _ax = ray_fig.add_subplot(gs[_s, _col])
                _im = _ax.imshow(
                    _grad,
                    origin="lower",
                    extent=[p_grid[0], p_grid[-1], p_grid[0], p_grid[-1]],
                    cmap="viridis",
                    aspect="auto",
                )
                images.append(_im)
                _ax.plot(
                    [v_start[_i], v_end[_i]],
                    [v_start[_i + 1], v_end[_i + 1]],
                    color="red",
                    lw=2,
                )
                _ax.scatter(
                    [v_start[_i]], [v_start[_i + 1]], color="lime", edgecolors="black"
                )
                _ax.scatter([v_end[_i]], [v_end[_i + 1]], color="red", marker="x")
                _ax.set(
                    xlabel=plunger_names[_i],
                    ylabel=plunger_names[_i + 1],
                    title=f"CSD S{_s + 1}",
                )
            if images:
                ray_fig.colorbar(
                    images[0],
                    cax=ray_fig.add_subplot(gs[_s, 2]),
                    label="|gradient CSD|",
                )
            _ax = ray_fig.add_subplot(gs[n_sensors + _s, :])
            _sig = np.gradient(sensor[:, _s], lam)
            _ax.plot(lam, _sig, label=f"S{_s + 1} dI/dlambda")
            _ax.axhline(threshold, color="red", linestyle=":", label="Threshold")
            _ax.set(
                xlabel="Ray progress",
                ylabel="Differentiated signal",
                title=f"Ray blips S{_s + 1}",
            )
            _ax.legend()
        _ax = ray_fig.add_subplot(gs[2 * n_sensors, :])
        inv = active_device.cdd_inv_full[:n_dots, :n_dots]
        induced = active_device.cgd_full[:n_dots, :] @ v_end
        bottoms = 50.0 - (inv @ induced) * 90.0
        x = np.linspace(0, n_dots, 600)
        U = np.full_like(x, 50.0)
        U += 100 * (np.exp(-((x / 0.18) ** 2)) + np.exp(-(((x - n_dots) / 0.18) ** 2)))
        for _i in range(n_dots):
            U -= (50 - bottoms[_i]) * np.exp(-(((x - _i - 0.5) / 0.28) ** 2))
            _ax.text(
                _i + 0.5,
                min(-90.0, float(U.min()) - 25) + 8,
                f"{plunger_names[_i]} ({v_end[_i]:+.2f}V)\n(n={final_charges[_i]})",
                ha="center",
            )
            for e in range(int(final_charges[_i])):
                _ax.hlines(
                    bottoms[_i] + 8 + 25 * e,
                    _i + 0.32,
                    _i + 0.68,
                    color="#1f77b4",
                    lw=2,
                )
        _ax.plot(x, U, "k-", label="Conduction band")
        _ax.axhline(0, color="gray", linestyle="--", label="Fermi level")
        _ax.set(
            xlim=(0, n_dots),
            ylim=(min(-90.0, float(U.min()) - 25), max(95.0, float(U.max()) + 30)),
            xlabel="Dot position",
            ylabel="Potential (meV)",
            title=f"Conduction band and occupancy: {final_charges.tolist()}",
        )
        _ax.legend()
        ray_fig.tight_layout()
        hist = get_history()
        ray_summary = mo.vstack(
            [
                mo.md(
                    f"**Ray states:** {' → '.join(map(str, charge_configs))}  |  **Blips:** {len(_peaks)}"
                ),
                mo.ui.table(hist)
                if hist
                else mo.md("No committed navigation steps yet."),
            ]
        )
    return ray_fig, ray_summary


@app.cell
def _(mo):
    get_static_cache, set_static_cache = mo.state({})
    get_static_revision, set_static_revision = mo.state((0, None, None))
    return get_static_cache, set_static_cache, get_static_revision, set_static_revision


@app.cell
def _(
    all_gate_names,
    charging_energy,
    get_static_cache,
    mo,
    resolution_slider,
    set_static_cache,
    json,
):
    cached = get_static_cache()

    def on_group(group, gate):
        def update(val):
            current = dict(get_static_cache())
            inner = dict(current.get(group, {}))
            inner[gate] = val
            current[group] = inner
            set_static_cache(current)

        return update

    def on_bound(key):
        def update(val):
            set_static_cache({**get_static_cache(), key: val})

        return update

    v0_controls = mo.ui.dictionary(
        {
            _g: mo.ui.number(
                value=cached.get("v0", {}).get(_g, 0.0),
                step=0.001,
                debounce=True,
                on_change=on_group("v0", _g),
            )
            for _g in all_gate_names
        }
    )
    x_controls = mo.ui.dictionary(
        {
            _g: mo.ui.number(
                value=cached.get("x", {}).get(_g, float(_i == 0)),
                step=0.001,
                debounce=True,
                on_change=on_group("x", _g),
            )
            for _i, _g in enumerate(all_gate_names)
        }
    )
    y_controls = mo.ui.dictionary(
        {
            _g: mo.ui.number(
                value=cached.get("y", {}).get(_g, float(_i == 1)),
                step=0.001,
                debounce=True,
                on_change=on_group("y", _g),
            )
            for _i, _g in enumerate(all_gate_names)
        }
    )
    bound = 50 * charging_energy

    def domain_input(key, default):
        return mo.ui.number(
            start=-bound,
            stop=bound,
            step=max(bound / 25, 0.00001),
            value=cached.get(key) if cached.get(key) is not None else default,
            debounce=True,
            on_change=on_bound(key),
        )

    x_min = domain_input("x_min", -charging_energy)
    x_max = domain_input("x_max", charging_energy)
    y_min = domain_input("y_min", -charging_energy)
    y_max = domain_input("y_max", charging_energy)
    static_reset_btn = mo.ui.run_button(label="Reset Static Cache")
    static_load_file = mo.ui.file(
        filetypes=[".json"], multiple=False, label="Load Static Cache"
    )

    def save_static(_):
        try:
            import crossfiledialog

            path = crossfiledialog.save_file(title="Save Static JSON As")
            if path:
                with open(path if path.endswith(".json") else path + ".json", "w") as f:
                    json.dump(get_static_cache(), f, indent=2)
        except ImportError:
            print(
                "Install crossfiledialog to use Save As; browser download remains available."
            )

    static_save_btn = mo.ui.button(label="Save JSON As...", on_click=save_static)
    static_download = mo.download(
        data=json.dumps(cached, indent=2).encode(),
        filename="static_2d.json",
        mimetype="application/json",
        label="Download Static Cache",
    )
    static_matrix = mo.vstack(
        [
            mo.md(
                r"### Virtual Gate Basis: $\mathbf{V}=\mathbf{V}_0+x\mathbf{X}+y\mathbf{Y}$"
            ),
            mo.hstack(
                [mo.md("**Axis**")] + [mo.md(f"**{_g}**") for _g in all_gate_names],
                widths="equal",
            ),
            mo.hstack(
                [mo.md("**V0**")] + [v0_controls[_g] for _g in all_gate_names],
                widths="equal",
            ),
            mo.hstack(
                [mo.md("**X**")] + [x_controls[_g] for _g in all_gate_names],
                widths="equal",
            ),
            mo.hstack(
                [mo.md("**Y**")] + [y_controls[_g] for _g in all_gate_names],
                widths="equal",
            ),
        ]
    )
    static_panel = mo.vstack(
        [
            mo.hstack(
                [static_save_btn, static_download, static_load_file, static_reset_btn]
            ),
            static_matrix,
            mo.hstack([mo.md("x range"), x_min, x_max, mo.md("y range"), y_min, y_max]),
            resolution_slider,
        ]
    )
    return (
        v0_controls,
        x_controls,
        y_controls,
        x_min,
        x_max,
        y_min,
        y_max,
        static_reset_btn,
        static_load_file,
        static_save_btn,
        static_panel,
    )


@app.cell
def _(
    device_key,
    get_static_revision,
    json,
    set_static_cache,
    set_static_revision,
    static_load_file,
    static_reset_btn,
):
    previous_reset, previous_key, previous_file = get_static_revision()
    if previous_key != device_key or static_reset_btn.value != previous_reset:
        set_static_cache({})
        set_static_revision((static_reset_btn.value, device_key, None))
    elif static_load_file.value:
        _f = static_load_file.value[0]
        signature = (_f.name, bytes(_f.contents))
        try:
            data = json.loads(_f.contents.decode())
            if isinstance(data, dict) and signature != previous_file:
                set_static_revision((static_reset_btn.value, device_key, signature))
                set_static_cache(data)
        except Exception as e:
            print(f"Invalid static cache: {e}")


@app.cell
def _(
    active_device,
    all_gate_names,
    carrier_sign,
    mo,
    np,
    plt,
    resolution_slider,
    v0_controls,
    x_controls,
    y_controls,
    x_min,
    x_max,
    y_min,
    y_max,
    view_mode,
):
    static_fig = None
    if view_mode.value == "static":
        v0 = np.array([v0_controls.value[_g] for _g in all_gate_names], float)
        xv = np.array([x_controls.value[_g] for _g in all_gate_names], float)
        yv = np.array([y_controls.value[_g] for _g in all_gate_names], float)
        r = int(resolution_slider.value)
        _xx, _yy = np.meshgrid(
            np.linspace(x_min.value, x_max.value, r),
            np.linspace(y_min.value, y_max.value, r),
        )
        _vg = (
            v0[None, :]
            + _xx.ravel()[:, None] * xv[None, :]
            + _yy.ravel()[:, None] * yv[None, :]
        )
        response, _ = active_device.charge_sensor_open(carrier_sign * _vg)
        count = response.shape[1] if response.ndim == 2 else 1
        static_fig, axs = plt.subplots(count, 1, figsize=(12, 4 * count), squeeze=False)
        for _i in range(count):
            _z = (response[:, _i] if response.ndim == 2 else response).reshape(r, r)
            _grad = np.hypot(*np.gradient(_z))
            _ax = axs[_i, 0]
            _im = _ax.imshow(
                _grad,
                origin="lower",
                extent=[_xx.min(), _xx.max(), _yy.min(), _yy.max()],
                cmap="viridis",
                aspect="equal",
            )
            _ax.set(
                xlabel="Virtual X (V)",
                ylabel="Virtual Y (V)",
                title=f"Sensor S{_i + 1}: |gradient CSD|",
            )
            static_fig.colorbar(_im, ax=_ax)
        static_fig.tight_layout()
    return (static_fig,)


@app.cell
def _(mo):
    get_waypoints, set_waypoints = mo.state([])
    get_slide_idx, set_slide_idx = mo.state(0)
    get_last_click, set_last_click = mo.state(None)
    get_shuttle_device_key, set_shuttle_device_key = mo.state(None)
    get_shuttle_upload_signature, set_shuttle_upload_signature = mo.state(None)
    get_widget_revision, set_widget_revision = mo.state(0)
    return (
        get_waypoints,
        set_waypoints,
        get_slide_idx,
        set_slide_idx,
        get_last_click,
        set_last_click,
        get_shuttle_device_key,
        set_shuttle_device_key,
        get_shuttle_upload_signature,
        set_shuttle_upload_signature,
        get_widget_revision,
        set_widget_revision,
    )


@app.cell
def _(
    all_gate_names,
    charging_energy,
    device_key,
    get_shuttle_device_key,
    get_shuttle_upload_signature,
    mo,
    plunger_names,
    set_last_click,
    set_slide_idx,
    set_shuttle_device_key,
    set_shuttle_upload_signature,
    set_waypoints,
    upload_signature,
    uploaded_points_from_file,
):
    def default_waypoint():
        p0 = {
            _g: round(-4 * charging_energy, 5) if _g.startswith("P") else 0.0
            for _g in all_gate_names
        }
        return {
            "name": "Waypoint 0",
            "primary_gate": plunger_names[0],
            "point": p0,
            "static_cache": {
                "v0": dict(p0),
                "x": {_g: float(_i == 0) for _i, _g in enumerate(all_gate_names)},
                "y": {_g: float(_i == 1) for _i, _g in enumerate(all_gate_names)},
                "x_min": -2 * charging_energy,
                "x_max": 6 * charging_energy,
                "y_min": -2 * charging_energy,
                "y_max": 6 * charging_energy,
            },
        }

    if (
        get_shuttle_device_key() != device_key
        or get_shuttle_upload_signature() != upload_signature
    ):
        _pts = (
            uploaded_points_from_file
            if isinstance(uploaded_points_from_file, list) and uploaded_points_from_file
            else [default_waypoint()]
        )
        set_waypoints(_pts)
        set_slide_idx(0)
        set_last_click(None)
        set_shuttle_device_key(device_key)
        set_shuttle_upload_signature(upload_signature)
    return (default_waypoint,)


@app.cell
def _(all_gate_names, charging_energy, mo, plunger_names):
    primary_gate_selector = mo.ui.dropdown(
        options=plunger_names, value=plunger_names[0], label="Primary Gate"
    )
    shuttle_x_controls = mo.ui.dictionary(
        {
            _g: mo.ui.number(value=float(_i == 0), step=0.05, debounce=True)
            for _i, _g in enumerate(all_gate_names)
        }
    )
    shuttle_y_controls = mo.ui.dictionary(
        {
            _g: mo.ui.number(value=float(_i == 1), step=0.05, debounce=True)
            for _i, _g in enumerate(all_gate_names)
        }
    )
    shuttle_x_min = mo.ui.number(
        value=round(-2 * charging_energy, 4), step=0.005, label="x min"
    )
    shuttle_x_max = mo.ui.number(
        value=round(6 * charging_energy, 4), step=0.005, label="x max"
    )
    shuttle_y_min = mo.ui.number(
        value=round(-2 * charging_energy, 4), step=0.005, label="y min"
    )
    shuttle_y_max = mo.ui.number(
        value=round(6 * charging_energy, 4), step=0.005, label="y max"
    )
    shuttle_csd_res = mo.ui.slider(
        35, 105, step=10, value=55, label="2D CSD Resolution"
    )
    shuttle_retune_span = mo.ui.slider(
        0.005, 0.05, step=0.005, value=0.02, label="Sensor Retune Span"
    )
    shuttle_blip_prominence = mo.ui.slider(
        0.5, 20.0, step=0.5, value=3.0, label="Blip Prominence"
    )
    shuttle_controls_panel = mo.vstack(
        [
            mo.md(r"### Virtual Gate Basis: $\mathbf{V}=P_k+x\mathbf{X}+y\mathbf{Y}$"),
            mo.hstack(
                [mo.md("**Axis**")] + [mo.md(f"**{_g}**") for _g in all_gate_names],
                widths="equal",
            ),
            mo.hstack(
                [mo.md("**X**")] + [shuttle_x_controls[_g] for _g in all_gate_names],
                widths="equal",
            ),
            mo.hstack(
                [mo.md("**Y**")] + [shuttle_y_controls[_g] for _g in all_gate_names],
                widths="equal",
            ),
            mo.hstack(
                [
                    primary_gate_selector,
                    shuttle_x_min,
                    shuttle_x_max,
                    shuttle_y_min,
                    shuttle_y_max,
                    shuttle_csd_res,
                    shuttle_retune_span,
                    shuttle_blip_prominence,
                ]
            ),
        ]
    )
    return (
        primary_gate_selector,
        shuttle_x_controls,
        shuttle_y_controls,
        shuttle_x_min,
        shuttle_x_max,
        shuttle_y_min,
        shuttle_y_max,
        shuttle_csd_res,
        shuttle_retune_span,
        shuttle_blip_prominence,
        shuttle_controls_panel,
    )


@app.cell
def _(
    active_device,
    all_gate_names,
    carrier_sign,
    get_slide_idx,
    get_waypoints,
    go,
    mo,
    np,
    sensor_names,
    shuttle_csd_res,
    shuttle_retune_span,
    shuttle_x_controls,
    shuttle_y_controls,
    shuttle_x_min,
    shuttle_x_max,
    shuttle_y_min,
    shuttle_y_max,
    view_mode,
):
    csd_charts = None
    csd_2d_images = {}
    retune_curves = {}
    retuned_v_curr = None
    slide_idx = min(get_slide_idx(), max(0, len(get_waypoints()) - 1))
    vx = None
    vy = None
    x_vec = np.array([shuttle_x_controls.value[_g] for _g in all_gate_names], float)
    y_vec = np.array([shuttle_y_controls.value[_g] for _g in all_gate_names], float)
    if view_mode.value == "shuttle" and get_waypoints():
        wp = get_waypoints()[slide_idx]
        v_curr = np.array(
            [float(wp.get("point", {}).get(_g, 0)) for _g in all_gate_names]
        )
        retuned_v_curr = v_curr.copy()
        for _s_pos, _name in enumerate(sensor_names):
            si = all_gate_names.index(_name)
            _vs = np.linspace(
                v_curr[si] - shuttle_retune_span.value,
                v_curr[si] + shuttle_retune_span.value,
                101,
            )
            _sweep = np.tile(v_curr, (len(_vs), 1))
            _sweep[:, si] = _vs
            out, _ = active_device.charge_sensor_open(carrier_sign * _sweep)
            _sig = out[:, _s_pos] if out.ndim == 2 else out
            _best = float(_vs[int(np.argmax(np.abs(np.gradient(_sig, _vs))))])
            retuned_v_curr[si] = _best
            retune_curves[_name] = (_vs, _sig, _best)
        res = int(shuttle_csd_res.value)
        vx = np.linspace(shuttle_x_min.value, shuttle_x_max.value, res)
        vy = np.linspace(shuttle_y_min.value, shuttle_y_max.value, res)
        _xx, _yy = np.meshgrid(vx, vy)
        grid = (
            retuned_v_curr[None, None, :]
            + _xx[:, :, None] * x_vec[None, None, :]
            + _yy[:, :, None] * y_vec[None, None, :]
        ).reshape(-1, len(all_gate_names))
        _output, _ = active_device.charge_sensor_open(carrier_sign * grid)
        charts = []
        for _si, _name in enumerate(sensor_names):
            _z = (_output[:, _si] if _output.ndim == 2 else _output).reshape(res, res)
            csd_2d_images[_name] = np.hypot(*np.gradient(_z))
            _fig = go.Figure()
            _fig.add_trace(
                go.Heatmap(
                    x=vx,
                    y=vy,
                    z=csd_2d_images[_name],
                    colorscale="Viridis",
                    colorbar={"title": "|∇CSD|"},
                    hoverinfo="skip",
                )
            )
            _fig.add_trace(
                go.Scatter(
                    x=_xx.ravel(),
                    y=_yy.ravel(),
                    mode="markers",
                    marker=dict(size=18, color="rgba(0,0,0,.01)"),
                    hovertemplate="x: %{x:.4f}<br>y: %{y:.4f}<extra></extra>",
                    showlegend=False,
                )
            )
            _fig.add_trace(
                go.Scatter(
                    x=[0],
                    y=[0],
                    mode="markers+text",
                    text=[f"P{slide_idx}"],
                    marker=dict(
                        color="lime", size=12, line=dict(color="black", width=2)
                    ),
                    showlegend=False,
                )
            )
            _fig.update_layout(
                title=f"Slide {slide_idx} | {_name}: Click/Select P{slide_idx + 1}",
                height=430,
                width=480,
                clickmode="event+select",
                dragmode="select",
                xaxis=dict(
                    range=[shuttle_x_min.value, shuttle_x_max.value], constrain="domain"
                ),
                yaxis=dict(
                    range=[shuttle_y_min.value, shuttle_y_max.value],
                    scaleanchor="x",
                    scaleratio=1,
                ),
            )
            charts.append(mo.ui.plotly(_fig))
        csd_charts = mo.ui.array(charts)
    return (
        csd_charts,
        csd_2d_images,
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
    shuttle_x_min,
    shuttle_x_max,
    shuttle_y_min,
    shuttle_y_max,
    x_vec,
    y_vec,
    view_mode,
):
    def build_measurement_point(pt_vec, v0_vec, gate, name):
        return {
            "name": name,
            "primary_gate": gate,
            "static_cache": {
                "v0": {
                    _g: round(float(v0_vec[_i]), 5)
                    for _i, _g in enumerate(all_gate_names)
                },
                "x": {
                    _g: round(float(x_vec[_i]), 5)
                    for _i, _g in enumerate(all_gate_names)
                },
                "y": {
                    _g: round(float(y_vec[_i]), 5)
                    for _i, _g in enumerate(all_gate_names)
                },
                "x_min": shuttle_x_min.value,
                "x_max": shuttle_x_max.value,
                "y_min": shuttle_y_min.value,
                "y_max": shuttle_y_max.value,
            },
            "point": {
                _g: round(float(pt_vec[_i]), 5) for _i, _g in enumerate(all_gate_names)
            },
        }

    if view_mode.value == "shuttle" and csd_charts is not None:
        for _sel in csd_charts.value:
            if isinstance(_sel, list) and _sel:
                points = [
                    p
                    for p in _sel
                    if isinstance(p, dict)
                    and p.get("curveNumber") == 1
                    and "x" in p
                    and "y" in p
                ]
                if not points:
                    points = [
                        p for p in _sel if isinstance(p, dict) and "x" in p and "y" in p
                    ]
                if points:
                    cx = float(np.mean([float(_p["x"]) for _p in points]))
                    cy = float(np.mean([float(_p["y"]) for _p in points]))
                    if get_last_click() != (slide_idx, cx, cy):
                        _wps = list(get_waypoints())
                        _idx = min(slide_idx, len(_wps) - 1)
                        _wps[_idx] = build_measurement_point(
                            retuned_v_curr,
                            retuned_v_curr,
                            _wps[_idx].get("primary_gate", primary_gate_selector.value),
                            _wps[_idx].get("name", f"Waypoint {_idx}"),
                        )
                        _name = (
                            _wps[_idx + 1].get("name", f"Waypoint {_idx + 1}")
                            if _idx + 1 < len(_wps)
                            else f"Waypoint {_idx + 1}"
                        )
                        next_wp = build_measurement_point(
                            retuned_v_curr + cx * x_vec + cy * y_vec,
                            retuned_v_curr,
                            primary_gate_selector.value,
                            _name,
                        )
                        if _idx + 1 < len(_wps):
                            _wps[_idx + 1] = next_wp
                        else:
                            _wps.append(next_wp)
                        set_last_click((slide_idx, cx, cy))
                        set_waypoints(_wps)
                    break
    return (build_measurement_point,)


@app.cell
def _(
    all_gate_names,
    build_measurement_point,
    get_slide_idx,
    get_waypoints,
    mo,
    primary_gate_selector,
    retuned_v_curr,
    set_last_click,
    set_slide_idx,
    set_waypoints,
    x_vec,
    y_vec,
):
    manual_x = mo.ui.number(value=0.02, step=0.002, label="Manual x")
    manual_y = mo.ui.number(value=0.0, step=0.002, label="Manual y")

    def prev(_):
        set_slide_idx(max(0, get_slide_idx() - 1))
        set_last_click(None)

    def next_(_):
        if get_slide_idx() + 1 < len(get_waypoints()):
            set_slide_idx(get_slide_idx() + 1)
            set_last_click(None)

    def reset(_):
        if get_waypoints():
            set_waypoints([get_waypoints()[0]])
            set_slide_idx(0)
            set_last_click(None)

    def apply_manual(_):
        if retuned_v_curr is None or not get_waypoints():
            return
        _wps = list(get_waypoints())
        _idx = min(get_slide_idx(), len(_wps) - 1)
        _wps[_idx] = build_measurement_point(
            retuned_v_curr,
            retuned_v_curr,
            _wps[_idx].get("primary_gate", primary_gate_selector.value),
            _wps[_idx].get("name", f"Waypoint {_idx}"),
        )
        name = (
            _wps[_idx + 1].get("name", f"Waypoint {_idx + 1}")
            if _idx + 1 < len(_wps)
            else f"Waypoint {_idx + 1}"
        )
        entry = build_measurement_point(
            retuned_v_curr + manual_x.value * x_vec + manual_y.value * y_vec,
            retuned_v_curr,
            primary_gate_selector.value,
            name,
        )
        if _idx + 1 < len(_wps):
            _wps[_idx + 1] = entry
        else:
            _wps.append(entry)
        set_waypoints(_wps)
        set_last_click(None)

    prev_btn = mo.ui.button(label="Previous Slide", on_click=prev).style(
        {"width": "fit-content", "white-space": "nowrap"}
    )
    next_btn = mo.ui.button(label="Confirm & Next Slide", on_click=next_).style(
        {"width": "fit-content", "white-space": "nowrap"}
    )
    shuttle_reset_btn = mo.ui.button(label="Reset Sequence", on_click=reset).style(
        {"width": "fit-content", "white-space": "nowrap"}
    )
    set_manual_btn = mo.ui.button(
        label="Set next from (x,y)", on_click=apply_manual
    ).style({"width": "fit-content", "white-space": "nowrap"})

    shuttle_navigation_panel = mo.hstack(
        [prev_btn, next_btn, shuttle_reset_btn, manual_x, manual_y, set_manual_btn]
    )
    return (shuttle_navigation_panel,)


@app.cell
def _(
    active_device,
    all_gate_names,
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
    shuttle_blip_prominence,
    shuttle_x_min,
    shuttle_x_max,
    shuttle_y_min,
    shuttle_y_max,
    slide_idx,
    vx,
    vy,
    x_vec,
    y_vec,
    view_mode,
):
    shuttle_trajectory_panel = None
    if view_mode.value == "shuttle" and retuned_v_curr is not None:
        _wps = get_waypoints()
        p_next = _wps[slide_idx + 1]["point"] if slide_idx + 1 < len(_wps) else None
        v_next = (
            np.array([float(p_next.get(_g, 0)) for _g in all_gate_names])
            if p_next
            else None
        )
        _fig = make_subplots(
            rows=len(sensor_names),
            cols=3,
            subplot_titles=[
                _title
                for _s in sensor_names
                for _title in (
                    f"{_s} Selected Ray",
                    f"{_s} Retuning",
                    f"{_s} Ray Blips",
                )
            ],
        )
        for _row, _name in enumerate(sensor_names, 1):
            _fig.add_trace(
                go.Heatmap(
                    x=vx,
                    y=vy,
                    z=csd_2d_images[_name],
                    colorscale="Viridis",
                    colorbar={"title": "|∇CSD|"},
                    showscale=False,
                ),
                row=_row,
                col=1,
            )
            _fig.add_trace(
                go.Scatter(
                    x=[0],
                    y=[0],
                    mode="markers+text",
                    text=[f"P{slide_idx}"],
                    marker=dict(color="lime", size=11),
                    showlegend=False,
                ),
                row=_row,
                col=1,
            )
            if v_next is not None:
                coords, _, _, _ = np.linalg.lstsq(
                    np.column_stack([x_vec, y_vec]), v_next - retuned_v_curr, rcond=None
                )
                _fig.add_trace(
                    go.Scatter(
                        x=[0, float(coords[0])],
                        y=[0, float(coords[1])],
                        mode="lines+markers+text",
                        text=["", f"P{slide_idx + 1}"],
                        line=dict(color="red", width=3),
                        showlegend=False,
                    ),
                    row=_row,
                    col=1,
                )
            anchor_idx = (_row - 1) * 3 + 1
            _fig.update_xaxes(
                range=[shuttle_x_min.value, shuttle_x_max.value],
                constrain="domain",
                row=_row,
                col=1,
            )
            _fig.update_yaxes(
                range=[shuttle_y_min.value, shuttle_y_max.value],
                scaleanchor="x" if anchor_idx == 1 else f"x{anchor_idx}",
                scaleratio=1,
                row=_row,
                col=1,
            )
            _vs, _sig, _best = retune_curves[_name]
            _fig.add_trace(
                go.Scatter(x=_vs, y=_sig, mode="lines", showlegend=False),
                row=_row,
                col=2,
            )
            _fig.add_vline(x=_best, line_dash="dash", line_color="red", row=_row, col=2)
            if v_next is not None:
                t = np.linspace(0, 1, 150)
                _sweep = (
                    retuned_v_curr[None, :]
                    + t[:, None] * (v_next - retuned_v_curr)[None, :]
                )
                _output, _ = active_device.charge_sensor_open(carrier_sign * _sweep)
                _sig = _output[:, _row - 1] if _output.ndim == 2 else _output
                _grad = np.abs(np.gradient(_sig, t))
                _peaks, _ = find_peaks(_grad, prominence=shuttle_blip_prominence.value)
                _fig.add_trace(
                    go.Scatter(x=t, y=_grad, mode="lines", showlegend=False),
                    row=_row,
                    col=3,
                )
                if len(_peaks):
                    _fig.add_trace(
                        go.Scatter(
                            x=t[_peaks],
                            y=_grad[_peaks],
                            mode="markers",
                            marker=dict(color="red", symbol="x"),
                            showlegend=False,
                        ),
                        row=_row,
                        col=3,
                    )
        _fig.update_layout(
            height=360 * len(sensor_names),
            title="Live trajectory, sensor retuning, and ray blips",
        )
        shuttle_trajectory_panel = mo.ui.plotly(_fig)
    return (shuttle_trajectory_panel,)


@app.cell
def _(mo, SortableWaypoints):
    sortable_waypoints = mo.ui.anywidget(SortableWaypoints())
    return (sortable_waypoints,)


@app.cell
def _(active_device_schema, get_slide_idx, get_waypoints, json, mo, sortable_waypoints):
    _wps = get_waypoints()
    doc = {"device": active_device_schema, "points": _wps}
    shuttle_json = json.dumps(doc, indent=2)
    json_editor = mo.ui.code_editor(
        value=shuttle_json,
        language="json",
        min_height=260,
        label="Shuttle Configuration JSON",
    )
    apply_json_btn = mo.ui.run_button(label="Apply Shuttle JSON")
    shuttle_download = mo.download(
        data=shuttle_json.encode(),
        filename="shuttle_configuration.json",
        mimetype="application/json",
        label="Export Shuttle JSON",
    )
    _rows = [
        {
            "Sequence": _i,
            "Waypoint": _w.get("name", f"Waypoint {_i}"),
            "Primary Gate": _w.get("primary_gate", ""),
            "_active": _i == get_slide_idx(),
            **{_g: round(float(_v), 5) for _g, _v in _w.get("point", {}).items()},
        }
        for _i, _w in enumerate(_wps)
    ]
    sortable_waypoints.widget.rows = _rows
    shuttle_json_panel = mo.vstack(
        [
            mo.md("### Shuttle configuration: drag, rename, delete, import/export"),
            sortable_waypoints,
            json_editor,
            mo.hstack([apply_json_btn, shuttle_download]),
        ]
    )
    return json_editor, apply_json_btn, shuttle_json_panel


@app.cell
def _(
    get_slide_idx,
    get_waypoints,
    get_widget_revision,
    set_last_click,
    set_slide_idx,
    set_waypoints,
    set_widget_revision,
    sortable_waypoints,
):
    rev = sortable_waypoints.value.get("revision", 0)
    event = sortable_waypoints.value.get("event", {})
    if rev > get_widget_revision() and event:
        _wps = list(get_waypoints())
        _idx = get_slide_idx()
        changed = False
        kind = event.get("type")
        if kind == "reorder":
            order = event.get("order", [])
            if len(order) == len(_wps) and sorted(order) == list(range(len(_wps))):
                _idx = order.index(_idx)
                _wps = [_wps[i] for i in order]
                changed = True
        elif kind == "delete":
            i = event.get("index", -1)
            if type(i) is int and 0 <= i < len(_wps) and len(_wps) > 1:
                _wps.pop(i)
                if i < _idx:
                    _idx -= 1
                elif i == _idx:
                    _idx = min(_idx, len(_wps) - 1)
                changed = True
        elif kind == "rename":
            i = event.get("index", -1)
            _name = str(event.get("name", "")).strip()
            if type(i) is int and 0 <= i < len(_wps) and _name:
                _wps[i] = {**_wps[i], "name": _name}
                changed = True
        set_widget_revision(rev)
        if changed:
            set_waypoints(_wps)
            set_slide_idx(_idx)
            set_last_click(None)


@app.cell
def _(
    all_gate_names,
    apply_json_btn,
    get_waypoints,
    json,
    json_editor,
    plunger_names,
    set_last_click,
    set_slide_idx,
    set_waypoints,
):
    if apply_json_btn.value:
        try:
            loaded = json.loads(json_editor.value)
            _pts = loaded.get("points", []) if isinstance(loaded, dict) else loaded
            if not isinstance(_pts, list) or not _pts:
                raise ValueError("Expected a nonempty points array")
            normalized = []
            for item in _pts:
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("point"), dict)
                    or not isinstance(item.get("static_cache"), dict)
                ):
                    raise ValueError(
                        "Every waypoint needs point and static_cache objects"
                    )
                sc = item["static_cache"]
                normalized.append(
                    {
                        "name": str(item.get("name", f"Waypoint {len(normalized)}")),
                        "primary_gate": str(item.get("primary_gate", plunger_names[0])),
                        "point": {
                            g: float(item["point"].get(g, 0.0)) for g in all_gate_names
                        },
                        "static_cache": {
                            **{
                                key: {
                                    g: float(sc.get(key, {}).get(g, 0.0))
                                    for g in all_gate_names
                                }
                                for key in ("v0", "x", "y")
                            },
                            **{
                                key: sc.get(key)
                                for key in ("x_min", "x_max", "y_min", "y_max")
                            },
                        },
                    }
                )
            set_waypoints(normalized)
            set_slide_idx(0)
            set_last_click(None)
        except Exception as e:
            print(f"Invalid shuttle JSON: {e}")


@app.cell
def _(
    mo,
    csd_charts,
    shuttle_controls_panel,
    shuttle_navigation_panel,
    shuttle_trajectory_panel,
    shuttle_json_panel,
):
    shuttle_panel = mo.vstack(
        [
            shuttle_controls_panel,
            mo.md("### Step 1: Select a point on the 2D CSD"),
            mo.hstack(list(csd_charts), widths="equal")
            if csd_charts is not None
            else mo.md("Loading CSD..."),
            shuttle_navigation_panel,
            shuttle_trajectory_panel
            if shuttle_trajectory_panel is not None
            else mo.md("No trajectory yet."),
            shuttle_json_panel,
        ]
    )
    return (shuttle_panel,)


@app.cell
def _(
    config_panel,
    mo,
    ray_fig,
    ray_panel,
    ray_summary,
    static_fig,
    static_panel,
    shuttle_panel,
    view_mode,
):
    if view_mode.value == "ray":
        content = mo.vstack(
            [
                ray_panel,
                mo.as_html(ray_fig) if ray_fig is not None else mo.md("No ray plot"),
                ray_summary if ray_summary is not None else mo.md(""),
            ]
        )
    elif view_mode.value == "static":
        content = mo.vstack(
            [
                static_panel,
                mo.as_html(static_fig)
                if static_fig is not None
                else mo.md("No static plot"),
            ]
        )
    else:
        content = shuttle_panel
    mo.vstack([config_panel, view_mode, content])


if __name__ == "__main__":
    app.run()
