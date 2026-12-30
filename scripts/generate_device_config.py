"""
generate_device_config.py

Generates scalable quantum dot array device configurations with realistic physical
capacitance parameters and charge sensor layouts (grouping every 3 gates with a charge sensor),
compatible with both QArray and falcon-core device configs.

Supports random generation of physical parameters via Gaussian distributions (mean & std),
seeded generation, saving, and loading from YAML/JSON for consumption by the QArray plugin
and Marimo notebook.
"""

import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import yaml

# Standard physical constants
ATTO_FARADS = 1e-18
ELECTRON_CHARGE = 1.6e-19

# Default nominal parameters (mean values)
DEFAULT_PARAMS = {
    "charging_energy": 0.013,  # Volts (13 mV)
    "dot_dot_cap": 2.0 * ATTO_FARADS / ELECTRON_CHARGE,  # ~12.5 F/e
    "dot_sensor_cap": 1.0 * ATTO_FARADS / ELECTRON_CHARGE,  # ~6.25 F/e
    "dot_dot_diag_cap": 30.0 * ATTO_FARADS / ELECTRON_CHARGE,  # ~187.5 F/e
    "sensor_gate_dot_cap": 0.1 * ATTO_FARADS / ELECTRON_CHARGE,  # ~0.625 F/e
    "noise_amplitude": 0.05,
    "temperature": 0.1,  # Kelvin
    "coulomb_peak_width": 0.0005,
    "charge_carrier": "electrons",
}

# Default standard deviations (0.0 for deterministic default)
DEFAULT_STDS = {
    "charging_energy_std": 0.0,
    "dot_dot_cap_std": 0.0,
    "dot_sensor_cap_std": 0.0,
    "dot_dot_diag_cap_std": 0.0,
    "sensor_gate_dot_cap_std": 0.0,
    "noise_amplitude_std": 0.0,
}


def sample_gaussian(
    rng: np.random.Generator,
    mean: float,
    std: float,
    min_val: float = 1e-12,
) -> float:
    """Sample a positive scalar from a Gaussian distribution with lower bound clipping."""
    if std <= 0.0:
        return float(mean)
    val = float(rng.normal(mean, std))
    return float(max(min_val, val))


def generate_device_config(
    n_dots: int,
    seed: int | None = None,
    # Means
    charging_energy: float = DEFAULT_PARAMS["charging_energy"],
    dot_dot_cap: float = DEFAULT_PARAMS["dot_dot_cap"],
    dot_sensor_cap: float = DEFAULT_PARAMS["dot_sensor_cap"],
    dot_dot_diag_cap: float = DEFAULT_PARAMS["dot_dot_diag_cap"],
    sensor_gate_dot_cap: float = DEFAULT_PARAMS["sensor_gate_dot_cap"],
    noise_amplitude: float = DEFAULT_PARAMS["noise_amplitude"],
    temperature: float = DEFAULT_PARAMS["temperature"],
    coulomb_peak_width: float = DEFAULT_PARAMS["coulomb_peak_width"],
    charge_carrier: str = DEFAULT_PARAMS["charge_carrier"],
    # Standard deviations
    charging_energy_std: float = DEFAULT_STDS["charging_energy_std"],
    dot_dot_cap_std: float = DEFAULT_STDS["dot_dot_cap_std"],
    dot_sensor_cap_std: float = DEFAULT_STDS["dot_sensor_cap_std"],
    dot_dot_diag_cap_std: float = DEFAULT_STDS["dot_dot_diag_cap_std"],
    sensor_gate_dot_cap_std: float = DEFAULT_STDS["sensor_gate_dot_cap_std"],
    noise_amplitude_std: float = DEFAULT_STDS["noise_amplitude_std"],
) -> dict[str, Any]:
    """
    Generates device configuration for n_dots following the scalable layout:
      - n_plungers = n_dots
      - 1 charge sensor per 3 gates: n_sensors = (n_dots - 1) // 3 + 1
      - n_gates = n_plungers + n_sensors
      - Physical parameters sampled from Gaussian(mean, std) if std > 0
    """
    rng = np.random.default_rng(seed)

    # Sample scalar parameters
    sampled_charging_energy = sample_gaussian(
        rng, charging_energy, charging_energy_std, min_val=0.001
    )
    sampled_noise_amplitude = sample_gaussian(
        rng, noise_amplitude, noise_amplitude_std, min_val=0.0
    )

    # Derived base gate-dot capacitance: C_g = 1 / E_c
    gate_dot_cap = 1.0 / sampled_charging_energy

    n_plungers = n_dots
    n_sensors = (n_dots - 1) // 3 + 1
    n_gates = n_plungers + n_sensors

    plunger_names = [f"P{i + 1}" for i in range(n_plungers)]
    sensor_names = [f"S{i + 1}" for i in range(n_sensors)]
    all_gate_names = plunger_names + sensor_names

    # 1. Cdd: strictly nearest-neighbor tridiagonal
    Cdd = np.zeros((n_dots, n_dots))
    for i in range(n_dots - 1):
        d_diag = sample_gaussian(rng, dot_dot_diag_cap, dot_dot_diag_cap_std)
        d_inter = sample_gaussian(rng, dot_dot_cap, dot_dot_cap_std)
        Cdd[i, i] = d_diag
        Cdd[i, i + 1] = d_inter
        Cdd[i + 1, i] = d_inter
    Cdd[n_dots - 1, n_dots - 1] = sample_gaussian(
        rng, dot_dot_diag_cap, dot_dot_diag_cap_std
    )

    # 2. Cgd: nearest-neighbor plungers and sensor gate cross-couplings
    Cgd = np.zeros((n_dots, n_gates))
    for i in range(n_dots):
        Cgd[i, i] = gate_dot_cap
        for j in range(n_plungers):
            if abs(i - j) == 1:
                Cgd[i, j] = gate_dot_cap / 4.0
        for k in range(n_sensors):
            if i // 3 == k:
                Cgd[i, n_plungers + k] = sample_gaussian(
                    rng, sensor_gate_dot_cap, sensor_gate_dot_cap_std
                )

    # 3. Cds: Sensor placed adjacent to dots in group of 3
    Cds = np.zeros((n_sensors, n_dots))
    sensor_caps = [0.85, 0.95, 0.75]
    for j in range(n_sensors):
        for i in range(3):
            if i + 3 * j < n_dots:
                d_sens = sample_gaussian(rng, dot_sensor_cap, dot_sensor_cap_std)
                Cds[j, i + 3 * j] = d_sens * sensor_caps[i]

    # 4. Cgs: Pure sensor gate coupling
    Cgs = np.zeros((n_sensors, n_gates))
    for s in range(n_sensors):
        Cgs[s, 3 * s : 3 * s + 3] = gate_dot_cap / 4.0
        Cgs[s, n_plungers + s] = gate_dot_cap

    sensor_config = {f"S{i + 1}": True for i in range(n_sensors)}

    # Falcon core config sections
    groups: dict[str, Any] = {}
    for j in range(n_sensors):
        g_dots = min(3, n_dots - 3 * j)
        p_in_group = [f"P{3 * j + i + 1}" for i in range(g_dots)]
        groups[f"group{j + 1}"] = {
            "Name": f"S{j + 1}",
            "NumDots": g_dots,
            "ScreeningGates": f"G{j + 1}",
            "ReservoirGates": "",
            "PlungerGates": ";".join(p_in_group),
            "BarrierGates": "",
            "Order": f"O{j + 1};" + ";".join(p_in_group),
        }

    physical_params = {
        "charging_energy": sampled_charging_energy,
        "gate_dot_cap": gate_dot_cap,
        "dot_dot_cap": dot_dot_cap,
        "dot_sensor_cap": dot_sensor_cap,
        "dot_dot_diag_cap": dot_dot_diag_cap,
        "sensor_gate_dot_cap": sensor_gate_dot_cap,
        "noise_amplitude": sampled_noise_amplitude,
        "temperature": temperature,
        "coulomb_peak_width": coulomb_peak_width,
        "charge_carrier": charge_carrier,
        "seed": seed,
        "stds": {
            "charging_energy_std": charging_energy_std,
            "dot_dot_cap_std": dot_dot_cap_std,
            "dot_sensor_cap_std": dot_sensor_cap_std,
            "dot_dot_diag_cap_std": dot_dot_diag_cap_std,
            "sensor_gate_dot_cap_std": sensor_gate_dot_cap_std,
            "noise_amplitude_std": noise_amplitude_std,
        },
    }

    return {
        "n_dots": n_dots,
        "gate_names": all_gate_names,
        "ScreeningGates": ";".join(sensor_names),
        "PlungerGates": ";".join(plunger_names),
        "sensor_config": sensor_config,
        "groups": groups,
        "capacitances": {
            "Cdd": Cdd.tolist(),
            "Cgd": Cgd.tolist(),
            "Cds": Cds.tolist(),
            "Cgs": Cgs.tolist(),
        },
        "physical_parameters": physical_params,
    }


def generate_falcon_hardware_setup(
    n_dots: int,
    seed: int | None = None,
    qarray_config_path: str = "qarray_device.yaml",
    device_layout_path: str = "device_layout.yaml",
    wiremap_path: str = "wiremap.yaml",
    inst_config_path: str = "qarray_inst.yaml",
    plugin_path: str | None = None,
    isa_path: str | None = None,
    lua_scripts_dir: str | None = None,
    working_dir: str | None = None,
    instrument_name: str = "QARRAY",
    **kwargs: Any,
) -> tuple[
    dict[str, Any], dict[str, Any], list[dict[str, Any]], dict[str, Any], dict[str, Any]
]:
    """
    Generates the complete configuration suite:
      1. qarray_device_config: Consumed by QArray simulator & falcon-qarray-device plugin.
      2. device_layout: Consumed by falcon-instrument-hub for physics & safety constraints.
      3. wiremap: Consumed by falcon-instrument-hub mapping physical gates to instrument channels.
      4. qarray_inst_config: Consumed by instrument-script-server (ISS) to initialize QARRAY.
      5. hub_config: Consumed by falcon-instrument-hub start command.
    """
    repo_root = Path(__file__).resolve().parent.parent
    vcpkg_lib = repo_root / "vcpkg_installed" / "x64-linux-dynamic" / "lib"
    if plugin_path is None:
        env_plugin = os.environ.get("QARRAY_PLUGIN_PATH")
        if env_plugin:
            plugin_path = env_plugin
        elif (vcpkg_lib / "plugins" / "libqarray_plugin.so").exists():
            plugin_path = str(vcpkg_lib / "plugins" / "libqarray_plugin.so")
        else:
            plugin_path = str(vcpkg_lib / "libqarray_plugin.so")
    if isa_path is None:
        isa_path = os.environ.get(
            "QARRAY_ISA_PATH",
            str(
                repo_root
                / "vcpkg_installed"
                / "x64-linux-dynamic"
                / "share"
                / "falcon-qarray-device"
                / "isa"
                / "qarray.yml"
            ),
        )
    if lua_scripts_dir is None:
        lua_scripts_dir = str(repo_root / "scripts" / "lua")
    if working_dir is None:
        working_dir = os.environ.get(
            "HUB_WORKDIR",
            str(Path(inst_config_path).resolve().parent / "hub_workdir"),
        )

    qarray_cfg = generate_device_config(n_dots, seed=seed, **kwargs)
    gate_names = qarray_cfg["gate_names"]
    plunger_names = [g for g in gate_names if g.startswith("P")]
    sensor_names = [g for g in gate_names if g.startswith("S")]
    # falcon-core GateGeometryArray1D requires 2 screening gates, 2 reservoir gates, and 2 ohmics per group.
    # Keep charge-sensor plungers (S1, S2, ...) distinct from lateral screening gates (SC1, SC2).
    screening_names = ["SC1", "SC2"]
    all_plunger_names = list(plunger_names) + list(sensor_names)
    reservoir_names = ["R1", "R2"]
    ohmic_names = ["O1", "O2"]
    barrier_names: list[str] = []

    layout_groups: dict[str, Any] = {}
    for g_key, g_val in qarray_cfg["groups"].items():
        p_list = g_val["PlungerGates"].split(";")
        b_list = [f"B{len(barrier_names) + i + 1}" for i in range(len(p_list) + 1)]
        barrier_names.extend(b_list)
        # Alternating: O1;R1;B1;P1;B2;P2;...;Bk+1;R2;O2
        middle = []
        for i, p in enumerate(p_list):
            middle.append(b_list[i])
            middle.append(p)
        middle.append(b_list[-1])
        order_str = "O1;R1;" + ";".join(middle) + ";R2;O2"
        layout_groups[g_key] = {
            "Name": "I_O1",
            "NumDots": g_val["NumDots"],
            "ScreeningGates": ";".join(screening_names),
            "ReservoirGates": ";".join(reservoir_names),
            "PlungerGates": g_val["PlungerGates"],
            "BarrierGates": ";".join(b_list),
            "Order": order_str,
        }

    # Add a 1-dot charge-sensor group per sensor plunger (S1, S2, ...) so each
    # sensor is modeled as a plunger gate paired with its readout ohmic (O1, O2, ...),
    # distinct from lateral screening gates (SC1, SC2).
    for idx, s_name in enumerate(sensor_names, start=1):
        sb1 = f"B{len(barrier_names) + 1}"
        sb2 = f"B{len(barrier_names) + 2}"
        barrier_names.extend([sb1, sb2])
        layout_groups[f"sensor{idx}"] = {
            "Name": f"I_O{idx}",
            "NumDots": 1,
            "ScreeningGates": ";".join(screening_names),
            "ReservoirGates": ";".join(reservoir_names),
            "PlungerGates": s_name,
            "BarrierGates": f"{sb1};{sb2}",
            "Order": f"O1;R1;{sb1};{s_name};{sb2};R2;O2",
        }

    # 1. Physics Device Layout for Hub
    all_conns = list(
        dict.fromkeys(
            gate_names + screening_names + barrier_names + reservoir_names + ohmic_names
        )
    )
    device_layout: dict[str, Any] = {
        "ScreeningGates": ";".join(screening_names),
        "PlungerGates": ";".join(all_plunger_names),
        "Ohmics": ";".join(ohmic_names),
        "BarrierGates": ";".join(barrier_names),
        "ReservoirGates": ";".join(reservoir_names),
        "num-unique-channels": len(sensor_names),
        "groups": layout_groups,
        "adjacency": {},
        "max_safe_diff": 1.0,
        "safe_voltage_bounds": [-1.0, 1.0],
        "wiringDC": {
            g: {"resistance": 1000.0, "capacitance": 1e-12} for g in all_conns
        },
    }

    # 2. Wiremap: Gates map to channel_group 'source'
    wiremap = []
    ch_idx = 1
    for g in gate_names:
        wiremap.append(
            {
                "name": g,
                "instrument": {
                    "name": instrument_name,
                    "channel_group": "source",
                    "index": ch_idx,
                },
            }
        )
        ch_idx += 1

    for oh in ohmic_names:
        wiremap.append(
            {
                "name": oh,
                "instrument": {
                    "name": instrument_name,
                    "channel_group": "source",
                    "index": ch_idx,
                },
            }
        )
        ch_idx += 1

    # Ensure every gate in device_layout has a wiremap channel (up to QARRAY's 16 channels)
    # and an initial-voltage-state entry so hub reports them in FALCON.STATE_RESPONSE
    # and falcon-routine's safe_voltage_change finds every connection in state.
    mapped = {entry["name"] for entry in wiremap}
    for g in device_layout["wiringDC"].keys():
        if g not in mapped and ch_idx <= 16:
            wiremap.append(
                {
                    "name": g,
                    "instrument": {
                        "name": instrument_name,
                        "channel_group": "source",
                        "index": ch_idx,
                    },
                }
            )
            mapped.add(g)
            ch_idx += 1

    # 3. Instrument Config for ISS
    # api_ref must be relative to qarray_inst.yaml.
    rel_isa_path = os.path.relpath(
        isa_path,
        Path(inst_config_path).parent,
    )

    # Configure the global scan output and each channel-specific
    # measured-voltage input independently.
    #
    # The QARRAY ISA defines:
    #   output_stream
    #   source1_measured_voltage
    #   source2_measured_voltage
    #   ...
    #   source16_measured_voltage
    #
    # Each measurement input is transformed into nA.
    # Separate entries allow per-channel amplification later.

    io_config: dict[str, Any] = {
        "output_stream": {
            "transformed-unit": "nA",
            "offset": 0,
            "scale": 40.0,
        },
    }

    for channel in range(1, 17):
        io_config[f"source{channel}_measured_voltage"] = {
            "transformed-unit": "nA",
            "offset": 0,
            "scale": 40.0,
        }

    inst_config: dict[str, Any] = {
        "name": instrument_name,
        "api_ref": rel_isa_path,
        "connection": {
            "address": "custom",
            "custom": qarray_config_path,
        },
        "io_config": io_config,
    }

    # 4. Hub Config (main / --config schema)
    work_dir_path = Path(working_dir)
    hub_config: dict[str, Any] = {
        "wiremap": wiremap,
        "quantum-dot-config": device_layout_path,
        "initial-voltage-state": [
            {"name": g, "voltage": 0.0, "unit": 0}
            for g in device_layout["wiringDC"].keys()
        ],
        "nats": {"host": "127.0.0.1", "port": 4222},
        "database": {
            "owner": "qarray-demo",
            "local-database": str(work_dir_path / "data"),
            "local-cache": str(work_dir_path / "datacache"),
        },
        "working-directory": str(work_dir_path),
        "user-measurement-luas": lua_scripts_dir,
        "instrument-server": {
            "rpc-port": 8555,
            "autostart": True,
            "instruments": [
                {
                    "config": inst_config_path,
                    "plugin": plugin_path,
                    "type": "dc_voltage_source",
                    "characteristics": [
                        {
                            "identifier": "source_voltage",
                            "readCommand": {"command": "GET_VOLTAGE"},
                            "writeCommand": {"command": "SET_VOLTAGE"},
                        },
                        {
                            "identifier": "number_of_samples",
                            "readCommand": {"command": "GET_BINS"},
                            "writeCommand": {"command": "SET_BINS"},
                        },
                    ],
                },
            ],
        },
    }

    return qarray_cfg, device_layout, wiremap, inst_config, hub_config


def write_full_hardware_setup(
    n_dots: int,
    output_dir: str | Path,
    seed: int | None = None,
    **kwargs: Any,
) -> dict[str, Path]:
    """Writes the full hardware configuration suite to disk."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    qarray_path = out_dir / "qarray_device.yaml"
    layout_path = out_dir / "device_layout.yaml"
    wiremap_path = out_dir / "wiremap.yaml"
    inst_path = out_dir / "qarray_inst.yaml"
    hub_path = out_dir / "hub_config.yaml"

    qarray_cfg, layout_cfg, wiremap_list, inst_cfg, hub_cfg = (
        generate_falcon_hardware_setup(
            n_dots=n_dots,
            seed=seed,
            qarray_config_path=str(qarray_path.resolve()),
            device_layout_path=str(layout_path.resolve()),
            wiremap_path=str(wiremap_path.resolve()),
            inst_config_path=str(inst_path.resolve()),
            **kwargs,
        )
    )

    with qarray_path.open("w", encoding="utf-8") as f:
        yaml.dump(qarray_cfg, f, default_flow_style=None)
    with layout_path.open("w", encoding="utf-8") as f:
        yaml.dump(layout_cfg, f, default_flow_style=None)
    with wiremap_path.open("w", encoding="utf-8") as f:
        yaml.dump({"wiremap": wiremap_list}, f, default_flow_style=None)
    with inst_path.open("w", encoding="utf-8") as f:
        yaml.dump(inst_cfg, f, default_flow_style=None)
    with hub_path.open("w", encoding="utf-8") as f:
        yaml.dump(hub_cfg, f, default_flow_style=None)

    return {
        "qarray_device": qarray_path,
        "device_layout": layout_path,
        "wiremap": wiremap_path,
        "qarray_inst": inst_path,
        "hub_config": hub_path,
    }


def write_device_config(
    n_dots: int,
    output_path: str | Path,
    seed: int | None = None,
    **kwargs: Any,
) -> Path:
    """Generates and writes device configuration to YAML or JSON."""
    out = Path(output_path)
    cfg = generate_device_config(n_dots, seed=seed, **kwargs)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        if out.suffix.lower() == ".json":
            json.dump(cfg, f, indent=2)
        else:
            yaml.dump(cfg, f, default_flow_style=None)
    return out


def load_device_config(config_path: str | Path) -> dict[str, Any]:
    """Loads device configuration from YAML or JSON."""
    p = Path(config_path)
    with p.open("r", encoding="utf-8") as f:
        if p.suffix.lower() == ".json":
            return json.load(f)
        return yaml.safe_load(f)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate scalable device config with Gaussian randomization"
    )
    parser.add_argument("--n-dots", type=int, default=6, help="Number of dots")
    parser.add_argument("--seed", type=int, default=None, help="Random seed")
    parser.add_argument(
        "--charging-energy",
        type=float,
        default=DEFAULT_PARAMS["charging_energy"],
        help="Charging energy mean (V)",
    )
    parser.add_argument(
        "--charging-energy-std", type=float, default=0.0, help="Charging energy std (V)"
    )
    parser.add_argument(
        "--dot-dot-cap",
        type=float,
        default=DEFAULT_PARAMS["dot_dot_cap"],
        help="Interdot capacitance mean",
    )
    parser.add_argument(
        "--dot-dot-cap-std", type=float, default=0.0, help="Interdot capacitance std"
    )
    parser.add_argument(
        "--noise-amplitude",
        type=float,
        default=DEFAULT_PARAMS["noise_amplitude"],
        help="White noise amplitude",
    )
    parser.add_argument(
        "--noise-amplitude-std",
        type=float,
        default=0.0,
        help="White noise amplitude std",
    )
    parser.add_argument(
        "--output", type=str, default="device_config.yml", help="Output YAML/JSON file"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="If specified, writes full hardware setup suite (qarray_device.yaml, device_layout.yaml, hub_config.yaml) to this dir",
    )
    parser.add_argument(
        "--shuttle-config",
        type=str,
        default=None,
        help="Optional shuttle-configuration JSON file whose 'device' section overrides CLI physics flags",
    )
    parser.add_argument(
        "--working-dir",
        type=str,
        default=None,
        help="Hub working directory for database/cache (defaults to HUB_WORKDIR or <output-dir>/hub_workdir)",
    )
    args = parser.parse_args()

    gen_kwargs: dict[str, Any] = {
        "n_dots": args.n_dots,
        "seed": args.seed,
        "charging_energy": args.charging_energy,
        "charging_energy_std": args.charging_energy_std,
        "dot_dot_cap": args.dot_dot_cap,
        "dot_dot_cap_std": args.dot_dot_cap_std,
        "noise_amplitude": args.noise_amplitude,
        "noise_amplitude_std": args.noise_amplitude_std,
    }

    if args.shuttle_config:
        dev = json.loads(Path(args.shuttle_config).read_text())["device"]
        phys = dev["physics"]
        caps = phys["capacitances"]
        sensors = dev.get("sensors", {})
        noise = dev.get("noise", {}).get("amplitude", {"mean": 0.05, "std": 0.0})
        gen_kwargs.update(
            {
                "n_dots": int(dev["geometry"]["n_dots"]),
                "seed": dev.get("generation", {}).get("seed"),
                "charging_energy": float(phys["charging_energy"]["mean"]),
                "charging_energy_std": float(phys["charging_energy"].get("std", 0.0)),
                "dot_dot_cap": float(caps["dot_dot"]["mean"]),
                "dot_dot_cap_std": float(caps["dot_dot"].get("std", 0.0)),
                "dot_dot_diag_cap": float(caps["dot_dot_diagonal"]["mean"]),
                "dot_dot_diag_cap_std": float(caps["dot_dot_diagonal"].get("std", 0.0)),
                "dot_sensor_cap": float(caps["dot_sensor"]["mean"]),
                "dot_sensor_cap_std": float(caps["dot_sensor"].get("std", 0.0)),
                "sensor_gate_dot_cap": float(caps["sensor_gate_dot"]["mean"]),
                "sensor_gate_dot_cap_std": float(
                    caps["sensor_gate_dot"].get("std", 0.0)
                ),
                "noise_amplitude": float(noise["mean"]),
                "noise_amplitude_std": float(noise.get("std", 0.0)),
                "temperature": float(phys.get("temperature", 0.1)),
                "coulomb_peak_width": float(sensors.get("coulomb_peak_width", 0.0005)),
                "charge_carrier": phys.get("charge_carrier", "electrons"),
            }
        )

    if args.output_dir:
        paths = write_full_hardware_setup(
            output_dir=args.output_dir,
            working_dir=args.working_dir,
            **gen_kwargs,
        )
        print(
            f"Generated full hardware setup suite in '{args.output_dir}' for {gen_kwargs['n_dots']} dots (seed={gen_kwargs['seed']}):"
        )
        for k, p in paths.items():
            print(f"  - {k}: {p}")
    else:
        out_file = write_device_config(
            output_path=args.output,
            **gen_kwargs,
        )
        print(
            f"Generated {out_file} with {gen_kwargs['n_dots']} dots (seed={gen_kwargs['seed']})."
        )
