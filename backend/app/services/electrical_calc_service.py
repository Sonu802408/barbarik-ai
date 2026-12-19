import math
from typing import Any, Dict, List

from app.core.exceptions import ValidationError
from app.schemas.electronics import CalculationRequest, CalculationResponse, PowerSafetyRequest


def _pos_float(inputs: Dict[str, Any], key: str, allow_zero: bool = False) -> float:
    if key not in inputs or inputs[key] is None:
        raise ValidationError(f"Missing required input '{key}'.")
    try:
        val = float(inputs[key])
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Input '{key}' must be numeric.") from exc
    if (allow_zero and val < 0) or (not allow_zero and val <= 0):
        raise ValidationError(f"Input '{key}' must be {'non-negative' if allow_zero else 'greater than zero'}.")
    return val


class ElectricalCalculatorService:
    """Analytical electrical engineering calculators and battery/power safety engine."""

    @staticmethod
    def calculate(payload: CalculationRequest) -> CalculationResponse:
        c = payload.calculator
        inp = payload.inputs
        warnings: List[str] = []

        if c == "ohms_law":
            v = inp.get("voltage_v")
            i = inp.get("current_a")
            r = inp.get("resistance_ohm")
            provided = sum(x is not None and x != "" for x in (v, i, r))
            if provided != 2:
                raise ValidationError("Provide exactly two of: voltage_v, current_a, resistance_ohm.")
            if v is None or v == "":
                i_f, r_f = _pos_float(inp, "current_a", True), _pos_float(inp, "resistance_ohm")
                v_f = i_f * r_f
            elif i is None or i == "":
                v_f, r_f = _pos_float(inp, "voltage_v", True), _pos_float(inp, "resistance_ohm")
                i_f = v_f / r_f
            else:
                v_f, i_f = _pos_float(inp, "voltage_v", True), _pos_float(inp, "current_a")
                r_f = v_f / i_f
            p_w = v_f * i_f
            if p_w > 0.25:
                warnings.append("Power exceeds 0.25 W; ensure resistor wattage rating and derating.")
            return CalculationResponse(
                calculator=c,
                formula="V = I * R ; P = V * I",
                results={"voltage_v": round(v_f, 4), "current_a": round(i_f, 6), "resistance_ohm": round(r_f, 4), "power_w": round(p_w, 4)},
                units={"voltage_v": "V", "current_a": "A", "resistance_ohm": "Ω", "power_w": "W"},
                assumptions=["Steady-state DC resistive load", "Constant resistance (no thermal drift)"],
                warnings=warnings,
            )

        if c == "resistor_network":
            raw = inp.get("resistors_ohm")
            if not isinstance(raw, list) or len(raw) < 2:
                raise ValidationError("Provide resistors_ohm as a list of at least 2 positive values.")
            vals = [float(x) for x in raw]
            if any(x <= 0 for x in vals):
                raise ValidationError("All resistor values must be > 0.")
            series = sum(vals)
            parallel = 1.0 / sum(1.0 / x for x in vals)
            return CalculationResponse(
                calculator=c,
                formula="R_series = Σ R_i ; 1/R_parallel = Σ (1/R_i)",
                results={"series_ohm": round(series, 4), "parallel_ohm": round(parallel, 4)},
                units={"series_ohm": "Ω", "parallel_ohm": "Ω"},
                assumptions=["Ideal lumped resistors"],
                warnings=[],
            )

        if c == "voltage_divider":
            vin = _pos_float(inp, "v_in_v", True)
            r1 = _pos_float(inp, "r1_ohm")
            r2 = _pos_float(inp, "r2_ohm")
            vout = vin * (r2 / (r1 + r2))
            iq_ma = (vin / (r1 + r2)) * 1000.0
            warnings.append("Do NOT use a resistive divider to power active loads; any load current pulls Vout down.")
            if r1 + r2 > 200_000:
                warnings.append("High divider impedance (>200 kΩ) may violate ADC source-impedance limits.")
            return CalculationResponse(
                calculator=c,
                formula="Vout = Vin * R2 / (R1 + R2)",
                results={"v_out_v": round(vout, 4), "quiescent_current_ma": round(iq_ma, 4)},
                units={"v_out_v": "V", "quiescent_current_ma": "mA"},
                assumptions=["Unloaded divider output (I_load = 0)"],
                warnings=warnings,
            )

        if c == "power":
            v = _pos_float(inp, "voltage_v", True)
            i = _pos_float(inp, "current_a", True)
            p_w = v * i
            if p_w > 2.0:
                warnings.append("Dissipation > 2 W requires thermal budgeting (copper pour or heatsink).")
            return CalculationResponse(
                calculator=c,
                formula="P = V * I",
                results={"power_w": round(p_w, 4), "power_mw": round(p_w * 1000.0, 2)},
                units={"power_w": "W", "power_mw": "mW"},
                assumptions=["DC or RMS voltage/current with unity power factor"],
                warnings=warnings,
            )

        if c == "led_resistor":
            vs = _pos_float(inp, "supply_v")
            vf = _pos_float(inp, "led_vf_v", True)
            if_ma = _pos_float(inp, "led_current_ma")
            if vs <= vf:
                raise ValidationError("Supply voltage must exceed LED forward voltage (Vf).")
            i_a = if_ma / 1000.0
            r_ohm = (vs - vf) / i_a
            p_r = (i_a ** 2) * r_ohm
            if if_ma > 20:
                warnings.append("Standard indicator LEDs are typically rated <= 20 mA; verify LED datasheet If_max.")
            return CalculationResponse(
                calculator=c,
                formula="R = (Vs - Vf) / If ; P_R = If^2 * R",
                results={"resistor_ohm": round(r_ohm, 2), "resistor_power_w": round(p_r, 4), "recommended_resistor_rating_w": round(p_r * 2.0, 4)},
                units={"resistor_ohm": "Ω", "resistor_power_w": "W", "recommended_resistor_rating_w": "W"},
                assumptions=["Nominal Vf at target If", "2x power derating recommended"],
                warnings=warnings,
            )

        if c == "battery_capacity":
            cap_mah = _pos_float(inp, "capacity_mah")
            load_ma = _pos_float(inp, "avg_load_ma")
            nom_v = _pos_float(inp, "nominal_v")
            eff = float(inp.get("usable_efficiency", 0.85))
            if not (0.1 <= eff <= 1.0):
                raise ValidationError("usable_efficiency must be between 0.1 and 1.0.")
            hours = (cap_mah * eff) / load_ma
            wh = (cap_mah / 1000.0) * nom_v
            c_rate = load_ma / cap_mah
            if c_rate > 1.0:
                warnings.append(f"Average discharge rate ({c_rate:.2f}C) > 1C; verify cell continuous C-rating and voltage sag.")
            return CalculationResponse(
                calculator=c,
                formula="T_h = (Capacity_mAh * η) / I_avg_mA ; Wh = (Capacity_mAh / 1000) * V_nom",
                results={"estimated_runtime_h": round(hours, 2), "energy_wh": round(wh, 2), "discharge_c_rate": round(c_rate, 3)},
                units={"estimated_runtime_h": "hours", "energy_wh": "Wh", "discharge_c_rate": "C"},
                assumptions=[f"Usable capacity factor η={eff} accounting for cutoff & temperature"],
                warnings=warnings,
            )

        if c == "regulator_efficiency":
            vin = _pos_float(inp, "v_in_v")
            vout = _pos_float(inp, "v_out_v")
            iload_ma = _pos_float(inp, "load_current_ma", True)
            reg_type = str(inp.get("regulator_type", "ldo")).lower()
            i_a = iload_ma / 1000.0
            p_out = vout * i_a
            if reg_type == "ldo":
                if vin < vout:
                    raise ValidationError("LDO Vin must be >= Vout.")
                eff = (vout / vin) * 100.0
                p_loss = (vin - vout) * i_a
                if p_loss > 0.5:
                    warnings.append(f"LDO heat dissipation is {p_loss:.2f} W; consider a buck converter to avoid thermal shutdown.")
            else:
                assumed_eff = float(inp.get("switching_efficiency", 0.88))
                eff = min(max(assumed_eff, 0.3), 0.98) * 100.0
                p_in = p_out / (eff / 100.0)
                p_loss = p_in - p_out
            return CalculationResponse(
                calculator=c,
                formula="LDO: η = Vout/Vin, P_loss=(Vin-Vout)*I ; Buck: P_loss = P_out*(1/η - 1)",
                results={"efficiency_pct": round(eff, 2), "output_power_w": round(p_out, 3), "heat_loss_w": round(p_loss, 3)},
                units={"efficiency_pct": "%", "output_power_w": "W", "heat_loss_w": "W"},
                assumptions=["Steady-state load", "Neglects LDO quiescent current"],
                warnings=warnings,
            )

        if c == "rc_circuit":
            r_ohm = _pos_float(inp, "resistance_ohm")
            c_uf = _pos_float(inp, "capacitance_uf")
            c_f = c_uf * 1e-6
            tau_s = r_ohm * c_f
            fc_hz = 1.0 / (2.0 * math.pi * tau_s)
            return CalculationResponse(
                calculator=c,
                formula="τ = R * C ; fc = 1 / (2πRC) ; t_settle ≈ 5τ",
                results={"tau_ms": round(tau_s * 1000.0, 4), "cutoff_freq_hz": round(fc_hz, 3), "settling_5tau_ms": round(5.0 * tau_s * 1000.0, 4)},
                units={"tau_ms": "ms", "cutoff_freq_hz": "Hz", "settling_5tau_ms": "ms"},
                assumptions=["First-order ideal RC network", "Zero source/load loading"],
                warnings=[],
            )

        if c == "motor_current":
            p_mech_w = _pos_float(inp, "mechanical_power_w")
            v = _pos_float(inp, "voltage_v")
            eff = float(inp.get("motor_efficiency", 0.75))
            if not (0.1 <= eff <= 0.98):
                raise ValidationError("motor_efficiency must be between 0.1 and 0.98.")
            i_nom = p_mech_w / (eff * v)
            i_stall_est = i_nom * 4.5
            warnings.append("Brushed/BLDC stall and startup inrush currents are typically 3x–6x nominal; size MOSFETs and fuses for peak/stall.")
            return CalculationResponse(
                calculator=c,
                formula="I_nom = P_mech / (η * V)",
                results={"nominal_current_a": round(i_nom, 3), "estimated_inrush_a": round(i_stall_est, 2)},
                units={"nominal_current_a": "A", "estimated_inrush_a": "A"},
                assumptions=[f"Assumed motor+driver efficiency η={eff}", "Estimated inrush factor 4.5x"],
                warnings=warnings,
            )

        if c == "trace_width":
            i_a = _pos_float(inp, "current_a")
            temp_rise_c = _pos_float(inp, "temp_rise_c")
            copper_oz = float(inp.get("copper_oz", 1.0))
            layer_type = str(inp.get("layer", "external")).lower()
            k = 0.048 if layer_type == "external" else 0.024
            area_mils2 = (i_a / (k * (temp_rise_c ** 0.44))) ** (1.0 / 0.725)
            thickness_mils = copper_oz * 1.378
            width_mils = area_mils2 / thickness_mils
            width_mm = width_mils * 0.0254
            if width_mm > 5.0:
                warnings.append("Trace width > 5 mm; use a copper polygon pour or 2 oz copper instead of a narrow trace.")
            return CalculationResponse(
                calculator=c,
                formula="IPC-2221: I = k * ΔT^0.44 * A^0.725 ; W = A / (oz * 1.378 mil)",
                results={"trace_width_mm": round(width_mm, 3), "trace_width_mils": round(width_mils, 2), "cross_section_mils2": round(area_mils2, 2)},
                units={"trace_width_mm": "mm", "trace_width_mils": "mil", "cross_section_mils2": "mil²"},
                assumptions=[f"IPC-2221 ({layer_type} layer, {copper_oz} oz copper, ΔT={temp_rise_c} °C)"],
                warnings=warnings,
            )

        raise ValidationError(f"Unsupported calculator '{c}'.")

    @staticmethod
    def analyze_power_safety(payload: PowerSafetyRequest) -> Dict[str, Any]:
        """Evaluate battery chemistry, charging method, BMS protection, fusing, thermal & power budget."""
        critical_alerts: List[str] = []
        recommendations: List[str] = []

        is_lithium = payload.chemistry in ("li_ion", "lipo", "lifepo4")
        if is_lithium and not payload.has_bms_protection:
            critical_alerts.append(
                "UNSAFE CONFIGURATION: Lithium battery without BMS/PCM protection risks over-discharge, over-current fire, and cell swelling. Never bypass battery protection."
            )
        if is_lithium and not payload.has_ntc_thermistor:
            critical_alerts.append(
                "MISSING THERMAL PROTECTION: Add an NTC thermistor (JEITA charge window 0°C–45°C) connected to the charger IC TS pin."
            )
        if not payload.has_fuse_or_ptc:
            critical_alerts.append(
                "MISSING OVERCURRENT PROTECTION: Add a resettable PTC or fast-acting fuse rated above peak operating current and below wire/PCB ampacity."
            )

        if payload.chemistry in ("li_ion", "lipo"):
            charging_method = "Dedicated CC/CV Li-Ion charger IC (4.20V ±1% termination, pre-charge conditioning, JEITA NTC)."
        elif payload.chemistry == "lifepo4":
            charging_method = "Dedicated CC/CV LiFePO4 charger IC (3.60V–3.65V per cell termination, never use standard 4.2V Li-Ion charger)."
        elif payload.chemistry == "nimh":
            charging_method = "ΔV / ΔT NiMH charger controller with safety timer."
        elif payload.chemistry == "alkaline":
            charging_method = "Non-rechargeable primary cells—DO NOT attempt to charge; include reverse-polarity & Schottky isolation diode."
        else:
            charging_method = "Regulated DC supply with TVS surge, ESD, and reverse-polarity protection."

        nom_a = payload.nominal_current_ma / 1000.0
        peak_a = payload.peak_current_ma / 1000.0
        sys_power_w = payload.system_rail_v * nom_a
        fuse_rating_a = round(max(peak_a * 1.25, 0.25), 2)

        ldo_loss_w = 0.0
        if payload.regulator_type == "ldo" and payload.battery_voltage_v > payload.system_rail_v:
            ldo_loss_w = (payload.battery_voltage_v - payload.system_rail_v) * nom_a
            if ldo_loss_w > 0.6:
                recommendations.append(
                    f"LDO drops {(payload.battery_voltage_v - payload.system_rail_v):.2f} V at {nom_a:.2f} A ({ldo_loss_w:.2f} W heat). Switch to a synchronous buck converter."
                )

        runtime_h = None
        if payload.capacity_mah > 0 and payload.nominal_current_ma > 0:
            runtime_h = round((payload.capacity_mah * 0.85) / payload.nominal_current_ma, 2)

        return {
            "chemistry": payload.chemistry,
            "battery_voltage_v": payload.battery_voltage_v,
            "nominal_current_ma": payload.nominal_current_ma,
            "peak_current_ma": payload.peak_current_ma,
            "capacity_mah": payload.capacity_mah,
            "estimated_runtime_hours": runtime_h,
            "system_power_w": round(sys_power_w, 3),
            "estimated_regulator_loss_w": round(ldo_loss_w, 3),
            "recommended_charging_method": charging_method,
            "recommended_fuse_or_ptc_a": fuse_rating_a,
            "mandatory_protections": [
                "Over-voltage & under-voltage cutoff (OVP/UVP)" if is_lithium else "Reverse polarity & TVS clamp",
                f"Over-current fuse / PTC (~{fuse_rating_a} A hold/trip margin)",
                "JEITA NTC battery temperature monitoring" if is_lithium else "Thermal derating check",
            ],
            "critical_safety_alerts": critical_alerts,
            "recommendations": recommendations,
            "safety_status": "ACTION_REQUIRED" if critical_alerts else "PRELIMINARY_CHECK_OK",
            "disclaimer": "Calculated preliminary power & safety review only; physical thermal, short-circuit, and UL/IEC 62133 testing are still required.",
        }
