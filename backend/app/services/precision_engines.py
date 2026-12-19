import csv
import io
import ipaddress
import json
import math
import re
import statistics
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List

import numpy as np
import sympy as sp

from app.core.exceptions import ValidationError
from app.schemas.electronics import CalculationRequest
from app.services.electrical_calc_service import ElectricalCalculatorService
from app.services.workspace_service import WorkspaceService

_PERIODIC_TABLE: Dict[str, tuple[int, float, str]] = {
    "H": (1, 1.008, "Hydrogen"),
    "He": (2, 4.0026, "Helium"),
    "Li": (3, 6.94, "Lithium"),
    "Be": (4, 9.0122, "Beryllium"),
    "B": (5, 10.81, "Boron"),
    "C": (6, 12.011, "Carbon"),
    "N": (7, 14.007, "Nitrogen"),
    "O": (8, 15.999, "Oxygen"),
    "F": (9, 18.998, "Fluorine"),
    "Ne": (10, 20.180, "Neon"),
    "Na": (11, 22.990, "Sodium"),
    "Mg": (12, 24.305, "Magnesium"),
    "Al": (13, 26.982, "Aluminum"),
    "Si": (14, 28.085, "Silicon"),
    "P": (15, 30.974, "Phosphorus"),
    "S": (16, 32.06, "Sulfur"),
    "Cl": (17, 35.45, "Chlorine"),
    "Ar": (18, 39.948, "Argon"),
    "K": (19, 39.098, "Potassium"),
    "Ca": (20, 40.078, "Calcium"),
    "Ti": (22, 47.867, "Titanium"),
    "Cr": (24, 51.996, "Chromium"),
    "Mn": (25, 54.938, "Manganese"),
    "Fe": (26, 55.845, "Iron"),
    "Co": (27, 58.933, "Cobalt"),
    "Ni": (28, 58.693, "Nickel"),
    "Cu": (29, 63.546, "Copper"),
    "Zn": (30, 65.38, "Zinc"),
    "Br": (35, 79.904, "Bromine"),
    "Ag": (47, 107.87, "Silver"),
    "I": (53, 126.90, "Iodine"),
    "Au": (79, 196.97, "Gold"),
    "Pb": (82, 207.2, "Lead"),
}

_UNIT_FACTORS: Dict[str, tuple[str, float]] = {
    # Length -> meter
    "mm": ("length", 1e-3),
    "cm": ("length", 1e-2),
    "m": ("length", 1.0),
    "km": ("length", 1e3),
    "in": ("length", 0.0254),
    "inch": ("length", 0.0254),
    "ft": ("length", 0.3048),
    "mi": ("length", 1609.344),
    # Mass -> kg
    "mg": ("mass", 1e-6),
    "g": ("mass", 1e-3),
    "kg": ("mass", 1.0),
    "lb": ("mass", 0.45359237),
    "oz": ("mass", 0.028349523125),
    # Time -> s
    "ms": ("time", 1e-3),
    "s": ("time", 1.0),
    "min": ("time", 60.0),
    "h": ("time", 3600.0),
    "hr": ("time", 3600.0),
    "day": ("time", 86400.0),
    # Data -> bytes
    "b": ("data", 1.0),
    "kb": ("data", 1024.0),
    "mb": ("data", 1024.0 ** 2),
    "gb": ("data", 1024.0 ** 3),
    "tb": ("data", 1024.0 ** 4),
    # Energy -> joule
    "j": ("energy", 1.0),
    "kj": ("energy", 1e3),
    "wh": ("energy", 3600.0),
    "kwh": ("energy", 3.6e6),
    "cal": ("energy", 4.184),
    "kcal": ("energy", 4184.0),
}

_SYMPY_LOCALS = {
    "x": sp.Symbol("x"),
    "y": sp.Symbol("y"),
    "z": sp.Symbol("z"),
    "t": sp.Symbol("t"),
    "n": sp.Symbol("n"),
    "pi": sp.pi,
    "e": sp.E,
    "oo": sp.oo,
    "sqrt": sp.sqrt,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "log": sp.log,
    "ln": sp.ln,
    "exp": sp.exp,
    "abs": sp.Abs,
    "factorial": sp.factorial,
    "Matrix": sp.Matrix,
}


def _d(val: Any) -> Decimal:
    return Decimal(str(val))


def _round2(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _parse_formula_atoms(formula: str) -> Dict[str, int]:
    """Parse chemical formulas including parentheses e.g. Ca(OH)2, H2SO4, C6H12O6."""
    tokens = re.findall(r"([A-Z][a-z]?|\(|\)|\d+)", formula.strip())
    if not tokens or "".join(tokens) != formula.strip():
        raise ValidationError(f"Invalid chemical formula: '{formula}'")

    stack: List[Dict[str, int]] = [{}]
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "(":
            stack.append({})
            i += 1
        elif tok == ")":
            if len(stack) == 1:
                raise ValidationError(f"Unmatched ')' in formula '{formula}'")
            group = stack.pop()
            mult = 1
            if i + 1 < len(tokens) and tokens[i + 1].isdigit():
                mult = int(tokens[i + 1])
                i += 1
            for el, cnt in group.items():
                stack[-1][el] = stack[-1].get(el, 0) + cnt * mult
            i += 1
        elif re.match(r"^[A-Z][a-z]?$", tok):
            if tok not in _PERIODIC_TABLE:
                raise ValidationError(f"Unknown chemical element '{tok}' in '{formula}'")
            mult = 1
            if i + 1 < len(tokens) and tokens[i + 1].isdigit():
                mult = int(tokens[i + 1])
                i += 1
            stack[-1][tok] = stack[-1].get(tok, 0) + mult
            i += 1
        else:
            raise ValidationError(f"Unexpected token '{tok}' in formula '{formula}'")

    if len(stack) != 1:
        raise ValidationError(f"Unclosed '(' in formula '{formula}'")
    return stack[0]


class PrecisionEngines:
    """Deterministic zero-hallucination math, finance, science, engineering, and data engines."""

    @staticmethod
    def solve_math(expression: str, mode: str = "auto", variable: str = "x") -> Dict[str, Any]:
        expr_raw = (expression or "").strip()
        if not expr_raw:
            raise ValidationError("Math expression cannot be empty.")

        clean_mode = (mode or "auto").strip().lower()
        var_sym = sp.Symbol(variable.strip() or "x")
        locals_map = {**_SYMPY_LOCALS, var_sym.name: var_sym}

        # Unit conversion mode: e.g. "12 km to m" or "100 C to F"
        conv_match = re.match(
            r"^\s*([-+]?\d+(?:\.\d+)?)\s*([a-zA-Z]+)\s+(?:to|in)\s+([a-zA-Z]+)\s*$",
            expr_raw,
        )
        if clean_mode == "convert" or conv_match:
            if not conv_match:
                raise ValidationError("Use format '<value> <from_unit> to <to_unit>' e.g. '100 km to mi'.")
            val = float(conv_match.group(1))
            u1 = conv_match.group(2).lower()
            u2 = conv_match.group(3).lower()
            if u1 in {"c", "f", "k"} and u2 in {"c", "f", "k"}:
                c_val = val if u1 == "c" else (val - 32.0) * 5.0 / 9.0 if u1 == "f" else val - 273.15
                out = c_val if u2 == "c" else c_val * 9.0 / 5.0 + 32.0 if u2 == "f" else c_val + 273.15
                return {"mode": "unit_conversion", "input": expr_raw, "result": round(out, 6), "unit": u2.upper()}
            if u1 in _UNIT_FACTORS and u2 in _UNIT_FACTORS and _UNIT_FACTORS[u1][0] == _UNIT_FACTORS[u2][0]:
                out = val * _UNIT_FACTORS[u1][1] / _UNIT_FACTORS[u2][1]
                return {"mode": "unit_conversion", "input": expr_raw, "result": round(out, 8), "unit": u2}
            raise ValidationError(f"Unsupported or incompatible units: '{u1}' -> '{u2}'.")

        normalized = expr_raw.replace("^", "**")

        # Equation solving
        if clean_mode == "solve" or ("=" in normalized and "==" not in normalized):
            if "=" in normalized:
                lhs_s, rhs_s = normalized.split("=", 1)
                lhs = sp.sympify(lhs_s, locals=locals_map)
                rhs = sp.sympify(rhs_s, locals=locals_map)
                eq = sp.Eq(lhs, rhs)
                sols = sp.solve(eq, var_sym)
            else:
                expr = sp.sympify(normalized, locals=locals_map)
                sols = sp.solve(expr, var_sym)
            return {
                "mode": "solve",
                "variable": var_sym.name,
                "exact_solutions": [str(s) for s in sols],
                "numeric_solutions": [float(sp.N(s)) if s.is_real is not False and sp.N(s).is_real else str(sp.N(s)) for s in sols],
            }

        if clean_mode == "diff":
            expr = sp.sympify(normalized, locals=locals_map)
            deriv = sp.diff(expr, var_sym)
            return {"mode": "derivative", "variable": var_sym.name, "exact": str(deriv), "simplified": str(sp.simplify(deriv))}

        if clean_mode == "integrate":
            expr = sp.sympify(normalized, locals=locals_map)
            integ = sp.integrate(expr, var_sym)
            return {"mode": "integral", "variable": var_sym.name, "exact": f"{integ} + C", "simplified": str(sp.simplify(integ))}

        if clean_mode == "simplify":
            expr = sp.sympify(normalized, locals=locals_map)
            return {"mode": "simplify", "exact": str(sp.simplify(expr)), "factored": str(sp.factor(expr))}

        if clean_mode == "stats":
            nums = [float(x.strip()) for x in expr_raw.split(",") if x.strip()]
            if not nums:
                raise ValidationError("Provide comma-separated numbers for stats mode.")
            return {
                "mode": "statistics",
                "count": len(nums),
                "sum": sum(nums),
                "mean": statistics.fmean(nums),
                "median": statistics.median(nums),
                "min": min(nums),
                "max": max(nums),
                "stdev": statistics.stdev(nums) if len(nums) > 1 else 0.0,
            }

        # General exact symbolic & numeric evaluation
        expr = sp.sympify(normalized, locals=locals_map)
        simplified = sp.simplify(expr)
        numeric: Any = None
        if not simplified.free_symbols:
            eval_val = sp.N(simplified, 15)
            numeric = str(eval_val).rstrip("0").rstrip(".") if "." in str(eval_val) else str(eval_val)
        return {
            "mode": "evaluate",
            "input": expr_raw,
            "exact": str(simplified),
            "numeric": numeric,
            "latex": sp.latex(simplified),
        }

    @staticmethod
    def finance_calc(operation: str, params: Dict[str, Any]) -> Dict[str, Any]:
        op = (operation or "").strip().lower()

        if op == "emi_loan":
            p = _d(params["principal"])
            annual_rate = _d(params["annual_rate_percent"])
            months = int(params["months"])
            if p <= 0 or months <= 0 or annual_rate < 0:
                raise ValidationError("Principal and months must be > 0, rate >= 0.")
            if annual_rate == 0:
                emi = p / _d(months)
            else:
                r = annual_rate / _d("1200")
                factor = (Decimal(1) + r) ** months
                emi = (p * r * factor) / (factor - Decimal(1))
            total_paid = emi * _d(months)
            total_interest = total_paid - p
            return {
                "operation": op,
                "monthly_emi": _round2(emi),
                "total_payment": _round2(total_paid),
                "total_interest": _round2(total_interest),
                "principal": _round2(p),
                "months": months,
            }

        if op == "compound_interest":
            p = _d(params["principal"])
            rate_pct = _d(params["annual_rate_percent"])
            years = float(params["years"])
            n = int(params.get("compounds_per_year", 12))
            amount = float(p) * ((1.0 + (float(rate_pct) / 100.0) / n) ** (n * years))
            interest = amount - float(p)
            return {
                "operation": op,
                "final_amount": f"{amount:.2f}",
                "total_interest": f"{interest:.2f}",
                "principal": _round2(p),
                "years": years,
            }

        if op == "roi":
            cost = _d(params["cost"])
            gain = _d(params["revenue_or_final_value"])
            if cost <= 0:
                raise ValidationError("Cost must be > 0.")
            net = gain - cost
            roi_pct = (net / cost) * Decimal(100)
            return {
                "operation": op,
                "net_profit": _round2(net),
                "roi_percent": _round2(roi_pct),
            }

        if op == "cagr":
            start_v = float(params["start_value"])
            end_v = float(params["end_value"])
            years = float(params["years"])
            if start_v <= 0 or end_v <= 0 or years <= 0:
                raise ValidationError("start_value, end_value, and years must be > 0.")
            cagr_pct = (((end_v / start_v) ** (1.0 / years)) - 1.0) * 100.0
            return {"operation": op, "cagr_percent": f"{cagr_pct:.2f}"}

        if op == "gst_tax":
            amount = _d(params["amount"])
            tax_pct = _d(params.get("tax_rate_percent", 18))
            inclusive = bool(params.get("tax_inclusive", False))
            if inclusive:
                base = amount / (Decimal(1) + tax_pct / Decimal(100))
                tax = amount - base
                gross = amount
            else:
                base = amount
                tax = base * (tax_pct / Decimal(100))
                gross = base + tax
            return {
                "operation": op,
                "base_amount": _round2(base),
                "tax_amount": _round2(tax),
                "total_amount": _round2(gross),
                "tax_rate_percent": str(tax_pct),
            }

        if op == "break_even":
            fixed = _d(params["fixed_cost"])
            price = _d(params["unit_price"])
            var_cost = _d(params["unit_variable_cost"])
            margin = price - var_cost
            if margin <= 0:
                raise ValidationError("Unit price must exceed unit variable cost.")
            units = math.ceil(float(fixed / margin))
            return {
                "operation": op,
                "break_even_units": units,
                "contribution_margin_per_unit": _round2(margin),
                "break_even_revenue": _round2(_d(units) * price),
            }

        if op == "npv":
            rate = float(params["discount_rate_percent"]) / 100.0
            flows = [float(x) for x in params["cash_flows"]]
            npv_val = sum(cf / ((1.0 + rate) ** t) for t, cf in enumerate(flows))
            return {"operation": op, "npv": f"{npv_val:.2f}", "discount_rate_percent": params["discount_rate_percent"]}

        raise ValidationError(
            "Unsupported finance operation. Use: emi_loan, compound_interest, roi, cagr, gst_tax, break_even, npv."
        )

    @staticmethod
    def science_and_engineering_calc(domain: str, operation: str, params: Dict[str, Any]) -> Dict[str, Any]:
        dom = (domain or "").strip().lower()
        op = (operation or "").strip().lower()

        if dom == "chemistry":
            if op == "molar_mass":
                formula = str(params.get("formula") or "").strip()
                atoms = _parse_formula_atoms(formula)
                breakdown = {}
                total = 0.0
                for el, cnt in atoms.items():
                    z, mass, name = _PERIODIC_TABLE[el]
                    part = mass * cnt
                    total += part
                    breakdown[el] = {"name": name, "atomic_number": z, "count": cnt, "mass_g_mol": round(part, 4)}
                return {"formula": formula, "molar_mass_g_per_mol": round(total, 4), "elements": breakdown}

            if op == "element_info":
                sym = str(params.get("symbol") or "").strip().capitalize()
                if sym not in _PERIODIC_TABLE:
                    raise ValidationError(f"Element '{sym}' not found in quick table.")
                z, mass, name = _PERIODIC_TABLE[sym]
                return {"symbol": sym, "name": name, "atomic_number": z, "atomic_mass": mass}

            if op == "ideal_gas":
                # PV = nRT (R = 0.082057 L*atm/(mol*K) or 8.31446 J/(mol*K))
                R = 8.3144626
                solve_for = str(params.get("solve_for") or "P").upper()
                P = params.get("P_pa")
                V = params.get("V_m3")
                n = params.get("n_mol")
                T = params.get("T_kelvin")
                if solve_for == "P":
                    val = float(n) * R * float(T) / float(V)
                    return {"P_pa": round(val, 4), "P_atm": round(val / 101325.0, 5)}
                if solve_for == "V":
                    return {"V_m3": round(float(n) * R * float(T) / float(P), 6)}
                if solve_for == "N":
                    return {"n_mol": round(float(P) * float(V) / (R * float(T)), 6)}
                if solve_for == "T":
                    return {"T_kelvin": round(float(P) * float(V) / (float(n) * R), 4)}
                raise ValidationError("solve_for must be P, V, n, or T.")

        if dom == "physics":
            if op == "kinematics":
                u = float(params.get("initial_velocity_mps", 0.0))
                a = float(params.get("acceleration_mps2", 9.80665))
                t = float(params["time_s"])
                v = u + a * t
                s = u * t + 0.5 * a * (t ** 2)
                return {"final_velocity_mps": round(v, 4), "displacement_m": round(s, 4)}
            if op == "energy":
                m = float(params["mass_kg"])
                v = float(params.get("velocity_mps", 0.0))
                h = float(params.get("height_m", 0.0))
                ke = 0.5 * m * (v ** 2)
                pe = m * 9.80665 * h
                return {"kinetic_energy_j": round(ke, 4), "potential_energy_j": round(pe, 4), "total_j": round(ke + pe, 4)}
            if op == "wave":
                c = float(params.get("speed_mps", 299792458.0))
                if "frequency_hz" in params:
                    f = float(params["frequency_hz"])
                    return {"frequency_hz": f, "wavelength_m": c / f, "period_s": 1.0 / f}
                if "wavelength_m" in params:
                    lam = float(params["wavelength_m"])
                    return {"wavelength_m": lam, "frequency_hz": c / lam}

        if dom == "electronics":
            req = CalculationRequest(calculator=op, inputs=params)  # type: ignore[arg-type]
            res = ElectricalCalculatorService.calculate(req)
            return {"formula": res.formula, "results": res.results, "units": res.units, "warnings": res.warnings}

        if dom == "network":
            if op == "subnet":
                cidr = str(params.get("cidr") or "").strip()
                net = ipaddress.ip_network(cidr, strict=False)
                hosts = net.num_addresses - 2 if net.version == 4 and net.prefixlen < 31 else net.num_addresses
                return {
                    "network": str(net.network_address),
                    "broadcast": str(net.broadcast_address) if net.version == 4 else None,
                    "netmask": str(net.netmask),
                    "prefix_length": net.prefixlen,
                    "usable_hosts": max(0, hosts),
                    "first_host": str(next(net.hosts(), net.network_address)),
                }

        raise ValidationError(
            f"Unsupported domain/operation: domain='{domain}', operation='{operation}'."
        )

    @staticmethod
    def analyze_data(
        user_id: str,
        workspace_id: str,
        data_or_path: str,
        operation: str = "summary",
        target_column: str = "",
        forecast_steps: int = 3,
    ) -> Dict[str, Any]:
        raw = (data_or_path or "").strip()
        if not raw:
            raise ValidationError("Provide inline CSV/JSON data or a workspace file path.")

        # Load from workspace file if it looks like a relative path
        if "\n" not in raw and not raw.startswith(("[", "{")) and (raw.endswith((".csv", ".json")) or "/" in raw):
            file_data = WorkspaceService.read_file(user_id, workspace_id, raw, start_line=1, end_line=2000)
            raw = file_data["raw_content"]

        rows: List[Dict[str, Any]] = []
        if raw.startswith(("[", "{")):
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and "criteria" in parsed and "options" in parsed:
                # Decision Intelligence weighted matrix
                weights = parsed["criteria"]
                ranked = []
                for opt in parsed["options"]:
                    score = sum(float(opt.get("scores", {}).get(k, 0)) * float(w) for k, w in weights.items())
                    ranked.append({"option": opt.get("name", "Option"), "weighted_score": round(score, 4)})
                ranked.sort(key=lambda r: r["weighted_score"], reverse=True)
                return {"operation": "decision_matrix", "ranked_options": ranked, "winner": ranked[0] if ranked else None}
            rows = parsed if isinstance(parsed, list) else [parsed]
        else:
            reader = csv.DictReader(io.StringIO(raw))
            rows = [dict(r) for r in reader]

        if not rows:
            raise ValidationError("Dataset is empty.")

        op = (operation or "summary").strip().lower()
        columns = list(rows[0].keys())
        numeric_cols: Dict[str, List[float]] = {}
        for col in columns:
            vals: List[float] = []
            for row in rows:
                try:
                    v_str = str(row.get(col, "")).strip().replace(",", "")
                    if v_str != "":
                        vals.append(float(v_str))
                except ValueError:
                    pass
            if len(vals) >= max(1, len(rows) // 2):
                numeric_cols[col] = vals

        if op == "forecast":
            col = target_column if target_column in numeric_cols else (next(iter(numeric_cols), ""))
            if not col:
                raise ValidationError("No numeric column found for forecasting.")
            y = np.array(numeric_cols[col], dtype=float)
            x = np.arange(len(y), dtype=float)
            slope, intercept = np.polyfit(x, y, 1) if len(y) >= 2 else (0.0, float(y[0]))
            steps = max(1, min(int(forecast_steps or 3), 24))
            preds = [round(float(slope * (len(y) + i) + intercept), 4) for i in range(steps)]
            return {
                "operation": "linear_forecast",
                "column": col,
                "slope_per_step": round(float(slope), 4),
                "historical_count": len(y),
                "forecast_next_steps": preds,
            }

        summary_stats: Dict[str, Any] = {}
        for col, vals in numeric_cols.items():
            summary_stats[col] = {
                "count": len(vals),
                "sum": round(sum(vals), 4),
                "mean": round(statistics.fmean(vals), 4),
                "median": round(statistics.median(vals), 4),
                "min": round(min(vals), 4),
                "max": round(max(vals), 4),
                "stdev": round(statistics.stdev(vals), 4) if len(vals) > 1 else 0.0,
            }

        return {
            "operation": "summary",
            "row_count": len(rows),
            "columns": columns,
            "numeric_statistics": summary_stats,
        }
