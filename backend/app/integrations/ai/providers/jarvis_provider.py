import asyncio
import json
import math
import re
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import sympy as sp

from app.integrations.ai.base import AIProvider, AIRequest, AIResponse, AIStreamChunk
from app.services.electronics_library_service import CURATED_COMPONENTS_SEED
from app.services.knowledge_service import CURATED_KNOWLEDGE_SEED

_HINGLISH_MARKERS = {
    "kya",
    "kaise",
    "kyon",
    "kyu",
    "bhai",
    "yaar",
    "bata",
    "batao",
    "samjha",
    "samjhao",
    "karo",
    "kare",
    "karna",
    "chahiye",
    "thik",
    "sahi",
    "bana",
    "banaye",
    "banau",
    "mera",
    "meri",
    "mere",
    "iske",
    "iska",
    "hota",
    "hai",
    "nahi",
    "nhi",
    "kaam",
    "puchho",
    "jarvis",
    "jarvice",
    "sab",
    "koi",
    "solution",
    "madad",
}

_STOP_WORDS = {
    "the",
    "a",
    "an",
    "is",
    "are",
    "was",
    "were",
    "to",
    "for",
    "of",
    "in",
    "on",
    "with",
    "and",
    "or",
    "how",
    "what",
    "why",
    "when",
    "where",
    "which",
    "can",
    "you",
    "me",
    "my",
    "i",
    "we",
    "it",
    "this",
    "that",
    "please",
    "help",
    "make",
    "build",
    "design",
    "fix",
    "solve",
}


def _is_hinglish(text: str) -> bool:
    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    hits = tokens.intersection(_HINGLISH_MARKERS)
    # Exclude generic English words like "jarvis" / "solution" alone unless paired with Hindi words
    hindi_only = hits - {"jarvis", "jarvice", "solution"}
    return len(hindi_only) >= 1


def _extract_keywords(text: str) -> List[str]:
    words = re.findall(r"[a-zA-Z0-9_+-]{2,}", text.lower())
    return [w for w in words if w not in _STOP_WORDS]


def _extract_project_context(system_prompt: str) -> str:
    if "ACTIVE PROJECT CONTEXT" not in system_prompt and "Active Project Context" not in system_prompt:
        return ""
    for marker in ("ACTIVE PROJECT CONTEXT", "Active Project Context"):
        idx = system_prompt.find(marker)
        if idx != -1:
            return system_prompt[idx : idx + 1500].strip()
    return ""


def _detect_action(system_prompt: str) -> str:
    match = re.search(r"Action:\s*([A-Z0-9 \-]+)\.", system_prompt)
    return match.group(1).strip() if match else "CHAT"


def _detect_expertise(system_prompt: str) -> str:
    lower = system_prompt.lower()
    if "plain language" in lower or "beginner" in lower:
        return "beginner"
    if "senior-engineer-level" in lower or "rigorous" in lower:
        return "advanced"
    return "intermediate"


def _try_solve_math_or_formula(prompt: str) -> Optional[str]:
    """Evaluate symbolic math, equations, calculus, or direct engineering formulas safely with SymPy."""
    clean = prompt.strip()
    lower = clean.lower()

    # 1. LED current-limiting resistor quick calculation
    if "led" in lower and ("resistor" in lower or "ohm" in lower or "v" in lower):
        volts = [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\s*v(?:olt)?\b", lower)]
        ma_match = re.search(r"(\d+(?:\.\d+)?)\s*ma\b", lower)
        if volts:
            vs = volts[0]
            vf = volts[1] if len(volts) >= 2 else (2.0 if vs >= 3.0 else 1.8)
            i_ma = float(ma_match.group(1)) if ma_match else 15.0
            if vs > vf and i_ma > 0:
                r_exact = (vs - vf) / (i_ma / 1000.0)
                p_mw = (vs - vf) * i_ma
                watt_rec = (
                    "a standard 0603 (0.1 W) or 1/4 W resistor is sufficient"
                    if p_mw < 50.0
                    else "use at least a 1/4 W (250 mW) resistor for 2x thermal margin"
                    if p_mw < 125.0
                    else f"use a power resistor rated >= {p_mw * 2 / 1000.0:.2f} W"
                )
                return (
                    f"### LED Current-Limiting Resistor Calculation\n"
                    f"- **Supply Voltage ($V_s$):** {vs:g} V | **Forward Voltage ($V_f$):** {vf:g} V | **Target Current ($I$):** {i_ma:g} mA\n"
                    f"- **Formula:** $R = \\frac{{V_s - V_f}}{{I}} = \\frac{{{vs:g} - {vf:g}}}{{{i_ma/1000.0:g}}} = \\mathbf{{{r_exact:.1f}\\ \\Omega}}$\n"
                    f"- **Power Dissipation:** $P = (V_s - V_f) \\cdot I = {p_mw:.1f}\\text{{ mW}}$ ({watt_rec}).\n"
                    f"- **Practical Choice:** Pick the next standard E24 value at or above **{math.ceil(r_exact)} Ohm** (e.g., 220 Ohm, 330 Ohm, or 470 Ohm depending on desired brightness)."
                )

    # 2. Battery runtime estimate (mAh + mA)
    mah_match = re.search(r"(\d+(?:\.\d+)?)\s*mah\b", lower)
    if mah_match and ("battery" in lower or "runtime" in lower or "backup" in lower or "hour" in lower or "kitni der" in lower or "chalega" in lower):
        cap_mah = float(mah_match.group(1))
        ma_matches = re.findall(r"(\d+(?:\.\d+)?)\s*ma\b", lower)
        if ma_matches:
            load_ma = float(ma_matches[-1])
            if load_ma > 0:
                ideal_h = cap_mah / load_ma
                real_h = ideal_h * 0.85
                return (
                    f"### Battery Runtime Estimate\n"
                    f"- **Battery Capacity:** {cap_mah:g} mAh | **Average Load:** {load_ma:g} mA\n"
                    f"- **Ideal Runtime:** $\\frac{{{cap_mah:g}}}{{{load_ma:g}}} = {ideal_h:.2f}\\text{{ hours}}$\n"
                    f"- **Realistic Runtime (~85% usable capacity / regulator efficiency):** **~{real_h:.2f} hours** ({real_h * 60:.0f} minutes)"
                )

    # 3. Ohm's Law (any two of V, I, R)
    if any(k in lower for k in ("ohm", "current", "voltage", "resistance", "watt", "power")):
        v_m = re.search(r"(\d+(?:\.\d+)?)\s*v(?:olt)?\b", lower)
        a_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:a|amp|amps)\b", lower)
        ma_m = re.search(r"(\d+(?:\.\d+)?)\s*ma\b", lower)
        r_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:ohm|ohms|ω)\b", lower)
        v_val = float(v_m.group(1)) if v_m else None
        i_val = float(a_m.group(1)) if a_m else (float(ma_m.group(1)) / 1000.0 if ma_m else None)
        r_val = float(r_m.group(1)) if r_m else None
        present = sum(x is not None for x in (v_val, i_val, r_val))
        if present >= 2:
            if v_val is not None and r_val is not None and r_val > 0:
                i_val = v_val / r_val
            elif v_val is not None and i_val is not None and i_val > 0:
                r_val = v_val / i_val
            elif i_val is not None and r_val is not None:
                v_val = i_val * r_val
            if v_val is not None and i_val is not None and r_val is not None:
                p_val = v_val * i_val
                return (
                    f"### Ohm's Law & Power Result\n"
                    f"- **Voltage ($V$):** {v_val:.4g} V\n"
                    f"- **Current ($I$):** {i_val:.4g} A ({i_val * 1000:.3g} mA)\n"
                    f"- **Resistance ($R$):** {r_val:.4g} Ohm\n"
                    f"- **Power ($P = V \\cdot I$):** {p_val:.4g} W (use a resistor/component rated at least **2× = {p_val * 2:.3g} W** for thermal safety)."
                )

    # 4. Explicit equation solving: e.g. "solve x^2 - 5*x + 6 = 0"
    if lower.startswith(("solve ", "calculate ", "compute ", "eval ")) or re.fullmatch(
        r"[\d\s\+\-\*/\^\(\)\.xXyYzZ=]+", clean
    ):
        expr_text = re.sub(r"^(?:solve|calculate|compute|eval)\s+", "", clean, flags=re.IGNORECASE).strip()
        expr_text = expr_text.replace("^", "**")
        if "=" in expr_text and expr_text.count("=") == 1:
            lhs_s, rhs_s = expr_text.split("=")
            try:
                lhs = sp.sympify(lhs_s)
                rhs = sp.sympify(rhs_s)
                symbols = sorted((lhs - rhs).free_symbols, key=lambda s: s.name)
                if symbols:
                    sols = sp.solve(sp.Eq(lhs, rhs), symbols[0])
                    return (
                        f"### Symbolic Equation Solution\n"
                        f"- **Equation:** `{lhs_s.strip()} = {rhs_s.strip()}`\n"
                        f"- **Solution for `{symbols[0]}`:** `{sols}`"
                    )
            except Exception:
                pass
        else:
            try:
                if len(expr_text) <= 120:
                    expr = sp.sympify(expr_text)
                    simplified = sp.simplify(expr)
                    numeric = simplified.evalf() if not simplified.free_symbols else None
                    if numeric is not None:
                        return f"### Calculation Result\n- **Expression:** `{clean}`\n- **Exact:** `{simplified}`\n- **Numeric:** **{numeric}**"
                    return f"### Symbolic Result\n- **Input:** `{clean}`\n- **Simplified:** `{simplified}`"
            except Exception:
                pass

    # 5. Inline arithmetic expression inside a question, e.g. "what is 125 * 48?"
    arith = re.search(r"(?:what is|calculate|kitna hoga|value of)\s+([\d\s\+\-\*/\^\(\)\.]+)", lower)
    if arith:
        candidate = arith.group(1).strip().replace("^", "**")
        try:
            val = sp.sympify(candidate).evalf()
            return f"### Calculation Result\n- `{arith.group(1).strip()}` = **{val}**"
        except Exception:
            pass

    return None


def _find_knowledge_hits(query: str, limit: int = 3) -> List[Dict[str, Any]]:
    kws = set(_extract_keywords(query))
    if not kws:
        return []
    scored: List[Tuple[int, Dict[str, Any]]] = []
    for entry in CURATED_KNOWLEDGE_SEED:
        haystack = " ".join(
            [
                entry["name"],
                entry["domain"],
                entry["summary"],
                " ".join(entry.get("tags", [])),
            ]
        ).lower()
        score = sum(1 for kw in kws if kw in haystack)
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]


def _find_component_hits(query: str, limit: int = 4) -> List[Dict[str, Any]]:
    kws = set(_extract_keywords(query))
    if not kws:
        return []
    scored: List[Tuple[int, Dict[str, Any]]] = []
    for comp in CURATED_COMPONENTS_SEED:
        haystack = " ".join(
            [
                comp["category"],
                comp["name"],
                comp["manufacturer"],
                comp["part_number"],
                comp["package"],
            ]
        ).lower()
        score = sum(1 for kw in kws if kw in haystack)
        if score > 0:
            scored.append((score, comp))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]


_PLAYBOOKS: List[Tuple[set[str], str, List[str], List[str], List[str]]] = [
    (
        {"esp32", "stm32", "arduino", "rp2040", "nrf", "mcu", "microcontroller", "firmware", "boot", "flash", "uart", "i2c", "spi", "gpio"},
        "Embedded MCU, Bus & Firmware Engineering",
        [
            "**Power & Brownout Check:** Ensure a stable 3.3 V rail capable of peak RF/inrush current (ESP32 needs >= 500 mA peak with a 10 uF + 100 nF decoupling pair close to VDD).",
            "**I2C / SPI / UART Diagnostics:** Verify common GND, 4.7 kOhm pull-up resistors on I2C SDA/SCL, matching baud rates, and 3.3 V logic levels (never feed 5 V directly to 3.3 V GPIOs).",
            "**Pin Strapping & Boot Modes:** On ESP32/STM32, check boot strapping pins (GPIO0/GPIO2/BOOT0) aren't pulled into flash/download mode by external loads.",
            "**Firmware Reliability:** Enable hardware Watchdog Timer (WDT), avoid blocking `delay()` inside ISRs, and use DMA or non-blocking ring buffers for serial/sensor streams.",
        ],
        [
            "MCU/SoC family (ESP32-S3 for Wi-Fi/BLE+AI, STM32F4/G4 for real-time control, nRF52840/nRF54 for ultra-low-power BLE)",
            "Logic analyzer / USB-UART adapter + ESD protection (USBLC6-2SC6) on external ports",
        ],
        [
            "Brownout resets during Wi-Fi/BLE TX spikes",
            "Missing level shifters between 5 V peripherals and 3.3 V MCUs",
        ],
    ),
    (
        {"battery", "lipo", "li-ion", "bms", "charger", "tp4056", "solar", "power", "buck", "boost", "ldo", "voltage", "current", "mosfet", "heat", "heating", "garam"},
        "Power Electronics, Battery & Thermal Design",
        [
            "**Power Architecture:** Use a switching Buck/Boost converter (85–95% efficiency) for high current drops instead of an LDO, reserving LDOs for low-noise analog/RF rails.",
            "**Li-Ion / LiPo Safety (Mandatory):** Include a dedicated charger IC + protection (OVP at 4.20 V, UVP ~2.8–3.0 V, OCP, and an NTC thermistor for thermal cutoff).",
            "**Decoupling & Layout:** Place 100 nF ceramic + 10–22 uF bulk caps directly at converter VIN/VOUT pins and keep high-$dI/dt$ switching loops tiny.",
            "**Fixing Overheating MOSFETs/Regulators:** Check $R_{DS(on)}$ at your actual gate drive voltage (use logic-level MOSFETs for 3.3 V GPIO), add flyback diodes for inductive loads, and widen copper pour / thermal vias.",
        ],
        [
            "Buck/Boost PMIC or discrete MOSFET driver + Schottky flyback diode (e.g. 1N5819W)",
            "1-cell or multi-cell BMS protection + fuel gauge + NTC thermistor",
        ],
        [
            "Thermal runaway or LiPo swelling without NTC & OVP protection",
            "Excessive ripple (>100 mV) causing MCU resets",
        ],
    ),
    (
        {"pcb", "kicad", "gerber", "trace", "schematic", "board", "emi", "noise", "ground", "antenna", "rf", "ble", "wifi", "lora"},
        "PCB Layout, Signal Integrity & RF Design",
        [
            "**Stackup & Grounding:** Prefer a 4-layer stackup (Signal / Solid GND / Power / Signal) for high-speed or RF boards; avoid splitting ground planes under signal traces.",
            "**Trace Sizing:** Size power traces for actual peak current and acceptable temperature rise (typically 10–20°C rise per IPC-2152) and use copper pours for motor/battery paths.",
            "**RF & Antenna Keep-Out:** Keep copper pours, ground planes, and metal enclosures strictly outside the PCB/chip antenna keep-out zone and match the 50-ohm feedline.",
            "**Pre-Fab Checks:** Run ERC (Electrical Rules Check) and DRC (Design Rules Check) before exporting Gerbers, drill files, BOM, and Pick-and-Place CPL.",
        ],
        [
            "100 nF X7R 0603 decoupling capacitor per VDD pin + 10 uF bulk capacitor per rail",
            "TVS/ESD diodes on USB, buttons, and external sensor connectors",
        ],
        [
            "RF range collapse from ground pour under antenna",
            "Ground bounce from shared high-current motor and analog sensor return paths",
        ],
    ),
    (
        {"drone", "motor", "bldc", "esc", "servo", "stepper", "robot", "robotics", "lidar", "tof", "imu", "pid", "wheel", "arm", "gripper", "actuator"},
        "Robotics, Actuators, Control & Drone Systems",
        [
            "**Power Isolation:** Separate high-current motor/ESC supply noise from logic/IMU rails using LC filtering or independent buck converters with star-point grounding.",
            "**Control Loop & Sensing:** Fuse accelerometer + gyro via Madgwick/Kalman filtering, run PID loops at deterministic intervals (e.g. 250–1000 Hz), and add anti-windup limits.",
            "**Thrust / Torque Margin:** Target >= 2:1 thrust-to-weight ratio for multirotors and >= 1.5–2.0× torque safety factor for robotic joints/grippers.",
            "**Field Bus Selection:** Use CAN-FD or RS-485 for multi-joint robotics where motor EMI would corrupt single-ended UART/I2C.",
        ],
        [
            "BLDC motors + FOC/BLHeli ESCs (or TMC2209/DRV8825 for steppers)",
            "6-axis IMU + Optical ToF / LiDAR + rotary encoders for closed-loop control",
        ],
        [
            "Servo/motor brownouts pulling down MCU voltage during stall/startup",
            "Mechanical vibration aliasing IMU readings without soft-mounting",
        ],
    ),
    (
        {"cad", "3d", "enclosure", "case", "print", "pla", "petg", "abs", "cnc", "aluminum", "tolerance", "bracket", "box", "mechanical", "stress", "drop"},
        "Mechanical CAD, Enclosure & Manufacturing (DFM)",
        [
            "**Wall Thickness & Tolerances:** For FDM 3D printing use >= 2.0–2.4 mm walls and 0.2–0.3 mm mating clearance; for CNC aluminum target >= 1.5 mm walls and internal corner fillets.",
            "**Fasteners & Assembly:** Prefer brass heat-set inserts (M2/M3) in 3D-printed plastics instead of threading directly into PLA/PETG, and include PCB standoffs + cable strain relief.",
            "**Material Selection:** Use PETG/ASA for heat/outdoor durability, Nylon/CF-Nylon for high-strength brackets, and Aluminum 6061-T6 for structural/heat-sinking frames.",
            "**Serviceability & Sealing:** Leave >= 1.5 mm clearance around connectors/buttons and design an O-ring groove if IP65/IP67 ingress protection is needed.",
        ],
        [
            "M2.5/M3 brass heat-set inserts + stainless socket head cap screws",
            "Silicone O-ring gasket + thermal pads where power ICs touch metal housing",
        ],
        [
            "PLA warping/softening above 50–55°C near power electronics",
            "Tolerance interference preventing PCB or battery fitment",
        ],
    ),
    (
        {"python", "fastapi", "react", "typescript", "javascript", "html", "css", "sql", "sqlite", "postgres", "api", "bug", "error", "code", "docker", "git", "server", "website", "app"},
        "Software, API, Frontend & Debugging Engineering",
        [
            "**Isolate the Layer:** Check the exact failing layer first — browser DevTools Console/Network (4xx/5xx/CORS) -> Backend request logs/traceback -> Database schema & query.",
            "**Reproduce Deterministically:** Write a minimal test case or `curl` / pytest reproduction with exact input payload and status code before patching.",
            "**Guard Boundaries:** Validate inputs at API boundaries (Pydantic/TypeScript types), handle async errors/timeouts explicitly, and avoid silent `except: pass` blocks.",
            "**Verify End-to-End:** Run unit/integration tests and typecheck (`tsc --noEmit` / `pytest`) after every fix.",
        ],
        [
            "FastAPI + Pydantic v2 + SQLAlchemy 2.x + pytest",
            "React + TypeScript + strict API error typing",
        ],
        [
            "CORS / port mismatch or stale environment cache after config changes",
            "Missing DB migrations or unhandled null/empty states",
        ],
    ),
]


def _build_memory_extract_json(prompt: str) -> str:
    sentences = [s.strip() for s in re.split(r"[\n\.]+", prompt) if len(s.strip()) >= 8]
    items: List[Dict[str, Any]] = []
    for idx, sent in enumerate(sentences[:3], start=1):
        lower = sent.lower()
        mtype = "discussion_insight"
        if any(k in lower for k in ("decided", "use ", "selected", "choose")):
            mtype = "design_decision"
        elif any(k in lower for k in ("must", "need", "require", "target", "voltage", "force")):
            mtype = "requirement"
        elif any(k in lower for k in ("budget", "cost", "$", "price")):
            mtype = "budget_constraint"
        elif any(k in lower for k in ("risk", "limit", "problem", "issue", "fail")):
            mtype = "limitation"
        items.append(
            {
                "memory_type": mtype,
                "title": sent[:72] + ("..." if len(sent) > 72 else ""),
                "content": sent[:500],
                "importance": 4 if idx == 1 else 3,
                "tags": _extract_keywords(sent)[:4] or ["engineering"],
            }
        )
    if not items:
        items.append(
            {
                "memory_type": "discussion_insight",
                "title": "Captured Engineering Note",
                "content": prompt.strip()[:500],
                "importance": 3,
                "tags": ["engineering"],
            }
        )
    return json.dumps(items, indent=2)


def _build_12_stage_json(prompt: str) -> str:
    concept = prompt.split("CONCEPT:", 1)[-1].split("Return a valid JSON", 1)[0].strip() or prompt.strip()
    kws = _extract_keywords(concept)
    domains = ["Embedded Systems & Firmware", "Power Electronics & BMS", "Mechanical CAD & Enclosure"]
    if any(k in kws for k in ("wifi", "ble", "lora", "bluetooth", "iot", "smart", "wireless")):
        domains.append("Wireless RF & Connectivity")
    if any(k in kws for k in ("motor", "drone", "robot", "servo", "arm")):
        domains.append("Robotics, Actuators & Motion Control")
    if any(k in kws for k in ("ai", "vision", "voice", "camera", "sensor")):
        domains.append("Sensors & Edge AI Processing")

    payload = {
        "idea_understanding": f"Engineering concept analysis for: {concept[:300]}",
        "problem_definition": (
            f"Architect a reliable, manufacturable hardware/software system for '{concept[:160]}' "
            "balancing power budget, mechanical packaging, sensing/actuation accuracy, and BOM cost."
        ),
        "main_objectives": [
            "Define core functional specs, power budget, and target operating environment.",
            "Select proven MCU/SoC, sensor/actuator, and power-management subsystems.",
            "Validate mechanical fit, thermal margin, and firmware reliability before prototyping.",
        ],
        "functional_requirements": [
            "Stable regulated power delivery with battery/charging protection if portable.",
            "Deterministic sensor acquisition, control loop, and user/companion interface.",
            "Safe fault handling (over-current, thermal, and watchdog recovery).",
        ],
        "technical_requirements": [
            "3.3 V digital logic rail with >= 30% peak current headroom and proper decoupling.",
            "Enclosure wall thickness >= 2.0 mm (prototyping) with >= 0.25 mm assembly clearance.",
            "Clean separation of high-current power traces from sensitive analog/RF signals.",
        ],
        "required_engineering_domains": domains,
        "possible_technologies": [
            "ESP32-S3 / STM32 / RP2040 MCU architecture",
            "Buck/Boost DC-DC regulation + Li-Ion BMS",
            "Parametric 3D CAD + 2/4-layer KiCad PCB",
        ],
        "preliminary_component_categories": [
            "Main Compute MCU/SoC",
            "Power Management & Battery Protection",
            "Primary Sensors / Actuators",
            "Connectivity & External I/O Connectors",
            "Protective Enclosure & Thermal Hardware",
        ],
        "feasibility_assessment": (
            "Feasible with off-the-shelf prototyping modules first, followed by a custom 2-to-4 layer PCB "
            "and 3D-printed enclosure before committing to tooling."
        ),
        "risks_and_limitations": [
            "Power spikes or thermal buildup under sustained peak load.",
            "Electrical noise/EMI between switching power or motors and sensors/RF.",
            "Incomplete operating-environment or target-runtime constraints.",
        ],
        "estimated_complexity": "Medium — Achievable in iterative breadboard -> custom PCB -> enclosure stages.",
        "proposed_development_stages": [
            "Stage 1: Lock requirements, power budget, and block diagram.",
            "Stage 2: Breadboard / dev-kit proof of concept + core firmware.",
            "Stage 3: Schematic capture, PCB layout, and parametric 3D enclosure.",
            "Stage 4: Bench validation, thermal/stress testing, and DFM refinement.",
        ],
        "follow_up_questions": [
            "What is your target power source (USB-C wall power, LiPo battery runtime, or 12V/24V)?",
            "What are the physical size limits and target unit cost?",
            "Does it need wireless connectivity (Wi-Fi, BLE, LoRa) or offline operation?",
        ],
        "summary_markdown": "",
    }
    return f"```json\n{json.dumps(payload, indent=2)}\n```"


def _build_gadget_engine_json(prompt: str) -> str:
    idea = prompt[:280].strip()
    payload = {
        "gadget_summary": f"BARBARIK J.A.R.V.I.S. system architecture for: {idea}",
        "architecture_blocks": [
            {"block": "Power & Protection", "role": "Input power regulation, protection, and clean 3.3V/5V rails"},
            {"block": "Compute & Control", "role": "Main MCU/SoC running real-time firmware and communications"},
            {"block": "Sensing & Actuation", "role": "Domain-specific sensors, drivers, and output stage"},
            {"block": "Enclosure & Thermal", "role": "Protective housing, mounting bosses, and heat dissipation"},
        ],
        "subsystems": [
            {"name": "Power", "notes": "Include reverse-polarity, ESD, and bulk decoupling."},
            {"name": "Electronics", "notes": "Keep I2C/SPI lines short with pull-ups and level matching."},
            {"name": "Mechanical", "notes": "2.4 mm walls with 0.25 mm tolerances for rapid 3D printing."},
        ],
        "recommended_components": [
            {"category": "MCU", "suggestion": "ESP32-S3 or STM32G4 depending on wireless vs real-time needs"},
            {"category": "Power", "suggestion": "High-efficiency synchronous buck + 100 nF/10 uF ceramic decoupling"},
        ],
        "key_risks": [
            "Peak current brownout if supply wiring or decoupling is undersized.",
            "Thermal concentration if power components lack copper area or airflow.",
        ],
        "next_steps": [
            "Confirm target voltage, runtime, and enclosure dimensions.",
            "Generate a starter schematic in Electronics Studio and enclosure in 3D Design Studio.",
        ],
    }
    return f"```json\n{json.dumps(payload, indent=2)}\n```"


def _build_cad_json(prompt: str) -> str:
    lower = prompt.lower()
    is_cyl = any(k in lower for k in ("ring", "cylinder", "tube", "wheel", "gear", "round", "drone", "motor"))
    payload = {
        "name": "JARVIS Parametric Assembly",
        "parts": [
            {
                "id": "base_housing",
                "name": "Primary Enclosure Base",
                "component_type": "cylinder" if is_cyl else "enclosure",
                "parent_id": None,
                "layer": "enclosure",
                "visible": True,
                "transform": {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
                "params": {
                    "length": 90,
                    "width": 60,
                    "height": 28,
                    "thickness": 2.4,
                    "diameter": 65,
                    "wall_thickness": 2.4,
                    "teeth": 16,
                    "bore_diameter": 8,
                    "mounting_points": 4,
                },
                "tolerance_mm": 0.25,
                "material_id": "petg",
                "color": "#1e293b",
                "joint": {"type": "fixed", "axis": "y", "min_limit": 0, "max_limit": 0, "current_value": 0},
            },
            {
                "id": "main_pcb",
                "name": "Controller PCB Carrier",
                "component_type": "pcb_board",
                "parent_id": "base_housing",
                "layer": "electronics",
                "visible": True,
                "transform": {"position": [0, 6, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
                "params": {
                    "length": 78,
                    "width": 48,
                    "height": 1.6,
                    "thickness": 1.6,
                    "diameter": 48,
                    "wall_thickness": 1.6,
                    "teeth": 0,
                    "bore_diameter": 3.2,
                    "mounting_points": 4,
                },
                "tolerance_mm": 0.15,
                "material_id": "fr4",
                "color": "#065f46",
                "joint": {"type": "fixed", "axis": "y", "min_limit": 0, "max_limit": 0, "current_value": 0},
            },
            {
                "id": "top_lid",
                "name": "Protective Top Cover",
                "component_type": "plate",
                "parent_id": "base_housing",
                "layer": "enclosure",
                "visible": True,
                "transform": {"position": [0, 28, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
                "params": {
                    "length": 90,
                    "width": 60,
                    "height": 3.0,
                    "thickness": 3.0,
                    "diameter": 65,
                    "wall_thickness": 2.4,
                    "teeth": 0,
                    "bore_diameter": 3.2,
                    "mounting_points": 4,
                },
                "tolerance_mm": 0.25,
                "material_id": "petg",
                "color": "#f59e0b",
                "joint": {"type": "slider", "axis": "y", "min_limit": 0, "max_limit": 35, "current_value": 0},
            },
        ],
    }
    return f"```json\n{json.dumps(payload, indent=2)}\n```"


def _build_electronics_json(prompt: str) -> str:
    payload = {
        "name": "JARVIS Reference Control Circuit",
        "architecture_summary": f"Preliminary schematic architecture generated for: {prompt[:200]}",
        "schematic": {
            "nodes": [
                {
                    "id": "u1",
                    "refdes": "U1",
                    "name": "3.3V Regulated MCU",
                    "category": "microcontroller",
                    "symbol_type": "ic",
                    "value": "3.3V Logic SoC",
                    "package": "QFN-48",
                    "footprint": "Package_DFN_QFN:QFN-48-1EP_6x6mm",
                    "x": 260,
                    "y": 160,
                    "pins": [
                        {"pin": "1", "name": "VDD", "type": "power_in", "voltage": "3.3V"},
                        {"pin": "2", "name": "GND", "type": "power_in", "voltage": "0V"},
                        {"pin": "3", "name": "GPIO_OUT", "type": "output", "voltage": "3.3V"},
                    ],
                },
                {
                    "id": "c1",
                    "refdes": "C1",
                    "name": "Decoupling Capacitor",
                    "category": "capacitor",
                    "symbol_type": "capacitor",
                    "value": "100nF 50V X7R",
                    "package": "0603 (1608 Metric)",
                    "footprint": "Capacitor_SMD:C_0603_1608Metric",
                    "x": 110,
                    "y": 160,
                    "pins": [
                        {"pin": "1", "name": "A", "type": "passive", "voltage": "3.3V"},
                        {"pin": "2", "name": "B", "type": "passive", "voltage": "0V"},
                    ],
                },
                {
                    "id": "r1",
                    "refdes": "R1",
                    "name": "Current-Limit / Pull-Up Resistor",
                    "category": "resistor",
                    "symbol_type": "resistor",
                    "value": "10kOhm 1%",
                    "package": "0603 (1608 Metric)",
                    "footprint": "Resistor_SMD:R_0603_1608Metric",
                    "x": 420,
                    "y": 160,
                    "pins": [
                        {"pin": "1", "name": "A", "type": "passive", "voltage": "3.3V"},
                        {"pin": "2", "name": "B", "type": "passive", "voltage": "3.3V"},
                    ],
                },
            ],
            "wires": [
                {
                    "id": "w1",
                    "from_node": "c1",
                    "from_pin": "1",
                    "to_node": "u1",
                    "to_pin": "1",
                    "net_name": "VCC_3V3",
                    "signal_type": "power",
                    "voltage_v": 3.3,
                },
                {
                    "id": "w2",
                    "from_node": "c1",
                    "from_pin": "2",
                    "to_node": "u1",
                    "to_pin": "2",
                    "net_name": "GND",
                    "signal_type": "ground",
                    "voltage_v": 0.0,
                },
                {
                    "id": "w3",
                    "from_node": "u1",
                    "from_pin": "3",
                    "to_node": "r1",
                    "to_pin": "1",
                    "net_name": "SIG_CTRL",
                    "signal_type": "digital",
                    "voltage_v": 3.3,
                },
            ],
            "notes": "Preliminary reference topology generated by BARBARIK J.A.R.V.I.S. Verify exact pinouts against target component datasheets before PCB fabrication.",
        },
        "connection_explanations": [
            "C1 (100 nF) bridges VCC_3V3 to GND directly adjacent to U1 VDD for high-frequency decoupling.",
            "R1 conditions the GPIO_OUT control net.",
        ],
        "missing_components": [
            "Input voltage regulator / LDO or Buck converter if source > 3.3 V",
            "Bulk 10 uF capacitor and ESD protection on external connectors",
        ],
        "compatibility_warnings": [
            "Ensure external sensors/actuators share a common GND and match 3.3 V logic levels."
        ],
        "safer_alternatives": [
            "Add TVS diodes on external I/O and a resettable PTC fuse on the power input."
        ],
    }
    return f"```json\n{json.dumps(payload, indent=2)}\n```"


class JarvisProvider(AIProvider):
    """Built-in local J.A.R.V.I.S. engineering & problem-solving assistant (no external API key required)."""

    provider_name = "jarvis"

    def __init__(self, model: str = "") -> None:
        self._model = model.strip() or "barbarik-jarvis-v1"

    def is_configured(self) -> bool:
        return True

    def default_model(self) -> str:
        return self._model

    def setup_hint(self) -> str:
        return "Built-in BARBARIK J.A.R.V.I.S. local engineering engine is active (no external API key required)."

    def _compose_response(self, request: AIRequest) -> str:
        sys_prompt = request.system_prompt or ""
        sys_lower = sys_prompt.lower()
        user_prompt = request.prompt.strip()
        hinglish = _is_hinglish(user_prompt)

        # 1. Structured JSON contracts for internal BARBARIK modules
        if "memory curator" in sys_lower and "json array" in sys_lower:
            return _build_memory_extract_json(user_prompt)
        if "12-stage" in user_prompt.lower() and '"idea_understanding"' in user_prompt:
            return _build_12_stage_json(user_prompt)
        if "parametric 3d cad architect" in sys_lower:
            return _build_cad_json(user_prompt)
        if "electronics & circuit architect" in sys_lower:
            return _build_electronics_json(user_prompt)
        if "universal gadget engineering engine" in sys_lower or '"gadget_summary"' in user_prompt:
            return _build_gadget_engine_json(user_prompt)

        # 2. Check math / symbolic / formula solver
        math_result = _try_solve_math_or_formula(user_prompt)
        if math_result:
            intro = (
                "J.A.R.V.I.S. online. Maine aapke liye exact calculation solve kar diya hai:\n\n"
                if hinglish
                else "J.A.R.V.I.S. online. Here is the exact calculation:\n\n"
            )
            return intro + math_result

        # 3. Greeting / capability check
        cleaned_lower = re.sub(r"[^a-z0-9\s]", "", user_prompt.lower()).strip()
        if cleaned_lower in {
            "hi",
            "hello",
            "hey",
            "jarvis",
            "jarvice",
            "hi jarvis",
            "hello jarvis",
            "who are you",
            "kaun ho",
            "kya hal hai",
            "kaise ho",
        } or any(p in cleaned_lower for p in ("kya kar sakte", "what can you do", "help me")):
            if hinglish:
                return (
                    "**J.A.R.V.I.S. Systems Online.** Main **BARBARIK AI** ka built-in engineering & problem-solving assistant hoon.\n\n"
                    "Aap mujhse bina kisi API key ke turant pooch sakte hain:\n"
                    "- **Hardware & Gadget Design:** Smart devices, drones, robotics, IoT, BMS/battery, sensors, aur 12-stage architecture.\n"
                    "- **Electronics & Calculations:** Ohm's law, LED resistor, battery runtime, buck/boost, PCB layout, aur equation solving (`solve x^2 - 5*x + 6 = 0`).\n"
                    "- **Debugging & Code:** ESP32/STM32/Arduino firmware, Python/FastAPI/React errors, aur step-by-step troubleshooting.\n"
                    "- **CAD & Manufacturing:** 3D printing tolerances, materials (PETG/ABS/Aluminum), aur DFM advice.\n\n"
                    "Bataiye, aaj kaun sa problem solve karna hai ya kaun sa gadget banana hai?"
                )
            return (
                "**J.A.R.V.I.S. Systems Online.** I am BARBARIK AI's built-in engineering and problem-solving engine.\n\n"
                "Ask me directly—no external API key required—for:\n"
                "- **System Architecture & Gadget Design:** Robotics, IoT, wearables, drones, power systems, and 12-stage breakdowns.\n"
                "- **Live Calculations & Math:** Ohm's law, LED resistors, battery runtime, or symbolic equations (`solve x^2 - 5*x + 6 = 0`).\n"
                "- **Hardware & Software Debugging:** ESP32/STM32/PCB issues, Python/FastAPI/React fixes, and root-cause checklists.\n"
                "- **CAD & Manufacturing:** Enclosure wall thickness, tolerances, materials, and DFM guidance.\n\n"
                "What problem are we solving right now?"
            )

        # 4. Context + Action + Domain Playbooks + Knowledge Retrieval
        action = _detect_action(sys_prompt)
        expertise = _detect_expertise(sys_prompt)
        project_ctx = _extract_project_context(sys_prompt)
        kws = set(_extract_keywords(user_prompt))

        matched_playbooks = [pb for pb in _PLAYBOOKS if kws.intersection(pb[0])]
        kb_hits = _find_knowledge_hits(user_prompt, limit=3)
        comp_hits = _find_component_hits(user_prompt, limit=3)

        lines: List[str] = []
        if hinglish:
            lines.append(f"### J.A.R.V.I.S. Solution Briefing ({expertise.title()} Mode)")
            lines.append(f"**Aapka Sawal / Problem:** {user_prompt}\n")
        else:
            lines.append(f"### J.A.R.V.I.S. Engineering Briefing ({expertise.title()} Mode)")
            lines.append(f"**Query:** {user_prompt}\n")

        if project_ctx and "no project selected" not in project_ctx.lower():
            lines.append("#### Active Project Context")
            lines.append(f"> {project_ctx.splitlines()[0][:240]}\n")

        # Handle action-specific focus
        if action in {"GENERATE PROJECT PLAN", "SUMMARIZE PROJECT"}:
            lines.append("#### Execution Plan & Milestones")
            lines.append("1. **Phase 1 — Requirements & Power Budget:** Lock supply voltage, peak current, physical envelope, and operating conditions.")
            lines.append("2. **Phase 2 — Bench Prototype:** Wire dev-board + sensors/actuators, verify buses (`I2C`/`SPI`/`UART`) and firmware logic.")
            lines.append("3. **Phase 3 — Custom PCB & 3D Enclosure:** Capture schematic with decoupling/protection, run DRC, and print CAD enclosure (`0.25 mm` clearance).")
            lines.append("4. **Phase 4 — Bench Validation:** Measure rail ripple, thermal rise under peak load, and mechanical fit before batch build.\n")

        if matched_playbooks:
            for _, title, steps, parts, risks in matched_playbooks[:2]:
                lines.append(f"#### {title}")
                for s in steps:
                    lines.append(f"- {s}")
                if action in {"SUGGEST COMPONENTS", "COMPARE ALTERNATIVES", "CHAT", "REVIEW MY DESIGN"}:
                    lines.append("\n**Recommended Stack / Components:**")
                    for p in parts:
                        lines.append(f"- {p}")
                if action in {"IDENTIFY TECHNICAL RISKS", "REVIEW MY DESIGN", "CHAT"}:
                    lines.append("\n**Critical Risks to Check:**")
                    for r in risks:
                        lines.append(f"- {r}")
                lines.append("")
        else:
            # General / Novel Invention / Problem-Solving structure
            lines.append(
                "#### Step-by-Step Engineering Approach"
                if not hinglish
                else "#### Step-by-Step Solution Plan"
            )
            lines.append(
                "- **1. Define Core Inputs & Outputs:** Clearly separate what inputs/sensors trigger the system, what decision/processing runs in the middle, and what output/actuator responds."
            )
            lines.append(
                "- **2. Choose the Simplest Reliable Architecture:** Start with a modular block diagram (Power -> Controller/Logic -> Interface/Actuator -> Enclosure/UI) so each piece can be tested independently."
            )
            lines.append(
                "- **3. Validate Bottlenecks Early:** Check the hardest constraint first—power/battery life, heat, speed/latency, mechanical strength, or software edge cases."
            )
            lines.append(
                "- **4. Quick Next Action:** Share exact numbers (voltage, size, budget, error log, or target goal) and I can calculate exact component values, equations, or implementation steps.\n"
            )

        if kb_hits:
            lines.append("#### Relevant Engineering References (BARBARIK Knowledge Base)")
            for kb in kb_hits:
                lines.append(f"- **{kb['name']}** (`{kb['domain']}`): {kb['summary']} *(Ref: {kb['source_reference']})*")
            lines.append("")

        if comp_hits:
            lines.append("#### Matching Reference Parts (Electronics Library)")
            for comp in comp_hits:
                lines.append(
                    f"- **{comp['name']}** (`{comp['part_number']}`, {comp['manufacturer']}, `{comp['package']}`)"
                )
            lines.append("")

        if action == "FIND MISSING REQUIREMENTS" or not matched_playbooks:
            lines.append("#### Key Questions to Sharpen This Solution")
            lines.append("- What exact power source / budget / size constraints apply?")
            lines.append("- Are there specific sensors, interfaces, or software tools you already have?")

        return "\n".join(lines).strip()

    async def generate(self, request: AIRequest) -> AIResponse:
        content = self._compose_response(request)
        return AIResponse(
            provider=self.provider_name,
            model=self._model,
            content=content,
            usage={"mode": "local_jarvis", "external_api_calls": 0},
        )

    async def stream(self, request: AIRequest) -> AsyncIterator[AIStreamChunk]:
        content = self._compose_response(request)
        # Stream smoothly in natural multi-word chunks for responsive UI feedback
        words = content.split(" ")
        chunk_size = 6
        for i in range(0, len(words), chunk_size):
            piece = " ".join(words[i : i + chunk_size])
            if i + chunk_size < len(words):
                piece += " "
            yield AIStreamChunk(
                delta=piece,
                done=False,
                provider=self.provider_name,
                model=self._model,
            )
            await asyncio.sleep(0.01)

        yield AIStreamChunk(
            delta="",
            done=True,
            provider=self.provider_name,
            model=self._model,
            usage={"mode": "local_jarvis", "external_api_calls": 0},
        )
