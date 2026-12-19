import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from app.core.exceptions import ServiceUnavailableError, ValidationError


def _load_scipy_solve_ivp():
    try:
        from scipy.integrate import solve_ivp

        return solve_ivp
    except (ImportError, OSError) as exc:
        raise ServiceUnavailableError(
            f"Built-in SciPy ODE solver is unavailable in this environment: {exc}",
            code="SCIPY_UNAVAILABLE",
        ) from exc


def _load_scipy_linalg():
    try:
        from scipy.linalg import eigh, solve

        return eigh, solve
    except (ImportError, OSError) as exc:
        raise ServiceUnavailableError(
            f"Built-in SciPy linear algebra solver is unavailable in this environment: {exc}",
            code="SCIPY_UNAVAILABLE",
        ) from exc


class SimulationCancelledError(Exception):
    """Raised cooperatively when a simulation run is cancelled mid-flight."""


MATERIALS_DB: Dict[str, Dict[str, Any]] = {
    "aluminum_6061_t6": {
        "name": "Aluminum 6061-T6",
        "elastic_modulus_gpa": 68.9,
        "poisson_ratio": 0.33,
        "yield_strength_mpa": 276.0,
        "ultimate_strength_mpa": 310.0,
        "density_kg_m3": 2700.0,
        "thermal_conductivity_w_mk": 167.0,
        "specific_heat_j_kgk": 896.0,
        "thermal_expansion_e_6_k": 23.6,
        "fatigue_endurance_mpa": 96.5,
    },
    "abs_plastic": {
        "name": "ABS Injection-Molded",
        "elastic_modulus_gpa": 2.3,
        "poisson_ratio": 0.35,
        "yield_strength_mpa": 42.0,
        "ultimate_strength_mpa": 46.0,
        "density_kg_m3": 1040.0,
        "thermal_conductivity_w_mk": 0.17,
        "specific_heat_j_kgk": 1400.0,
        "thermal_expansion_e_6_k": 85.0,
        "fatigue_endurance_mpa": 14.0,
    },
    "pla_plastic": {
        "name": "PLA (3D Printed Typical)",
        "elastic_modulus_gpa": 3.5,
        "poisson_ratio": 0.36,
        "yield_strength_mpa": 48.0,
        "ultimate_strength_mpa": 55.0,
        "density_kg_m3": 1240.0,
        "thermal_conductivity_w_mk": 0.13,
        "specific_heat_j_kgk": 1800.0,
        "thermal_expansion_e_6_k": 68.0,
        "fatigue_endurance_mpa": 12.0,
    },
    "petg": {
        "name": "PETG Filament",
        "elastic_modulus_gpa": 2.1,
        "poisson_ratio": 0.37,
        "yield_strength_mpa": 50.0,
        "ultimate_strength_mpa": 53.0,
        "density_kg_m3": 1270.0,
        "thermal_conductivity_w_mk": 0.19,
        "specific_heat_j_kgk": 1200.0,
        "thermal_expansion_e_6_k": 60.0,
        "fatigue_endurance_mpa": 15.0,
    },
    "nylon_pa12": {
        "name": "Nylon PA12 (SLS)",
        "elastic_modulus_gpa": 1.7,
        "poisson_ratio": 0.39,
        "yield_strength_mpa": 45.0,
        "ultimate_strength_mpa": 48.0,
        "density_kg_m3": 1010.0,
        "thermal_conductivity_w_mk": 0.25,
        "specific_heat_j_kgk": 1700.0,
        "thermal_expansion_e_6_k": 100.0,
        "fatigue_endurance_mpa": 16.0,
    },
    "stainless_304": {
        "name": "Stainless Steel 304",
        "elastic_modulus_gpa": 193.0,
        "poisson_ratio": 0.29,
        "yield_strength_mpa": 215.0,
        "ultimate_strength_mpa": 505.0,
        "density_kg_m3": 8000.0,
        "thermal_conductivity_w_mk": 16.2,
        "specific_heat_j_kgk": 500.0,
        "thermal_expansion_e_6_k": 17.3,
        "fatigue_endurance_mpa": 240.0,
    },
    "fr4_pcb": {
        "name": "FR-4 Epoxy Fiberglass PCB",
        "elastic_modulus_gpa": 22.0,
        "poisson_ratio": 0.14,
        "yield_strength_mpa": 260.0,
        "ultimate_strength_mpa": 310.0,
        "density_kg_m3": 1850.0,
        "thermal_conductivity_w_mk": 0.30,
        "specific_heat_j_kgk": 1150.0,
        "thermal_expansion_e_6_k": 15.0,
        "fatigue_endurance_mpa": 75.0,
    },
    "copper": {
        "name": "Copper C11000",
        "elastic_modulus_gpa": 117.0,
        "poisson_ratio": 0.34,
        "yield_strength_mpa": 70.0,
        "ultimate_strength_mpa": 220.0,
        "density_kg_m3": 8940.0,
        "thermal_conductivity_w_mk": 398.0,
        "specific_heat_j_kgk": 385.0,
        "thermal_expansion_e_6_k": 16.5,
        "fatigue_endurance_mpa": 69.0,
    },
}


SIMULATION_CATALOG: Dict[str, Dict[str, Any]] = {
    "electronics": {
        "label": "Electronics Simulation",
        "built_in_solver": f"SciPy {os.environ.get('SCIPY_VERSION_LABEL', '1.x')} ODE / Analytical Circuit Solver",
        "external_tools": ["ngspice", "wokwi-cli", "kicad-cli"],
        "subtypes": [
            {"id": "rc_transient", "label": "RC Step & Analog Filter Response", "default_inputs": {"v_in": 5.0, "r_ohm": 1000.0, "c_uf": 10.0, "duration_ms": 50.0}},
            {"id": "rlc_response", "label": "RLC Under/Over-Damped Transient", "default_inputs": {"v_in": 12.0, "r_ohm": 12.0, "l_mh": 10.0, "c_uf": 22.0, "duration_ms": 20.0}},
            {"id": "voltage_current_dc", "label": "Voltage & Current DC Divider / Load", "default_inputs": {"v_in": 12.0, "r1_ohm": 10000.0, "r2_ohm": 3300.0, "load_ma": 15.0}},
            {"id": "digital_logic_timing", "label": "Digital Logic Rise/Fall & Timing Margin", "default_inputs": {"v_dd": 3.3, "r_driver_ohm": 120.0, "c_load_pf": 45.0, "freq_mhz": 20.0}},
            {"id": "pwm_filter_power", "label": "PWM Ripple & Low-Pass Filter", "default_inputs": {"v_in": 12.0, "duty_pct": 50.0, "pwm_freq_hz": 20000.0, "r_ohm": 470.0, "c_uf": 4.7}},
            {"id": "dc_motor_control", "label": "DC Motor Electromechanical PWM Control", "default_inputs": {"v_supply": 12.0, "duty_pct": 75.0, "r_arm_ohm": 1.8, "l_arm_mh": 1.2, "ke_vs_rad": 0.045, "inertia_kgm2": 2.5e-5, "load_torque_nm": 0.03, "duration_ms": 250.0}},
            {"id": "buck_converter_power", "label": "Buck Power Stage Transient", "default_inputs": {"v_in": 12.0, "v_target": 3.3, "l_uh": 47.0, "c_uf": 47.0, "r_load_ohm": 3.3, "duration_ms": 8.0}},
            {"id": "sensor_adc_frontend", "label": "Sensor NTC / Analog ADC Front-End", "default_inputs": {"v_ref": 3.3, "r_pullup_ohm": 10000.0, "r_ntc_25_ohm": 10000.0, "beta_k": 3950.0, "adc_bits": 12}},
            {"id": "wokwi_mcu_bench", "label": "Wokwi Microcontroller Config & Pin Budget", "default_inputs": {"board": "esp32", "v_gpio": 3.3, "per_pin_ma": 12.0, "active_pins": 6}},
        ],
    },
    "mechanical": {
        "label": "Mechanical FEA & Structural",
        "built_in_solver": "NumPy/SciPy 1D Euler-Bernoulli Beam FEA & Modal Eigensolver (Not 3D Tet FEA)",
        "external_tools": ["FreeCADCmd", "ccx", "gmsh"],
        "subtypes": [
            {"id": "static_structural", "label": "Static Structural Stress & Deflection", "default_inputs": {"material": "aluminum_6061_t6", "boundary_condition": "cantilever_fixed_free", "load_n": 120.0, "length_mm": 120.0, "width_mm": 25.0, "thickness_mm": 4.0}},
            {"id": "modal_analysis", "label": "Modal Natural Frequencies (Modes 1-4)", "default_inputs": {"material": "aluminum_6061_t6", "boundary_condition": "cantilever_fixed_free", "load_n": 25.0, "length_mm": 140.0, "width_mm": 20.0, "thickness_mm": 3.0}},
            {"id": "load_sweep", "label": "Progressive Load Sweep & Yield Margin", "default_inputs": {"material": "abs_plastic", "boundary_condition": "simply_supported", "load_n": 80.0, "length_mm": 100.0, "width_mm": 30.0, "thickness_mm": 4.0}},
            {"id": "thermal_stress", "label": "Constrained Thermal Expansion & Stress", "default_inputs": {"material": "aluminum_6061_t6", "boundary_condition": "fixed_both_ends", "load_n": 50.0, "length_mm": 150.0, "width_mm": 20.0, "thickness_mm": 4.0, "delta_temp_c": 45.0}},
        ],
    },
    "thermal": {
        "label": "Thermal Analysis",
        "built_in_solver": "SciPy Multi-Node RC Thermal Network ODE Solver",
        "external_tools": ["ccx", "FreeCADCmd"],
        "subtypes": [
            {"id": "component_junction", "label": "Component Junction Temperature & Transient", "default_inputs": {"power_w": 6.5, "ambient_c": 28.0, "r_jc_c_w": 2.2, "r_cs_c_w": 0.6, "r_sa_c_w": 8.5, "t_max_c": 125.0, "duration_s": 300.0}},
            {"id": "enclosure_thermal_network", "label": "Enclosure Internal Air & Wall Equilibrium", "default_inputs": {"power_w": 8.0, "ambient_c": 25.0, "enclosure_area_m2": 0.045, "h_conv_w_m2k": 8.5, "thermal_cap_j_k": 140.0, "t_max_c": 65.0, "duration_s": 600.0}},
            {"id": "heatsink_sizing", "label": "Heatsink Selection & Thermal Resistance", "default_inputs": {"power_w": 15.0, "ambient_c": 35.0, "r_jc_c_w": 1.5, "r_cs_c_w": 0.5, "r_sa_c_w": 5.0, "t_max_c": 110.0, "duration_s": 300.0}},
            {"id": "forced_air_cooling", "label": "Forced-Air Cooling CFM Requirement", "default_inputs": {"power_w": 28.0, "ambient_c": 30.0, "delta_t_air_target_c": 12.0, "r_jc_c_w": 1.1, "r_cs_c_w": 0.4, "r_sa_c_w": 2.5, "t_max_c": 105.0}},
        ],
    },
    "robotics": {
        "label": "Robotics Simulation",
        "built_in_solver": "Planar Kinematic / Differential-Drive & 2D Raycast Simulator + URDF/SDF Exporter (Not Gazebo)",
        "external_tools": ["gz", "ros2"],
        "subtypes": [
            {"id": "differential_drive_nav", "label": "Differential Drive Navigation & Wheel Torque", "default_inputs": {"robot_mass_kg": 4.5, "wheel_radius_m": 0.05, "wheel_base_m": 0.24, "target_x_m": 4.0, "target_y_m": 2.5, "v_max_ms": 0.9, "obstacle_x_m": 2.0, "obstacle_y_m": 1.1, "obstacle_r_m": 0.45}},
            {"id": "arm_joint_kinematics", "label": "2-DOF Robotic Joint Sweep & Holding Torque", "default_inputs": {"l1_m": 0.25, "l2_m": 0.20, "payload_kg": 0.6, "joint1_deg": 45.0, "joint2_deg": -30.0, "motor_stall_nm": 3.5}},
            {"id": "lidar_obstacle_avoidance", "label": "2D LiDAR Scan & Obstacle Detection", "default_inputs": {"sensor_range_m": 5.0, "fov_deg": 180.0, "num_beams": 37, "obstacle_x_m": 2.2, "obstacle_y_m": 0.4, "obstacle_r_m": 0.5}},
        ],
    },
    "motion_physics": {
        "label": "Motion & Physics",
        "built_in_solver": "SciPy Rigid-Body ODE Integrator & Composite CoG Stability Analyzer",
        "external_tools": ["gz"],
        "subtypes": [
            {"id": "gravity_collision_drop", "label": "Gravity Free-Fall & Restitution Bounce", "default_inputs": {"mass_kg": 0.45, "height_m": 1.2, "restitution": 0.55, "gravity_ms2": 9.81, "duration_s": 2.5}},
            {"id": "friction_incline", "label": "Inclined Plane Friction & Slip Threshold", "default_inputs": {"mass_kg": 1.2, "incline_deg": 28.0, "mu_static": 0.45, "mu_kinetic": 0.35, "duration_s": 2.0}},
            {"id": "joint_pendulum_motion", "label": "Damped Revolute Joint Dynamics", "default_inputs": {"arm_length_m": 0.3, "mass_kg": 0.4, "init_angle_deg": 55.0, "damping_nms": 0.04, "drive_torque_nm": 0.0, "duration_s": 3.0}},
            {"id": "cog_stability_analysis", "label": "Composite Center of Gravity & Tip-Over Stability", "default_inputs": {"footprint_width_mm": 120.0, "footprint_depth_mm": 160.0, "parts": [{"name": "Battery", "mass_g": 180, "x_mm": 0, "y_mm": 14, "z_mm": -10}, {"name": "Chassis", "mass_g": 240, "x_mm": 0, "y_mm": 22, "z_mm": 0}, {"name": "Sensor Head", "mass_g": 95, "x_mm": 8, "y_mm": 78, "z_mm": 15}]}},
        ],
    },
    "environmental": {
        "label": "Environmental & Endurance Estimates",
        "built_in_solver": "Analytical Empirical Estimator (Simulation/Estimate Only — Not Lab Certified)",
        "external_tools": [],
        "subtypes": [
            {"id": "drop_impact_shock", "label": "Drop Shock & Cushion Deceleration Estimate", "default_inputs": {"mass_kg": 0.35, "drop_height_m": 1.5, "cushion_mm": 4.0, "shock_limit_g": 120.0}},
            {"id": "vibration_psd_resonance", "label": "Vibration Transmissibility & Resonance", "default_inputs": {"natural_freq_hz": 65.0, "damping_zeta": 0.08, "sweep_max_hz": 200.0, "base_accel_g": 2.5}},
            {"id": "temperature_exposure", "label": "Ambient Operating Extremes & Derating", "default_inputs": {"t_min_c": -10.0, "t_max_c": 55.0, "component_max_c": 85.0, "battery_min_c": 0.0, "internal_rise_c": 22.0}},
            {"id": "ingress_planning", "label": "Dust & Water Ingress Gasket Planner", "default_inputs": {"target_tier": "IP65_design_target", "gasket_compression_pct": 28.0, "vent_membrane": True, "conformal_coating": True}},
            {"id": "weather_exposure", "label": "UV / Humidity / Condensation Risk Estimate", "default_inputs": {"enclosure_material": "petg", "humidity_rh_pct": 85.0, "uv_exposed": True, "salt_mist": False}},
            {"id": "acoustic_noise", "label": "Acoustic SPL Attenuation & Noise Estimate", "default_inputs": {"source_spl_dba_1m": 58.0, "eval_distance_m": 2.5, "enclosure_attenuation_db": 8.0}},
            {"id": "battery_runtime", "label": "Battery Runtime & Peukert Discharge Curve", "default_inputs": {"capacity_mah": 3200.0, "nominal_v": 3.7, "active_ma": 240.0, "sleep_ma": 2.5, "duty_cycle_pct": 35.0, "regulator_eff": 0.88, "peukert_k": 1.05}},
            {"id": "mechanical_fatigue", "label": "S-N Mechanical Fatigue Life Estimate", "default_inputs": {"material": "aluminum_6061_t6", "alternating_stress_mpa": 115.0, "target_cycles": 1000000}},
        ],
    },
}


def _find_bin(env_var: str, candidates: List[str]) -> Optional[str]:
    custom = os.environ.get(env_var, "").strip()
    if custom and Path(custom).exists():
        return custom
    for cmd in candidates:
        found = shutil.which(cmd)
        if found:
            return found
    return None


def probe_simulation_capabilities() -> Dict[str, Any]:
    tools = {
        "ngspice": _find_bin("NGSPICE_PATH", ["ngspice"]),
        "wokwi_cli": _find_bin("WOKWI_CLI_PATH", ["wokwi-cli"]),
        "kicad_cli": _find_bin("KICAD_CLI_PATH", ["kicad-cli"]),
        "freecad_cmd": _find_bin("FREECAD_CMD_PATH", ["FreeCADCmd", "freecad"]),
        "calculix_ccx": _find_bin("CCX_PATH", ["ccx"]),
        "gmsh": _find_bin("GMSH_PATH", ["gmsh"]),
        "gazebo": _find_bin("GZ_PATH", ["gz", "ign", "gazebo"]),
        "ros2": _find_bin("ROS2_PATH", ["ros2"]),
    }
    try:
        import scipy

        scipy_version: Optional[str] = scipy.__version__
        scipy_ready = True
    except (ImportError, OSError):
        scipy_version = None
        scipy_ready = False

    return {
        "built_in_runtime": {
            "numpy": np.__version__,
            "scipy": scipy_version,
            "solvers_ready": scipy_ready,
        },
        "external_tools": {
            name: {"installed": bool(path), "path": path}
            for name, path in tools.items()
        },
        "implementation_matrix": [
            {
                "domain": "Electronics Simulation",
                "genuinely_implemented": "Built-in SciPy ODE/MNA solvers (RC, RLC, DC, digital timing, PWM ripple, DC motor back-EMF ODE, buck converter, NTC ADC) + SPICE .cir & Wokwi diagram.json generation",
                "externally_integrated": f"ngspice ({'ready' if tools['ngspice'] else 'not installed'}), wokwi-cli ({'ready' if tools['wokwi_cli'] else 'not installed'})",
                "notes": "Never fakes ngspice or Wokwi execution when binaries are missing.",
            },
            {
                "domain": "Mechanical Simulation",
                "genuinely_implemented": "NumPy/SciPy 20-element Euler-Bernoulli Beam FEA, static stress/deflection, FoS, load sweep, constrained thermal stress & 4-mode generalized eigensolver + CalculiX .inp & FreeCAD FEM script generation",
                "externally_integrated": f"FreeCADCmd ({'ready' if tools['freecad_cmd'] else 'not installed'}), CalculiX ccx ({'ready' if tools['calculix_ccx'] else 'not installed'})",
                "notes": "Requires material, boundary condition, and load before running.",
            },
            {
                "domain": "Thermal Analysis",
                "genuinely_implemented": "Multi-node RC thermal network ODE solver, enclosure heat equilibrium, heatsink selection & forced-air CFM estimation",
                "externally_integrated": f"Full 3D CFD / CalculiX thermal ({'ccx ready' if tools['calculix_ccx'] else 'requires external CFD/ccx'})",
                "notes": "Analytical lumped-parameter thermal network.",
            },
            {
                "domain": "Robotics Simulation",
                "genuinely_implemented": "Planar differential-drive waypoint navigation, 2-DOF joint kinematics/torque, 2D LiDAR raycast obstacle scan + genuine URDF/SDF XML generation",
                "externally_integrated": f"Gazebo ({'ready' if tools['gazebo'] else 'not installed'}), ROS 2 ({'ready' if tools['ros2'] else 'not installed'})",
                "notes": "Does not pretend Gazebo/ROS 2 launched unless installed.",
            },
            {
                "domain": "Motion & Physics",
                "genuinely_implemented": "SciPy rigid-body ODEs for gravity bounce, Coulomb friction incline, damped revolute joint dynamics & composite CAD/manual 3D Center of Gravity stability",
                "externally_integrated": "Bullet/MuJoCo multi-body contact engines not bundled",
                "notes": "Rigid-body analytical physics.",
            },
            {
                "domain": "Environmental Testing",
                "genuinely_implemented": "Analytical estimators for drop shock, PSD vibration transmissibility, thermal exposure, gasket ingress planning, weather checklist, acoustic SPL, Peukert battery runtime & Basquin S-N fatigue",
                "externally_integrated": "Physical environmental chamber / IP chamber / drop tower testing",
                "notes": "Explicitly labeled estimates — never certifies IP ratings or physical durability.",
            },
        ],
        "materials": [{"id": k, **v} for k, v in MATERIALS_DB.items()],
        "domains": SIMULATION_CATALOG,
    }


def _check_cancel(step: int, cancel_at: Optional[int], cancel_cb: Optional[Callable[[], bool]]) -> None:
    if cancel_at is not None and step >= cancel_at:
        raise SimulationCancelledError(f"Cancelled cleanly at solver stage {step}.")
    if cancel_cb and cancel_cb():
        raise SimulationCancelledError(f"Cancellation requested by user at solver stage {step}.")


def _build_report(
    summary: str,
    assumptions: Dict[str, Any],
    solver_info: Dict[str, Any],
    metrics: Dict[str, Any],
    warnings: List[str],
    failed_conditions: List[str],
    recommendations: List[str],
) -> Dict[str, Any]:
    return {
        "summary": summary,
        "input_assumptions": assumptions,
        "solver_information": solver_info,
        "results": metrics,
        "warnings": warnings,
        "failed_conditions": failed_conditions,
        "recommended_design_changes": recommendations,
    }


def _generate_spice_netlist(sim_type: str, inputs: Dict[str, Any], circuit_doc: Optional[Dict[str, Any]]) -> str:
    if circuit_doc and (circuit_doc.get("nodes") or []):
        nodes = circuit_doc.get("nodes") or []
        wires = circuit_doc.get("wires") or []
        lines = ["* BARBARIK AI Generated SPICE Netlist from Step 5 Schematic", f"* Nodes: {len(nodes)}, Wires: {len(wires)}"]
        for idx, n in enumerate(nodes, start=1):
            ref = n.get("refdes") or f"X{idx}"
            val = n.get("value") or n.get("name") or "GENERIC"
            lines.append(f"* {ref}: {val} ({n.get('category', 'component')})")
        lines.append(".op")
        lines.append(".end")
        return "\n".join(lines)

    if sim_type == "rc_transient":
        v = float(inputs.get("v_in", 5.0))
        r = float(inputs.get("r_ohm", 1000.0))
        c = float(inputs.get("c_uf", 10.0))
        dur = float(inputs.get("duration_ms", 50.0))
        return (
            "* BARBARIK AI RC Transient Netlist\n"
            f"V1 in 0 PULSE(0 {v} 0 1u 1u {dur}m {dur * 2}m)\n"
            f"R1 in out {r}\n"
            f"C1 out 0 {c}u IC=0\n"
            f".tran {max(dur / 200.0, 0.01):.4f}m {dur}m\n"
            ".print tran V(in) V(out)\n"
            ".end\n"
        )
    v = float(inputs.get("v_in", inputs.get("v_supply", 12.0)))
    return f"* BARBARIK AI Electronics Deck ({sim_type})\nV1 in 0 DC {v}\nR1 in 0 1k\n.op\n.end\n"


def _run_ngspice_if_available(netlist: str) -> Tuple[bool, str]:
    ngspice = _find_bin("NGSPICE_PATH", ["ngspice"])
    if not ngspice:
        raise ServiceUnavailableError(
            "ngspice is not installed on this host (set NGSPICE_PATH or install ngspice). "
            "No SPICE simulation was fabricated; select the built-in SciPy solver or install ngspice.",
            code="SIMULATION_TOOL_UNAVAILABLE",
            details={"required_tool": "ngspice"},
        )
    with tempfile.TemporaryDirectory() as tmp:
        cir = Path(tmp) / "circuit.cir"
        cir.write_text(netlist, encoding="utf-8")
        proc = subprocess.run([ngspice, "-b", str(cir)], capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            raise ServiceUnavailableError(
                f"ngspice failed with code {proc.returncode}: {proc.stderr.strip()[:300]}",
                code="SIMULATION_TOOL_FAILED",
            )
        return True, proc.stdout[:4000]


def run_electronics_simulation(
    sim_type: str,
    requested_engine: str,
    inputs: Dict[str, Any],
    circuit_doc: Optional[Dict[str, Any]],
    cancel_at: Optional[int],
    cancel_cb: Optional[Callable[[], bool]],
) -> Dict[str, Any]:
    logs: List[Dict[str, Any]] = []
    _check_cancel(1, cancel_at, cancel_cb)
    logs.append({"step": 1, "message": f"Initialized electronics model '{sim_type}' with requested engine '{requested_engine}'."})

    netlist = _generate_spice_netlist(sim_type, inputs, circuit_doc)
    wokwi_diagram = {
        "version": 1,
        "author": "BARBARIK AI Simulation Lab",
        "editor": "wokwi",
        "parts": [{"type": f"wokwi-{inputs.get('board', 'esp32')}-devkit-v1", "id": "mcu1", "top": 0, "left": 0}],
        "connections": [],
    }
    artifacts = {"spice_cir": netlist, "wokwi_json": json.dumps(wokwi_diagram, indent=2)}

    if requested_engine == "ngspice":
        ok, stdout = _run_ngspice_if_available(netlist)
        logs.append({"step": 2, "message": "Executed external ngspice batch runner."})
        return {
            "actual_solver": "ngspice CLI",
            "execution_mode": "external_tool",
            "ran_real_solver": ok,
            "assumptions": {"source": "external ngspice", "inputs": inputs},
            "results": {"metrics": {"ngspice_exit": 0}, "raw_stdout": stdout, "series": []},
            "report": _build_report(
                "ngspice batch simulation completed.",
                inputs,
                {"solver": "ngspice", "mode": "external_tool"},
                {"raw_lines": len(stdout.splitlines())},
                [],
                [],
                ["Inspect raw SPICE log for node operating points."],
            ),
            "logs": logs,
            "artifacts": artifacts,
        }

    if requested_engine == "wokwi":
        wokwi = _find_bin("WOKWI_CLI_PATH", ["wokwi-cli"])
        if not wokwi:
            raise ServiceUnavailableError(
                "wokwi-cli is not installed on this host (set WOKWI_CLI_PATH or install Wokwi CLI). "
                "Exported diagram.json artifact instead of fabricating firmware execution.",
                code="SIMULATION_TOOL_UNAVAILABLE",
                details={"required_tool": "wokwi-cli"},
            )

    _check_cancel(2, cancel_at, cancel_cb)
    solve_ivp = _load_scipy_solve_ivp()
    warnings: List[str] = []
    failed: List[str] = []
    recs: List[str] = []
    series: List[Dict[str, float]] = []
    metrics: Dict[str, Any] = {}
    assumptions: Dict[str, Any] = {"ideal_passive_components": True, **inputs}

    if sim_type == "rc_transient":
        v_in = float(inputs.get("v_in", 5.0))
        r = max(float(inputs.get("r_ohm", 1000.0)), 1e-3)
        c = max(float(inputs.get("c_uf", 10.0)), 1e-6) * 1e-6
        dur_s = max(float(inputs.get("duration_ms", 50.0)), 0.1) * 1e-3
        tau = r * c
        t_eval = np.linspace(0.0, dur_s, 80)
        sol = solve_ivp(lambda _t, y: [(v_in - y[0]) / tau], [0.0, dur_s], [0.0], t_eval=t_eval)
        series = [
            {"t_ms": round(float(t * 1000.0), 3), "v_out_v": round(float(v), 4), "i_ma": round(float((v_in - v) / r * 1000.0), 4)}
            for t, v in zip(sol.t, sol.y[0])
        ]
        fc_hz = 1.0 / (2.0 * math.pi * tau)
        v_final = float(sol.y[0][-1])
        metrics = {"tau_ms": round(tau * 1000.0, 3), "cutoff_freq_hz": round(fc_hz, 2), "v_final_v": round(v_final, 4), "i_peak_ma": round(v_in / r * 1000.0, 3)}
        if dur_s < 5 * tau:
            warnings.append(f"Window {dur_s * 1000:.1f} ms is shorter than 5*tau ({5 * tau * 1000:.1f} ms); capacitor has not reached 99.3% steady state.")
            recs.append(f"Increase simulation duration to >= {round(5 * tau * 1000, 1)} ms to inspect full settling.")

    elif sim_type == "rlc_response":
        v_in = float(inputs.get("v_in", 12.0))
        r = max(float(inputs.get("r_ohm", 12.0)), 1e-3)
        l = max(float(inputs.get("l_mh", 10.0)), 1e-4) * 1e-3
        c = max(float(inputs.get("c_uf", 22.0)), 1e-4) * 1e-6
        dur_s = max(float(inputs.get("duration_ms", 20.0)), 0.1) * 1e-3
        t_eval = np.linspace(0.0, dur_s, 100)
        # y[0] = Vc, y[1] = iL
        sol = solve_ivp(lambda _t, y: [y[1] / c, (v_in - r * y[1] - y[0]) / l], [0.0, dur_s], [0.0, 0.0], t_eval=t_eval)
        zeta = (r / 2.0) * math.sqrt(c / l)
        f0 = 1.0 / (2.0 * math.pi * math.sqrt(l * c))
        v_peak = float(np.max(sol.y[0]))
        overshoot_pct = max(0.0, (v_peak - v_in) / max(abs(v_in), 1e-6) * 100.0)
        series = [
            {"t_ms": round(float(t * 1000.0), 3), "v_cap_v": round(float(vc), 4), "i_inductor_a": round(float(il), 4)}
            for t, vc, il in zip(sol.t, sol.y[0], sol.y[1])
        ]
        metrics = {"damping_ratio": round(zeta, 3), "resonant_freq_hz": round(f0, 2), "v_peak_v": round(v_peak, 3), "overshoot_pct": round(overshoot_pct, 2)}
        if zeta < 0.7:
            warnings.append(f"Underdamped response (zeta={zeta:.2f}) creates {overshoot_pct:.1f}% voltage overshoot.")
            recs.append(f"Increase series damping R >= {round(1.4 * math.sqrt(l / c), 1)} Ohm or add snubber to avoid overvoltage.")

    elif sim_type == "dc_motor_control":
        v_sup = float(inputs.get("v_supply", 12.0))
        duty = max(0.0, min(100.0, float(inputs.get("duty_pct", 75.0)))) / 100.0
        v_eff = v_sup * duty
        r = max(float(inputs.get("r_arm_ohm", 1.8)), 0.05)
        l = max(float(inputs.get("l_arm_mh", 1.2)), 0.05) * 1e-3
        ke = max(float(inputs.get("ke_vs_rad", 0.045)), 1e-4)
        j = max(float(inputs.get("inertia_kgm2", 2.5e-5)), 1e-7)
        t_load = float(inputs.get("load_torque_nm", 0.03))
        b_visc = 1e-4
        dur_s = max(float(inputs.get("duration_ms", 250.0)), 10.0) * 1e-3
        t_eval = np.linspace(0.0, dur_s, 90)
        sol = solve_ivp(
            lambda _t, y: [(v_eff - r * y[0] - ke * y[1]) / l, (ke * y[0] - t_load - b_visc * y[1]) / j],
            [0.0, dur_s],
            [0.0, 0.0],
            t_eval=t_eval,
        )
        rpm_arr = sol.y[1] * 60.0 / (2.0 * math.pi)
        series = [
            {"t_ms": round(float(t * 1000.0), 2), "current_a": round(float(ia), 3), "rpm": round(float(rpm), 1)}
            for t, ia, rpm in zip(sol.t, sol.y[0], rpm_arr)
        ]
        i_stall = v_eff / r
        i_peak = float(np.max(sol.y[0]))
        rpm_ss = float(rpm_arr[-1])
        metrics = {"v_effective_v": round(v_eff, 2), "steady_rpm": round(rpm_ss, 1), "i_peak_a": round(i_peak, 3), "i_steady_a": round(float(sol.y[0][-1]), 3), "stall_torque_nm": round(ke * i_stall, 4)}
        if t_load >= ke * i_stall:
            failed.append("Load torque exceeds motor stall torque at the selected PWM duty cycle.")
            recs.append("Increase PWM duty cycle, raise supply voltage, or add gear reduction.")
        if i_peak > 4.0:
            warnings.append(f"Startup inrush current reaches {i_peak:.2f} A; ensure MOSFET/driver & trace width are rated.")

    elif sim_type == "pwm_filter_power":
        v_in = float(inputs.get("v_in", 12.0))
        duty = max(0.0, min(100.0, float(inputs.get("duty_pct", 50.0)))) / 100.0
        freq = max(float(inputs.get("pwm_freq_hz", 20000.0)), 1.0)
        r = max(float(inputs.get("r_ohm", 470.0)), 1.0)
        c = max(float(inputs.get("c_uf", 4.7)), 1e-3) * 1e-6
        tau = r * c
        period = 1.0 / freq
        dur_s = min(max(6 * tau, 15 * period), 0.1)
        t_eval = np.linspace(0.0, dur_s, 140)
        sol = solve_ivp(
            lambda t, y: [((v_in if ((t % period) / period) < duty else 0.0) - y[0]) / tau],
            [0.0, dur_s],
            [0.0],
            t_eval=t_eval,
            max_step=period / 6.0,
        )
        tail = sol.y[0][-30:]
        ripple_mv = (float(np.max(tail)) - float(np.min(tail))) * 1000.0
        series = [{"t_ms": round(float(t * 1000.0), 4), "v_out_v": round(float(v), 4)} for t, v in zip(sol.t, sol.y[0])]
        metrics = {"v_avg_expected_v": round(v_in * duty, 3), "v_avg_sim_v": round(float(np.mean(tail)), 3), "ripple_pp_mv": round(ripple_mv, 2), "cutoff_hz": round(1.0 / (2.0 * math.pi * tau), 2)}
        if ripple_mv > 100.0:
            warnings.append(f"Peak-to-peak PWM ripple is {ripple_mv:.1f} mV (>100 mV).")
            recs.append("Increase RC time constant or raise PWM frequency to attenuate ripple.")

    elif sim_type == "buck_converter_power":
        v_in = float(inputs.get("v_in", 12.0))
        v_t = float(inputs.get("v_target", 3.3))
        duty = max(0.05, min(0.95, v_t / max(v_in, 0.1)))
        l = max(float(inputs.get("l_uh", 47.0)), 1.0) * 1e-6
        c = max(float(inputs.get("c_uf", 47.0)), 1.0) * 1e-6
        r_load = max(float(inputs.get("r_load_ohm", 3.3)), 0.1)
        dur_s = max(float(inputs.get("duration_ms", 8.0)), 0.5) * 1e-3
        t_eval = np.linspace(0.0, dur_s, 100)
        # Averaged state-space buck model: dIL/dt = (D*Vin - Vout)/L, dVout/dt = (IL - Vout/Rload)/C
        sol = solve_ivp(
            lambda _t, y: [(duty * v_in - y[1]) / l, (y[0] - y[1] / r_load) / c],
            [0.0, dur_s],
            [0.0, 0.0],
            t_eval=t_eval,
        )
        v_peak = float(np.max(sol.y[1]))
        series = [{"t_ms": round(float(t * 1000.0), 3), "v_out_v": round(float(v), 4), "i_inductor_a": round(float(il), 3)} for t, il, v in zip(sol.t, sol.y[0], sol.y[1])]
        metrics = {"duty_cycle": round(duty, 3), "v_steady_v": round(float(sol.y[1][-1]), 3), "v_overshoot_v": round(v_peak, 3), "load_current_a": round(v_t / r_load, 3)}
        if v_peak > v_t * 1.25:
            warnings.append(f"Open-loop startup overshoot hits {v_peak:.2f} V (+{((v_peak / v_t) - 1) * 100:.0f}%).")
            recs.append("Enable soft-start ramp or increase output bulk capacitance.")

    elif sim_type == "digital_logic_timing":
        v_dd = float(inputs.get("v_dd", 3.3))
        r_drv = max(float(inputs.get("r_driver_ohm", 120.0)), 1.0)
        c_pf = max(float(inputs.get("c_load_pf", 45.0)), 1.0) * 1e-12
        freq_mhz = max(float(inputs.get("freq_mhz", 20.0)), 0.1)
        tau_ns = r_drv * c_pf * 1e9
        t_period_ns = 1000.0 / freq_mhz
        half_period_ns = t_period_ns / 2.0
        rise_10_90_ns = 2.197 * tau_ns
        t_eval = np.linspace(0.0, half_period_ns, 60)
        v_curve = [v_dd * (1.0 - math.exp(-t / max(tau_ns, 1e-6))) for t in t_eval]
        series = [{"t_ns": round(float(t), 3), "v_pin_v": round(float(v), 4)} for t, v in zip(t_eval, v_curve)]
        metrics = {"rise_time_10_90_ns": round(rise_10_90_ns, 3), "half_period_ns": round(half_period_ns, 2), "timing_margin_pct": round((1.0 - rise_10_90_ns / half_period_ns) * 100.0, 1)}
        if rise_10_90_ns > half_period_ns * 0.45:
            failed.append("Signal rise time consumes >45% of half clock period; risk of logic threshold violation.")
            recs.append("Reduce bus capacitive load, shorten trace, or increase driver strength.")

    elif sim_type == "sensor_adc_frontend":
        v_ref = float(inputs.get("v_ref", 3.3))
        r_up = max(float(inputs.get("r_pullup_ohm", 10000.0)), 1.0)
        r25 = max(float(inputs.get("r_ntc_25_ohm", 10000.0)), 1.0)
        beta = float(inputs.get("beta_k", 3950.0))
        bits = int(inputs.get("adc_bits", 12))
        temps = np.linspace(-20.0, 100.0, 25)
        counts_max = (2 ** bits) - 1
        series = []
        for tc in temps:
            tk = float(tc) + 273.15
            r_ntc = r25 * math.exp(beta * (1.0 / tk - 1.0 / 298.15))
            v_adc = v_ref * r_ntc / (r_up + r_ntc)
            series.append({"temp_c": round(float(tc), 1), "v_adc_v": round(v_adc, 4), "adc_count": round(v_adc / v_ref * counts_max, 0)})
        metrics = {"lsb_mv": round(v_ref / counts_max * 1000.0, 3), "v_adc_25c_v": round(v_ref * r25 / (r_up + r25), 4)}

    elif sim_type == "wokwi_mcu_bench":
        v_gpio = float(inputs.get("v_gpio", 3.3))
        ma = float(inputs.get("per_pin_ma", 12.0))
        pins = int(inputs.get("active_pins", 6))
        total_ma = ma * pins
        series = [{"pin_count": p, "total_gpio_ma": round(p * ma, 1)} for p in range(1, max(pins, 4) + 1)]
        metrics = {"total_gpio_ma": round(total_ma, 1), "estimated_gpio_power_mw": round(total_ma * v_gpio, 1), "wokwi_cli_installed": False}
        warnings.append("Wokwi CLI is not installed; generated diagram.json configuration and GPIO current budget without running MCU firmware emulation.")
        if total_ma > 150.0:
            failed.append("Cumulative GPIO current exceeds typical 150 mA package rail limit.")
            recs.append("Offload high-current loads to external MOSFETs or buffer drivers.")

    else:  # voltage_current_dc
        v_in = float(inputs.get("v_in", 12.0))
        r1 = max(float(inputs.get("r1_ohm", 10000.0)), 1.0)
        r2 = max(float(inputs.get("r2_ohm", 3300.0)), 1.0)
        load_ma = float(inputs.get("load_ma", 15.0))
        # Sweeping load current from 0 to 2*load_ma
        loads = np.linspace(0.0, max(load_ma * 2.0, 20.0), 25)
        r_th = (r1 * r2) / (r1 + r2)
        v_th = v_in * r2 / (r1 + r2)
        series = [{"load_ma": round(float(im), 2), "v_out_v": round(max(0.0, v_th - (im / 1000.0) * r_th), 4)} for im in loads]
        v_loaded = v_th - (load_ma / 1000.0) * r_th
        metrics = {"v_unloaded_v": round(v_th, 4), "v_loaded_v": round(max(0.0, v_loaded), 4), "thevenin_r_ohm": round(r_th, 2)}
        if v_loaded < v_th * 0.8:
            warnings.append("Loaded voltage sags >20% due to high Thevenin impedance; resistor dividers should not supply load power.")
            recs.append("Replace resistive divider with a buffer op-amp or buck/LDO regulator.")

    _check_cancel(3, cancel_at, cancel_cb)
    logs.append({"step": 2, "message": f"SciPy solver computed {len(series)} data points successfully."})
    logs.append({"step": 3, "message": "Generated SPICE .cir & Wokwi artifacts alongside engineering report."})

    return {
        "actual_solver": "BARBARIK SciPy ODE/MNA Solver (Built-in)",
        "execution_mode": "built_in_solver",
        "ran_real_solver": True,
        "assumptions": assumptions,
        "results": {"metrics": metrics, "series": series, "netlist_preview": netlist[:600]},
        "report": _build_report(
            f"Built-in SciPy electronics simulation ({sim_type}) completed with {len(series)} points.",
            assumptions,
            {"solver": "BARBARIK SciPy ODE/MNA", "ngspice_installed": bool(_find_bin("NGSPICE_PATH", ["ngspice"])), "wokwi_installed": bool(_find_bin("WOKWI_CLI_PATH", ["wokwi-cli"]))},
            metrics,
            warnings,
            failed,
            recs or ["Validate tolerance margins against real component datasheets and bench measurements."],
        ),
        "logs": logs,
        "artifacts": artifacts,
    }


def _generate_calculix_inp(mat: Dict[str, Any], l_mm: float, w_mm: float, t_mm: float, load_n: float, bc: str) -> str:
    return (
        "** BARBARIK AI CalculiX (.inp) Structural Export Deck\n"
        f"** Geometry approx box: {l_mm} x {w_mm} x {t_mm} mm | BC: {bc} | Load: {load_n} N\n"
        f"*MATERIAL, NAME={mat['name'].replace(' ', '_')}\n"
        "*ELASTIC\n"
        f"{mat['elastic_modulus_gpa'] * 1000.0:.1f}, {mat['poisson_ratio']}\n"
        "*DENSITY\n"
        f"{mat['density_kg_m3'] * 1e-12:.4e}\n"
        "** Add 3D tetrahedral mesh *NODE / *ELEMENT via FreeCAD FEM or Gmsh before solving with ccx.\n"
        "*STEP\n*STATIC\n*END STEP\n"
    )


def _generate_freecad_fem_py(mat: Dict[str, Any], l_mm: float, w_mm: float, t_mm: float, load_n: float, bc: str) -> str:
    return (
        "# BARBARIK AI FreeCAD FEM Automation Macro\n"
        "import FreeCAD, ObjectsFem, Part\n"
        "doc = FreeCAD.newDocument('BarbarikFEA')\n"
        f"box = doc.addObject('Part::Box', 'DesignEnvelope')\n"
        f"box.Length = {l_mm}; box.Width = {w_mm}; box.Height = {t_mm}\n"
        "analysis = ObjectsFem.makeAnalysis(doc, 'Analysis')\n"
        f"# Material: {mat['name']} (E={mat['elastic_modulus_gpa']} GPa, Sy={mat['yield_strength_mpa']} MPa)\n"
        f"# Apply BC '{bc}' and force load {load_n} N before running CalculiX.\n"
        "doc.recompute()\n"
    )


def run_mechanical_simulation(
    sim_type: str,
    requested_engine: str,
    inputs: Dict[str, Any],
    cad_bbox_mm: Optional[List[float]],
    cancel_at: Optional[int],
    cancel_cb: Optional[Callable[[], bool]],
) -> Dict[str, Any]:
    mat_key = str(inputs.get("material", "")).strip()
    bc = str(inputs.get("boundary_condition", "")).strip()
    load_raw = inputs.get("load_n")

    missing = []
    if not mat_key or mat_key not in MATERIALS_DB:
        missing.append("material (select a valid engineering material from MATERIALS_DB)")
    if not bc:
        missing.append("boundary_condition (e.g., cantilever_fixed_free, simply_supported, fixed_both_ends)")
    if load_raw is None or float(load_raw) <= 0:
        missing.append("load_n (must be > 0 N)")
    if missing:
        raise ValidationError(
            "Mechanical FEA requires material properties, boundary conditions, and applied loads: " + "; ".join(missing),
            details={"missing_parameters": missing},
        )

    _check_cancel(1, cancel_at, cancel_cb)
    mat = MATERIALS_DB[mat_key]
    load_n = float(load_raw)
    l_mm = float(inputs.get("length_mm") or (cad_bbox_mm[0] if cad_bbox_mm and len(cad_bbox_mm) == 3 else 120.0))
    w_mm = float(inputs.get("width_mm") or (cad_bbox_mm[1] if cad_bbox_mm and len(cad_bbox_mm) == 3 else 25.0))
    t_mm = float(inputs.get("thickness_mm") or (cad_bbox_mm[2] if cad_bbox_mm and len(cad_bbox_mm) == 3 else 4.0))

    inp_text = _generate_calculix_inp(mat, l_mm, w_mm, t_mm, load_n, bc)
    fc_py = _generate_freecad_fem_py(mat, l_mm, w_mm, t_mm, load_n, bc)
    artifacts = {"calculix_inp": inp_text, "freecad_py": fc_py}

    if requested_engine in ("freecad_fem", "calculix"):
        tool_bin = _find_bin("CCX_PATH", ["ccx"]) if requested_engine == "calculix" else _find_bin("FREECAD_CMD_PATH", ["FreeCADCmd", "freecad"])
        if not tool_bin:
            raise ServiceUnavailableError(
                f"{requested_engine} binary is not installed on this host. Generated CalculiX .inp & FreeCAD Python macro instead of faking external 3D FEA.",
                code="FEM_SOLVER_UNAVAILABLE",
                details={"required_tool": requested_engine},
            )

    _check_cancel(2, cancel_at, cancel_cb)
    # Assemble 20-element 1D Euler-Bernoulli FEA matrices K and M
    n_elem = 20
    n_nodes = n_elem + 1
    n_dof = n_nodes * 2
    l_m = max(l_mm, 5.0) * 1e-3
    w_m = max(w_mm, 1.0) * 1e-3
    t_m = max(t_mm, 0.5) * 1e-3
    le = l_m / n_elem

    e_pa = mat["elastic_modulus_gpa"] * 1e9
    area = w_m * t_m
    iy = w_m * (t_m ** 3) / 12.0
    rho = mat["density_kg_m3"]
    c_dist = t_m / 2.0

    k_local = (e_pa * iy / (le ** 3)) * np.array([
        [12.0, 6.0 * le, -12.0, 6.0 * le],
        [6.0 * le, 4.0 * le * le, -6.0 * le, 2.0 * le * le],
        [-12.0, -6.0 * le, 12.0, -6.0 * le],
        [6.0 * le, 2.0 * le * le, -6.0 * le, 4.0 * le * le],
    ])
    m_local = (rho * area * le / 420.0) * np.array([
        [156.0, 22.0 * le, 54.0, -13.0 * le],
        [22.0 * le, 4.0 * le * le, 13.0 * le, -3.0 * le * le],
        [54.0, 13.0 * le, 156.0, -22.0 * le],
        [-13.0 * le, -3.0 * le * le, -22.0 * le, 4.0 * le * le],
    ])

    k_global = np.zeros((n_dof, n_dof))
    m_global = np.zeros((n_dof, n_dof))
    for e in range(n_elem):
        idx = slice(2 * e, 2 * e + 4)
        k_global[idx, idx] += k_local
        m_global[idx, idx] += m_local

    f_vec = np.zeros(n_dof)
    if bc == "cantilever_fixed_free":
        constrained = {0, 1}
        f_vec[-2] = -load_n
    elif bc == "fixed_both_ends":
        constrained = {0, 1, n_dof - 2, n_dof - 1}
        f_vec[n_elem] = -load_n  # midspan vertical DOF
    else:  # simply_supported
        constrained = {0, n_dof - 2}
        f_vec[n_elem] = -load_n

    free_dofs = [i for i in range(n_dof) if i not in constrained]
    k_ff = k_global[np.ix_(free_dofs, free_dofs)]
    m_ff = m_global[np.ix_(free_dofs, free_dofs)]
    eigh, solve = _load_scipy_linalg()
    u_free = solve(k_ff, f_vec[free_dofs], assume_a="pos")
    u_full = np.zeros(n_dof)
    u_full[free_dofs] = u_free

    _check_cancel(3, cancel_at, cancel_cb)
    # Nodal deflection & bending stress profile
    series: List[Dict[str, float]] = []
    max_stress_mpa = 0.0
    max_defl_mm = 0.0
    for e in range(n_elem + 1):
        x_mm = e * le * 1000.0
        defl_mm = abs(float(u_full[2 * e]) * 1000.0)
        # Curvature approximation via element strain
        if e < n_elem:
            ue = u_full[2 * e : 2 * e + 4]
            m_bend = abs(e_pa * iy * (6.0 * (ue[2] - ue[0]) / (le ** 2) - 4.0 * ue[1] / le - 2.0 * ue[3] / le))
        else:
            ue = u_full[2 * (n_elem - 1) : 2 * n_elem + 2]
            m_bend = abs(e_pa * iy * (-6.0 * (ue[2] - ue[0]) / (le ** 2) + 2.0 * ue[1] / le + 4.0 * ue[3] / le))
        stress_mpa = (m_bend * c_dist / iy) / 1e6
        if sim_type == "thermal_stress":
            delta_t = float(inputs.get("delta_temp_c", 45.0))
            alpha = mat["thermal_expansion_e_6_k"] * 1e-6
            thermal_mpa = (e_pa * alpha * delta_t) / 1e6 if bc == "fixed_both_ends" else 0.0
            stress_mpa += thermal_mpa
        max_stress_mpa = max(max_stress_mpa, stress_mpa)
        max_defl_mm = max(max_defl_mm, defl_mm)
        series.append({"x_mm": round(x_mm, 1), "deflection_mm": round(defl_mm, 4), "stress_mpa": round(stress_mpa, 2)})

    # Generalized eigenvalue modal analysis for modes 1-4
    evals, _ = eigh(k_ff, m_ff)
    freqs_hz = [round(math.sqrt(max(float(ev), 0.0)) / (2.0 * math.pi), 2) for ev in evals[:4]]
    fos = mat["yield_strength_mpa"] / max(max_stress_mpa, 1e-4)

    if sim_type == "load_sweep":
        series = [
            {
                "load_n": round(load_n * mult, 1),
                "stress_mpa": round(max_stress_mpa * mult, 2),
                "fos": round(mat["yield_strength_mpa"] / max(max_stress_mpa * mult, 1e-4), 2),
            }
            for mult in [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
        ]

    warnings: List[str] = ["Reduced-order 1D Euler-Bernoulli FEA model (does not capture stress concentration holes or 3D contact)."]
    failed: List[str] = []
    recs: List[str] = []
    if fos < 1.0:
        failed.append(f"Static stress ({max_stress_mpa:.1f} MPa) exceeds yield strength ({mat['yield_strength_mpa']} MPa), FoS={fos:.2f}.")
        recs.append("Increase wall/section thickness, add ribs/fillets, or switch to higher-yield alloy.")
    elif fos < 1.5:
        warnings.append(f"Marginal Factor of Safety (FoS={fos:.2f} < 1.5 target).")
        recs.append("Target FoS >= 2.0 for consumer hardware enclosures.")

    metrics = {
        "material": mat["name"],
        "max_stress_mpa": round(max_stress_mpa, 2),
        "yield_strength_mpa": mat["yield_strength_mpa"],
        "factor_of_safety": round(fos, 2),
        "max_deflection_mm": round(max_defl_mm, 4),
        "modal_freq_1_hz": freqs_hz[0] if freqs_hz else None,
        "modal_freqs_hz": freqs_hz,
        "mass_grams": round(rho * area * l_m * 1000.0, 2),
    }
    return {
        "actual_solver": "BARBARIK SciPy 20-Element Euler-Bernoulli FEA & Eigensolver (Built-in)",
        "execution_mode": "built_in_solver",
        "ran_real_solver": True,
        "assumptions": {"material": mat["name"], "boundary_condition": bc, "load_n": load_n, "box_mm": [l_mm, w_mm, t_mm]},
        "results": {"metrics": metrics, "series": series},
        "report": _build_report(
            f"Structural FEA ({sim_type}) computed max stress {max_stress_mpa:.1f} MPa (FoS {fos:.2f}), max deflection {max_defl_mm:.3f} mm, Mode-1 frequency {freqs_hz[0] if freqs_hz else 0} Hz.",
            {"material": mat, "boundary_condition": bc, "load_n": load_n, "dimensions_mm": [l_mm, w_mm, t_mm]},
            {"solver": "SciPy 1D Euler-Bernoulli FEA (20 elements)", "freecad_fem_installed": bool(_find_bin("FREECAD_CMD_PATH", ["FreeCADCmd", "freecad"])), "calculix_installed": bool(_find_bin("CCX_PATH", ["ccx"]))},
            metrics,
            warnings,
            failed,
            recs or ["Run 3D tetrahedral mesh FEA in FreeCAD FEM/CalculiX before tooling release."],
        ),
        "logs": [
            {"step": 1, "message": f"Validated material '{mat['name']}', BC '{bc}', load {load_n} N."},
            {"step": 2, "message": f"Assembled {n_dof}-DOF stiffness [K] and mass [M] matrices."},
            {"step": 3, "message": f"Solved static deflection and first {len(freqs_hz)} modal natural frequencies."},
        ],
        "artifacts": artifacts,
    }


def run_thermal_simulation(
    sim_type: str,
    inputs: Dict[str, Any],
    cancel_at: Optional[int],
    cancel_cb: Optional[Callable[[], bool]],
) -> Dict[str, Any]:
    _check_cancel(1, cancel_at, cancel_cb)
    p_w = max(float(inputs.get("power_w", 6.5)), 0.01)
    t_amb = float(inputs.get("ambient_c", 28.0))
    r_jc = float(inputs.get("r_jc_c_w", 2.2))
    r_cs = float(inputs.get("r_cs_c_w", 0.6))
    r_sa = float(inputs.get("r_sa_c_w", 8.5))
    t_max = float(inputs.get("t_max_c", 125.0))
    dur_s = max(float(inputs.get("duration_s", 300.0)), 10.0)

    _check_cancel(2, cancel_at, cancel_cb)
    # 2-node thermal RC ODE: Node 1 = Silicon/Junction (Cj=2.5 J/K), Node 2 = Heatsink/Enclosure (Cs=45 J/K)
    c_j = 2.5
    c_s = float(inputs.get("thermal_cap_j_k", 55.0))
    if sim_type == "enclosure_thermal_network":
        area = max(float(inputs.get("enclosure_area_m2", 0.045)), 0.005)
        h_conv = max(float(inputs.get("h_conv_w_m2k", 8.5)), 1.0)
        r_sa = 1.0 / (h_conv * area)

    g_jc = 1.0 / max(r_jc + r_cs, 0.05)
    g_sa = 1.0 / max(r_sa, 0.05)
    t_eval = np.linspace(0.0, dur_s, 60)
    solve_ivp = _load_scipy_solve_ivp()
    sol = solve_ivp(
        lambda _t, y: [
            (p_w - g_jc * (y[0] - y[1])) / c_j,
            (g_jc * (y[0] - y[1]) - g_sa * (y[1] - t_amb)) / c_s,
        ],
        [0.0, dur_s],
        [t_amb, t_amb],
        t_eval=t_eval,
    )
    series = [
        {"t_s": round(float(t), 1), "t_junction_c": round(float(tj), 2), "t_heatsink_c": round(float(ts), 2)}
        for t, tj, ts in zip(sol.t, sol.y[0], sol.y[1])
    ]
    t_j_ss = t_amb + p_w * (r_jc + r_cs + r_sa)
    r_sa_required = (t_max - t_amb) / p_w - (r_jc + r_cs)
    delta_t_air = max(float(inputs.get("delta_t_air_target_c", 12.0)), 1.0)
    # Q = m_dot * cp * dT => CFM ~= 1.76 * P_W / dT_C at sea-level air
    req_cfm = (1.76 * p_w) / delta_t_air

    if r_sa_required >= 25:
        hs_class = "Bare PCB copper pour / natural convection sufficient"
    elif r_sa_required >= 8:
        hs_class = "Compact stamped or extruded aluminum heatsink (passive)"
    elif r_sa_required >= 2.5:
        hs_class = "Tall finned aluminum heatsink or light airflow (>= 5 CFM)"
    elif r_sa_required > 0:
        hs_class = "Forced-air active fan heatsink or copper heatpipe required"
    else:
        hs_class = "Infeasible with current R_jc + R_cs even with ideal 0 C/W heatsink"

    warnings: List[str] = []
    failed: List[str] = []
    recs: List[str] = []
    if t_j_ss > t_max:
        failed.append(f"Steady-state temperature {t_j_ss:.1f} C exceeds limit {t_max:.1f} C.")
        recs.append(f"Select a heatsink with R_theta_SA <= {max(r_sa_required, 0.1):.2f} C/W or target {req_cfm:.1f} CFM airflow.")
    elif t_j_ss > t_max - 15.0:
        warnings.append(f"Thermal margin is tight ({t_max - t_j_ss:.1f} C headroom).")

    _check_cancel(3, cancel_at, cancel_cb)
    metrics = {
        "steady_junction_c": round(t_j_ss, 2),
        "simulated_end_junction_c": round(float(sol.y[0][-1]), 2),
        "simulated_end_heatsink_c": round(float(sol.y[1][-1]), 2),
        "required_r_sa_max_c_w": round(r_sa_required, 2),
        "recommended_heatsink": hs_class,
        "required_airflow_cfm": round(req_cfm, 2),
        "thermal_margin_c": round(t_max - t_j_ss, 2),
    }
    return {
        "actual_solver": "BARBARIK SciPy 2-Node RC Thermal Network Solver (Built-in)",
        "execution_mode": "built_in_solver",
        "ran_real_solver": True,
        "assumptions": {"power_w": p_w, "ambient_c": t_amb, "r_jc": r_jc, "r_cs": r_cs, "r_sa": round(r_sa, 3)},
        "results": {"metrics": metrics, "series": series},
        "report": _build_report(
            f"Thermal simulation predicts steady-state Tj={t_j_ss:.1f} C (max allowed {t_max:.1f} C).",
            inputs,
            {"solver": "SciPy Two-Node Thermal ODE", "lumped_approximation": True},
            metrics,
            warnings,
            failed,
            recs or [f"Heatsink guidance: {hs_class}."],
        ),
        "logs": [
            {"step": 1, "message": f"Built thermal network P={p_w} W, Tamb={t_amb} C."},
            {"step": 2, "message": "Integrated junction & heatsink transient temperature ODEs."},
            {"step": 3, "message": f"Computed required R_SA <= {r_sa_required:.2f} C/W and airflow {req_cfm:.2f} CFM."},
        ],
        "artifacts": {},
    }


def run_robotics_simulation(
    sim_type: str,
    requested_engine: str,
    inputs: Dict[str, Any],
    cancel_at: Optional[int],
    cancel_cb: Optional[Callable[[], bool]],
) -> Dict[str, Any]:
    _check_cancel(1, cancel_at, cancel_cb)
    mass_kg = float(inputs.get("robot_mass_kg", 4.5))
    r_w = float(inputs.get("wheel_radius_m", 0.05))
    w_base = float(inputs.get("wheel_base_m", 0.24))
    obs_x = float(inputs.get("obstacle_x_m", 2.0))
    obs_y = float(inputs.get("obstacle_y_m", 1.1))
    obs_r = float(inputs.get("obstacle_r_m", 0.45))

    urdf_xml = (
        '<?xml version="1.0"?>\n<robot name="barbarik_rover">\n'
        '  <link name="base_link"><inertial><mass value="'
        f'{mass_kg}"/><inertia ixx="0.04" ixy="0" ixz="0" iyy="0.06" iyz="0" izz="0.08"/></inertial></link>\n'
        '  <link name="left_wheel"/><joint name="left_wheel_joint" type="continuous"><parent link="base_link"/><child link="left_wheel"/><axis xyz="0 1 0"/></joint>\n'
        '  <link name="right_wheel"/><joint name="right_wheel_joint" type="continuous"><parent link="base_link"/><child link="right_wheel"/><axis xyz="0 1 0"/></joint>\n'
        "</robot>\n"
    )
    sdf_xml = (
        '<?xml version="1.0"?>\n<sdf version="1.8">\n  <world name="barbarik_arena">\n'
        '    <gravity>0 0 -9.81</gravity>\n'
        f'    <model name="obstacle_cylinder"><static>true</static><pose>{obs_x} {obs_y} 0.3 0 0 0</pose></model>\n'
        "  </world>\n</sdf>\n"
    )
    artifacts = {"urdf": urdf_xml, "sdf": sdf_xml}

    if requested_engine in ("gazebo", "ros2"):
        tool_bin = _find_bin("GZ_PATH", ["gz", "ign", "gazebo"]) if requested_engine == "gazebo" else _find_bin("ROS2_PATH", ["ros2"])
        if not tool_bin:
            raise ServiceUnavailableError(
                f"{requested_engine} is not installed on this host. Generated valid URDF & Gazebo SDF files instead of faking 3D physics.",
                code="ROBOTICS_SIM_UNAVAILABLE",
                details={"required_tool": requested_engine},
            )

    _check_cancel(2, cancel_at, cancel_cb)
    warnings: List[str] = ["Planar kinematic simulation + URDF/SDF generator (not full Gazebo/Bullet physics)."]
    failed: List[str] = []
    recs: List[str] = []
    series: List[Dict[str, float]] = []
    metrics: Dict[str, Any] = {}

    if sim_type == "arm_joint_kinematics":
        l1 = float(inputs.get("l1_m", 0.25))
        l2 = float(inputs.get("l2_m", 0.20))
        payload = float(inputs.get("payload_kg", 0.6))
        j1_deg = float(inputs.get("joint1_deg", 45.0))
        j2_deg = float(inputs.get("joint2_deg", -30.0))
        stall_nm = float(inputs.get("motor_stall_nm", 3.5))
        steps = np.linspace(0.0, 1.0, 40)
        max_torque = 0.0
        for s in steps:
            q1 = math.radians(j1_deg * float(s))
            q2 = math.radians(j2_deg * float(s))
            x = l1 * math.cos(q1) + l2 * math.cos(q1 + q2)
            y = l1 * math.sin(q1) + l2 * math.sin(q1 + q2)
            req_t = abs(payload * 9.81 * x) + 0.35 * 9.81 * (l1 * 0.5 * math.cos(q1))
            max_torque = max(max_torque, req_t)
            series.append({"progress_pct": round(float(s * 100.0), 1), "ee_x_m": round(x, 3), "ee_y_m": round(y, 3), "j1_torque_nm": round(req_t, 3)})
        metrics = {"final_x_m": series[-1]["ee_x_m"], "final_y_m": series[-1]["ee_y_m"], "peak_j1_torque_nm": round(max_torque, 3), "torque_margin_pct": round((1.0 - max_torque / max(stall_nm, 0.1)) * 100.0, 1)}
        if max_torque > stall_nm * 0.7:
            warnings.append("Peak holding torque exceeds 70% of actuator stall rating.")
            recs.append("Add counterbalance spring or upgrade gearbox reduction ratio.")

    elif sim_type == "lidar_obstacle_avoidance":
        r_max = float(inputs.get("sensor_range_m", 5.0))
        fov = float(inputs.get("fov_deg", 180.0))
        n_beams = int(inputs.get("num_beams", 37))
        min_dist = r_max
        for ang in np.linspace(-fov / 2.0, fov / 2.0, max(n_beams, 5)):
            th = math.radians(float(ang))
            dx, dy = math.cos(th), math.sin(th)
            # Ray-circle intersection from origin to (obs_x, obs_y, obs_r)
            proj = obs_x * dx + obs_y * dy
            d_perp_sq = (obs_x ** 2 + obs_y ** 2) - proj ** 2
            hit_dist = r_max
            if proj > 0 and d_perp_sq <= obs_r ** 2:
                hit_dist = min(r_max, max(0.05, proj - math.sqrt(max(0.0, obs_r ** 2 - d_perp_sq))))
            min_dist = min(min_dist, hit_dist)
            series.append({"angle_deg": round(float(ang), 1), "range_m": round(hit_dist, 3)})
        metrics = {"min_detected_distance_m": round(min_dist, 3), "beams_hitting_obstacle": sum(1 for pt in series if pt["range_m"] < r_max - 0.01)}

    else:  # differential_drive_nav
        gx = float(inputs.get("target_x_m", 4.0))
        gy = float(inputs.get("target_y_m", 2.5))
        v_max = float(inputs.get("v_max_ms", 0.9))
        x, y, th = 0.0, 0.0, 0.0
        dt = 0.1
        min_clear = 99.0
        for step in range(90):
            dx, dy = gx - x, gy - y
            dist_goal = math.hypot(dx, dy)
            clear = math.hypot(x - obs_x, y - obs_y) - obs_r
            min_clear = min(min_clear, clear)
            series.append({"t_s": round(step * dt, 1), "x_m": round(x, 3), "y_m": round(y, 3), "clearance_m": round(clear, 3)})
            if dist_goal < 0.08:
                break
            desired_th = math.atan2(dy, dx)
            # Simple potential-field repulsion when close to obstacle
            if clear < 0.8:
                desired_th += 0.65 * (0.8 - clear)
            err_th = (desired_th - th + math.pi) % (2.0 * math.pi) - math.pi
            v = min(v_max, dist_goal * 1.2)
            omega = max(-2.2, min(2.2, 2.5 * err_th))
            x += v * math.cos(th) * dt
            y += v * math.sin(th) * dt
            th += omega * dt
        final_err = math.hypot(gx - x, gy - y)
        wheel_torque_nm = mass_kg * 9.81 * 0.05 * r_w + mass_kg * 0.6 * r_w
        if min_clear < 0.0:
            failed.append("Robot footprint intersected obstacle boundary during navigation.")
            recs.append("Increase repulsion clearance gain or reduce approach speed.")
        metrics = {"final_goal_error_m": round(final_err, 3), "min_obstacle_clearance_m": round(min_clear, 3), "est_wheel_torque_nm": round(wheel_torque_nm, 3), "max_wheel_rad_s": round(v_max / max(r_w, 0.01), 1), "wheelbase_m": w_base}

    _check_cancel(3, cancel_at, cancel_cb)
    return {
        "actual_solver": "BARBARIK Planar Kinematics & Raycast Solver + URDF/SDF (Built-in)",
        "execution_mode": "built_in_solver",
        "ran_real_solver": True,
        "assumptions": inputs,
        "results": {"metrics": metrics, "series": series},
        "report": _build_report(
            f"Robotics simulation ({sim_type}) completed with URDF and Gazebo SDF artifacts ready.",
            inputs,
            {"solver": "BARBARIK Planar Kinematics", "gazebo_installed": bool(_find_bin("GZ_PATH", ["gz", "ign", "gazebo"])), "ros2_installed": bool(_find_bin("ROS2_PATH", ["ros2"]))},
            metrics,
            warnings,
            failed,
            recs or ["Launch exported world.sdf and robot.urdf in Gazebo/ROS 2 for full 3D rigid-body & SLAM testing."],
        ),
        "logs": [
            {"step": 1, "message": "Generated URDF robot description & Gazebo SDF arena."},
            {"step": 2, "message": f"Executed {sim_type} kinematics & sensor pass."},
            {"step": 3, "message": "Completed trajectory & torque checks."},
        ],
        "artifacts": artifacts,
    }


def run_motion_physics_simulation(
    sim_type: str,
    inputs: Dict[str, Any],
    cad_parts: Optional[List[Dict[str, Any]]],
    cancel_at: Optional[int],
    cancel_cb: Optional[Callable[[], bool]],
) -> Dict[str, Any]:
    _check_cancel(1, cancel_at, cancel_cb)
    warnings: List[str] = []
    failed: List[str] = []
    recs: List[str] = []
    series: List[Dict[str, float]] = []
    metrics: Dict[str, Any] = {}

    if sim_type == "cog_stability_analysis":
        parts = inputs.get("parts") or []
        if not parts and cad_parts:
            parts = [
                {
                    "name": p.get("name", "CAD Part"),
                    "mass_g": max(15.0, float(p.get("scale", [1, 1, 1])[0]) * 50.0),
                    "x_mm": float((p.get("position") or [0, 0, 0])[0]),
                    "y_mm": abs(float((p.get("position") or [0, 0, 0])[1])) + 20.0,
                    "z_mm": float((p.get("position") or [0, 0, 0])[2]),
                }
                for p in cad_parts
            ]
        if not parts:
            raise ValidationError("Provide at least one mass component or link a Step 4 CAD design for CoG calculation.")
        total_g = sum(max(float(p.get("mass_g", 10.0)), 0.1) for p in parts)
        cog_x = sum(float(p.get("mass_g", 10.0)) * float(p.get("x_mm", 0.0)) for p in parts) / total_g
        cog_y = sum(float(p.get("mass_g", 10.0)) * float(p.get("y_mm", 20.0)) for p in parts) / total_g
        cog_z = sum(float(p.get("mass_g", 10.0)) * float(p.get("z_mm", 0.0)) for p in parts) / total_g
        w_mm = max(float(inputs.get("footprint_width_mm", 120.0)), 5.0)
        d_mm = max(float(inputs.get("footprint_depth_mm", 160.0)), 5.0)
        lat_tip_deg = math.degrees(math.atan2(max(w_mm / 2.0 - abs(cog_x), 0.1), max(cog_y, 1.0)))
        long_tip_deg = math.degrees(math.atan2(max(d_mm / 2.0 - abs(cog_z), 0.1), max(cog_y, 1.0)))
        series = [{"part": str(p.get("name", "Part")), "mass_g": float(p.get("mass_g", 10.0)), "height_y_mm": float(p.get("y_mm", 20.0))} for p in parts]
        metrics = {"total_mass_g": round(total_g, 1), "cog_mm": [round(cog_x, 2), round(cog_y, 2), round(cog_z, 2)], "lateral_tip_angle_deg": round(lat_tip_deg, 1), "longitudinal_tip_angle_deg": round(long_tip_deg, 1)}
        if min(lat_tip_deg, long_tip_deg) < 25.0:
            warnings.append(f"Low tip-over margin ({min(lat_tip_deg, long_tip_deg):.1f} deg); device may topple on inclined surfaces.")
            recs.append("Lower heavy batteries closer to base plane or widen support footprint.")

    elif sim_type == "friction_incline":
        m = max(float(inputs.get("mass_kg", 1.2)), 0.01)
        deg = float(inputs.get("incline_deg", 28.0))
        mu_s = float(inputs.get("mu_static", 0.45))
        mu_k = float(inputs.get("mu_kinetic", 0.35))
        dur = max(float(inputs.get("duration_s", 2.0)), 0.2)
        th = math.radians(deg)
        f_g_tan = m * 9.81 * math.sin(th)
        f_norm = m * 9.81 * math.cos(th)
        slips = f_g_tan > mu_s * f_norm
        accel = max(0.0, (f_g_tan - mu_k * f_norm) / m) if slips else 0.0
        for t in np.linspace(0.0, dur, 40):
            series.append({"t_s": round(float(t), 2), "velocity_ms": round(accel * float(t), 3), "displacement_m": round(0.5 * accel * float(t) ** 2, 3)})
        metrics = {"slips": slips, "critical_angle_deg": round(math.degrees(math.atan(mu_s)), 1), "downslope_accel_ms2": round(accel, 3)}
        if slips:
            warnings.append(f"Incline {deg} deg exceeds static friction limit ({metrics['critical_angle_deg']} deg); object slides.")

    elif sim_type == "joint_pendulum_motion":
        l = max(float(inputs.get("arm_length_m", 0.3)), 0.02)
        m = max(float(inputs.get("mass_kg", 0.4)), 0.01)
        th0 = math.radians(float(inputs.get("init_angle_deg", 55.0)))
        c_damp = float(inputs.get("damping_nms", 0.04))
        torque = float(inputs.get("drive_torque_nm", 0.0))
        dur = max(float(inputs.get("duration_s", 3.0)), 0.2)
        inertia = m * l * l
        t_eval = np.linspace(0.0, dur, 80)
        solve_ivp = _load_scipy_solve_ivp()
        sol = solve_ivp(lambda _t, y: [y[1], (torque - m * 9.81 * l * math.sin(y[0]) - c_damp * y[1]) / inertia], [0.0, dur], [th0, 0.0], t_eval=t_eval)
        series = [{"t_s": round(float(t), 3), "angle_deg": round(math.degrees(float(q)), 2), "omega_rad_s": round(float(w), 3)} for t, q, w in zip(sol.t, sol.y[0], sol.y[1])]
        metrics = {"peak_angle_deg": round(max(abs(math.degrees(float(q))) for q in sol.y[0]), 2), "final_angle_deg": round(math.degrees(float(sol.y[0][-1])), 2)}

    else:  # gravity_collision_drop
        m = max(float(inputs.get("mass_kg", 0.45)), 0.01)
        h = max(float(inputs.get("height_m", 1.2)), 0.01)
        e = max(0.0, min(0.98, float(inputs.get("restitution", 0.55))))
        g = float(inputs.get("gravity_ms2", 9.81))
        dur = max(float(inputs.get("duration_s", 2.5)), 0.2)
        y_pos, v_pos = h, 0.0
        dt = dur / 120.0
        bounces = 0
        for i in range(121):
            t = i * dt
            if y_pos <= 0.0 and v_pos < 0.0:
                y_pos = 0.0
                v_pos = -e * v_pos
                bounces += 1
            series.append({"t_s": round(t, 3), "height_m": round(y_pos, 4), "velocity_ms": round(v_pos, 3)})
            v_pos -= g * dt
            y_pos += v_pos * dt
        v_imp = math.sqrt(2.0 * g * h)
        metrics = {"impact_velocity_ms": round(v_imp, 3), "impact_ke_j": round(0.5 * m * v_imp ** 2, 3), "first_rebound_m": round(h * e * e, 3), "bounces_in_window": bounces}

    _check_cancel(3, cancel_at, cancel_cb)
    return {
        "actual_solver": "BARBARIK SciPy Rigid-Body Physics Solver (Built-in)",
        "execution_mode": "built_in_solver",
        "ran_real_solver": True,
        "assumptions": inputs,
        "results": {"metrics": metrics, "series": series},
        "report": _build_report(
            f"Motion & physics simulation ({sim_type}) completed successfully.",
            inputs,
            {"solver": "SciPy Rigid-Body ODE Integrator"},
            metrics,
            warnings,
            failed,
            recs or ["Cross-check mass & inertia tensor properties against final CAD assembly."],
        ),
        "logs": [
            {"step": 1, "message": f"Initialized rigid-body parameters for {sim_type}."},
            {"step": 2, "message": f"Integrated motion trajectory ({len(series)} samples)."},
        ],
        "artifacts": {},
    }


def run_environmental_simulation(
    sim_type: str,
    inputs: Dict[str, Any],
    cancel_at: Optional[int],
    cancel_cb: Optional[Callable[[], bool]],
) -> Dict[str, Any]:
    _check_cancel(1, cancel_at, cancel_cb)
    disclaimer = "ESTIMATE ONLY: Analytical model — does NOT certify IP ratings, MIL-STD, IEC standards, or physical durability. Conduct lab qualification testing."
    warnings: List[str] = [disclaimer]
    failed: List[str] = []
    recs: List[str] = []
    series: List[Dict[str, Any]] = []
    metrics: Dict[str, Any] = {"estimate_only": True, "ip_rating_certified": False, "lab_qualification_required": True}

    if sim_type == "battery_runtime":
        cap_mah = max(float(inputs.get("capacity_mah", 3200.0)), 10.0)
        v_nom = float(inputs.get("nominal_v", 3.7))
        i_act = max(float(inputs.get("active_ma", 240.0)), 0.1)
        i_slp = max(float(inputs.get("sleep_ma", 2.5)), 0.0)
        duty = max(0.0, min(100.0, float(inputs.get("duty_cycle_pct", 35.0)))) / 100.0
        eff = max(0.3, min(0.99, float(inputs.get("regulator_eff", 0.88))))
        peukert = float(inputs.get("peukert_k", 1.05))
        i_avg = (i_act * duty + i_slp * (1.0 - duty)) / eff
        c_rate = i_avg / cap_mah
        eff_cap = cap_mah / max(c_rate ** (peukert - 1.0), 0.7) if c_rate > 0 else cap_mah
        eff_cap = min(cap_mah, eff_cap)
        runtime_h = eff_cap / max(i_avg, 0.1)
        for p in np.linspace(0.0, 1.0, 25):
            t_h = float(p) * runtime_h
            soc = (1.0 - float(p)) * 100.0
            v_cell = (v_nom - 0.7) + 0.7 * (1.0 - float(p) ** 0.75) + (0.45 if p < 0.1 else 0.0)
            series.append({"time_h": round(t_h, 2), "soc_pct": round(soc, 1), "est_cell_v": round(min(4.2, max(2.8, v_cell)), 3)})
        metrics.update({"avg_load_ma": round(i_avg, 2), "est_runtime_hours": round(runtime_h, 2), "energy_wh": round(cap_mah / 1000.0 * v_nom, 2)})
        if runtime_h < 8.0:
            warnings.append(f"Estimated runtime is {runtime_h:.1f} h; consider deep-sleep duty reduction.")

    elif sim_type == "vibration_psd_resonance":
        fn = max(float(inputs.get("natural_freq_hz", 65.0)), 1.0)
        zeta = max(float(inputs.get("damping_zeta", 0.08)), 0.005)
        f_max = max(float(inputs.get("sweep_max_hz", 200.0)), fn * 1.5)
        base_g = float(inputs.get("base_accel_g", 2.5))
        peak_t = 0.0
        for f in np.linspace(5.0, f_max, 60):
            r = float(f) / fn
            trans = math.sqrt((1.0 + (2 * zeta * r) ** 2) / (((1.0 - r ** 2) ** 2) + (2 * zeta * r) ** 2))
            peak_t = max(peak_t, trans)
            series.append({"freq_hz": round(float(f), 1), "transmissibility": round(trans, 3), "resp_g": round(trans * base_g, 2)})
        metrics.update({"peak_transmissibility_q": round(peak_t, 2), "peak_response_g": round(peak_t * base_g, 2), "resonance_hz": round(fn, 1)})
        if peak_t > 5.0:
            warnings.append(f"High resonance amplification Q={peak_t:.1f}x at {fn:.0f} Hz.")
            recs.append("Add elastomeric isolator grommets or stiffen mounting bosses to shift natural frequency.")

    elif sim_type == "drop_impact_shock":
        h = max(float(inputs.get("drop_height_m", 1.5)), 0.05)
        cush_mm = max(float(inputs.get("cushion_mm", 4.0)), 0.3)
        limit_g = float(inputs.get("shock_limit_g", 120.0))
        v_imp = math.sqrt(2.0 * 9.81 * h)
        # Half-sine approximate shock pulse across stopping distance
        a_peak_g = (v_imp ** 2) / (2.0 * (cush_mm * 1e-3) * 9.81) * (math.pi / 2.0)
        series = [{"cushion_mm": round(float(cm), 1), "est_peak_g": round((v_imp ** 2) / (2.0 * cm * 1e-3 * 9.81) * (math.pi / 2.0), 1)} for cm in np.linspace(1.0, max(12.0, cush_mm * 2), 16)]
        metrics.update({"impact_velocity_ms": round(v_imp, 2), "est_peak_shock_g": round(a_peak_g, 1), "shock_limit_g": limit_g})
        if a_peak_g > limit_g:
            failed.append(f"Estimated shock {a_peak_g:.0f} G exceeds component threshold {limit_g:.0f} G.")
            recs.append("Add corner elastomeric bumpers or increase internal crush stroke.")

    elif sim_type == "mechanical_fatigue":
        mat_key = str(inputs.get("material", "aluminum_6061_t6"))
        mat = MATERIALS_DB.get(mat_key, MATERIALS_DB["aluminum_6061_t6"])
        s_alt = max(float(inputs.get("alternating_stress_mpa", 115.0)), 1.0)
        target_n = int(inputs.get("target_cycles", 1000000))
        se = mat["fatigue_endurance_mpa"]
        su = mat["ultimate_strength_mpa"]
        # Basquin fit: N = 1e6 * (Se / S)^(1/b), b ~ -0.1
        est_cycles = 1e9 if s_alt <= se else 1e6 * ((se / s_alt) ** 9.0)
        series = [{"stress_mpa": round(float(s), 1), "est_cycles": round(min(1e9, 1e6 * ((se / max(float(s), 1.0)) ** 9.0)), 0)} for s in np.linspace(max(se * 0.6, 5.0), su * 0.85, 16)]
        metrics.update({"material": mat["name"], "endurance_limit_mpa": se, "est_cycles_to_failure": round(min(1e9, est_cycles), 0)})
        if est_cycles < target_n:
            failed.append(f"Estimated fatigue life ({est_cycles:.0f} cycles) is below target ({target_n}).")

    elif sim_type == "temperature_exposure":
        t_min = float(inputs.get("t_min_c", -10.0))
        t_max = float(inputs.get("t_max_c", 55.0))
        c_max = float(inputs.get("component_max_c", 85.0))
        b_min = float(inputs.get("battery_min_c", 0.0))
        rise = float(inputs.get("internal_rise_c", 22.0))
        worst_internal = t_max + rise
        metrics.update({"worst_internal_c": round(worst_internal, 1), "hot_margin_c": round(c_max - worst_internal, 1), "cold_charge_blocked": t_min < b_min})
        if worst_internal > c_max:
            failed.append(f"Ambient {t_max} C + {rise} C rise = {worst_internal} C exceeds {c_max} C.")
        if t_min < b_min:
            warnings.append(f"Minimum ambient {t_min} C falls below Li-Ion charge limit ({b_min} C); block charging below 0 C.")

    elif sim_type == "acoustic_noise":
        l1 = float(inputs.get("source_spl_dba_1m", 58.0))
        d = max(float(inputs.get("eval_distance_m", 2.5)), 0.1)
        atten = float(inputs.get("enclosure_attenuation_db", 8.0))
        series = [{"distance_m": round(float(dist), 2), "spl_dba": round(l1 - atten - 20.0 * math.log10(float(dist)), 1)} for dist in np.linspace(0.5, max(5.0, d * 2.0), 15)]
        metrics.update({"spl_at_eval_dba": round(l1 - atten - 20.0 * math.log10(d), 1), "free_field_attenuation_db": round(20.0 * math.log10(d), 1)})

    else:  # ingress_planning / weather_exposure
        comp = float(inputs.get("gasket_compression_pct", 28.0))
        vent = bool(inputs.get("vent_membrane", True))
        coat = bool(inputs.get("conformal_coating", True))
        uv = bool(inputs.get("uv_exposed", True))
        mat_enc = str(inputs.get("enclosure_material", "petg"))
        metrics.update({"design_checklist_ready": True, "gasket_compression_pct": comp, "vent_membrane": vent, "conformal_coating": coat})
        if not vent:
            warnings.append("Sealed enclosures without ePTFE pressure vents experience gasket pumping during thermal cycles.")
        if comp < 20.0 or comp > 40.0:
            warnings.append("Elastomer O-ring compression outside recommended 20%-35% window.")
        if uv and mat_enc == "pla_plastic":
            failed.append("PLA degrades rapidly under UV & outdoor humidity; select UV-stabilized ASA, PC, or anodized aluminum.")

    _check_cancel(2, cancel_at, cancel_cb)
    return {
        "actual_solver": "BARBARIK Analytical Environmental Estimator (Estimate Only)",
        "execution_mode": "built_in_solver",
        "ran_real_solver": True,
        "assumptions": {"estimate_only": True, **inputs},
        "results": {"metrics": metrics, "series": series},
        "report": _build_report(
            f"Environmental engineering estimate ({sim_type}) completed. {disclaimer}",
            inputs,
            {"solver": "Analytical Empirical Estimator", "certifies_ip_or_compliance": False},
            metrics,
            warnings,
            failed,
            recs or ["Use environmental chamber, calibrated shaker table, and IP nozzle test fixtures for qualification."],
        ),
        "logs": [
            {"step": 1, "message": f"Running analytical environmental estimate '{sim_type}'."},
            {"step": 2, "message": "Completed estimate with explicit non-certification disclaimers."},
        ],
        "artifacts": {},
    }
