import base64
import json
import os
from typing import Any, Dict, List

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


def _register_headers(client: TestClient, email: str = "engine@barbarik.ai") -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Universal Architect",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _patch_httpx(monkeypatch: pytest.MonkeyPatch, handler) -> list:
    captured: list = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            self.timeout = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers: dict | None = None, json: dict | None = None):
            captured.append({"url": url, "headers": headers or {}, "json": json or {}})
            return handler(url, headers or {}, json or {})

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    return captured


ARCHETYPE_BLUEPRINTS: Dict[str, Dict[str, Any]] = {
    "wearable": {
        "title": "PulseHalo Biometric Smart Ring",
        "idea_understanding": {
            "purpose": "Continuous PPG/SpO2 and skin-temperature tracking on finger.",
            "problem_solved": "Unobtrusive sleep and recovery sensing without wrist bulk.",
            "target_users": "Athletes and general wellness users",
            "operating_environment": "Skin contact, shower/swim (IP68)",
            "main_functions": ["Optical PPG sampling", "BLE 5.3 sync", "Inductive charging"],
            "size_weight": "Not specified by user",
            "power": "Not specified by user",
            "connectivity": "BLE 5.3",
            "performance": "25 Hz PPG",
            "budget": "Not specified by user",
            "safety": "Skin-biocompatible enclosure, IEC 62133 micro-cell protection",
            "portability": "Finger-worn",
            "expected_lifetime": "2-3 years",
            "manufacturing_constraints": "Potting resin over curved flex-rigid PCB",
            "custom_requirements": {},
            "missing_information_questions": ["What target ring size range and battery runtime are required?"],
        },
        "detected_domains": [
            {"domain": "electronics", "relevance": "primary", "rationale": "Curved flex-rigid PCB and AFE"},
            {"domain": "embedded_systems", "relevance": "primary", "rationale": "Ultra-low-power BLE MCU"},
            {"domain": "wireless_communication", "relevance": "primary", "rationale": "BLE 5.3 phone sync"},
            {"domain": "power_systems", "relevance": "primary", "rationale": "Micro LiPo BMS and Qi coil"},
            {"domain": "materials_engineering", "relevance": "secondary", "rationale": "Titanium + biocompatible epoxy"},
        ],
        "feasibility": {
            "technical_feasibility": "High with off-the-shelf optical AFE and BLE SoC",
            "estimated_complexity": "High — mechanical miniaturization & potting",
            "available_technologies": ["BLE 5.3 SoC", "Integrated PPG AFE"],
            "technical_limitations": ["Tiny antenna ground-plane constraints"],
            "major_engineering_risks": ["RF detuning near finger tissue"],
            "safety_concerns": ["Thermal rise during inductive charging"],
            "development_difficulty": "High",
            "required_expertise": ["RF antenna design", "Flex-rigid PCB", "Low-power firmware"],
            "prototype_possibilities": ["Wrist dev-board benchtop prototype before flex miniaturization"],
            "alternative_approaches": ["Wrist strap form factor for easier antenna tuning"],
            "verification_status": "preliminary_ai_estimate_not_physically_tested",
        },
        "engineering_breakdown": {
            "project_overview": "Ultra-compact biometric ring with BLE 5.3 sync.",
            "electronics_architecture": "Curved 4-layer flex-rigid PCB with PPG AFE and nRF-class BLE SoC.",
            "power_architecture": "20 mAh curved LiPo + Qi/NFC wireless charging PMIC.",
            "communication_architecture": "BLE 5.3 GATT telemetry.",
            "safety_considerations": "Skin contact temperature cutoff <= 41 C during charge.",
        },
        "design_alternatives": [
            {
                "name": "Titanium Shell + Potted Inner Ring",
                "summary": "Durable outer shell with RF slot window.",
                "pros": ["High durability"],
                "cons": ["Higher CNC cost"],
                "estimated_complexity": "High",
                "best_when": "Premium consumer positioning",
            }
        ],
        "development_roadmap": [
            {
                "id": "stage_1",
                "stage": "EVT-0",
                "title": "Benchtop PPG + BLE Power Profile",
                "deliverables": ["AFE eval board integration", "Sleep current measurement"],
                "domains": ["electronics", "embedded_systems"],
                "verification_gate": "Benchtop current draw characterization",
                "status": "pending",
            }
        ],
        "preliminary_component_categories": [
            {"name": "Ultra-Low-Power BLE SoC", "subsystem": "compute_wireless", "notes": "BLE 5.3"}
        ],
    },
    "robot": {
        "title": "AisleScout Autonomous Inventory Rover",
        "idea_understanding": {
            "purpose": "Autonomous indoor mobile robot scanning warehouse shelves.",
            "problem_solved": "Manual nighttime barcode/shelf inventory audits.",
            "target_users": "Warehouse operations teams",
            "operating_environment": "Indoor concrete warehouse floors",
            "main_functions": ["SLAM navigation", "Obstacle avoidance", "Shelf camera scan"],
            "size_weight": "450x450 mm footprint",
            "power": "24V LiFePO4 battery pack",
            "connectivity": "Wi-Fi 6",
            "performance": "1.2 m/s max cruise",
            "budget": "Not specified by user",
            "safety": "Emergency stop + Class 1 ToF/LiDAR obstacle halt",
            "portability": "Wheeled mobile platform",
            "expected_lifetime": "5 years",
            "manufacturing_constraints": "Sheet metal chassis + CNC motor mounts",
            "custom_requirements": {},
            "missing_information_questions": ["What aisle width and target runtime per shift are needed?"],
        },
        "detected_domains": [
            {"domain": "robotics", "relevance": "primary", "rationale": "Differential drive kinematics & SLAM"},
            {"domain": "control_systems", "relevance": "primary", "rationale": "Closed-loop wheel velocity PID"},
            {"domain": "artificial_intelligence", "relevance": "primary", "rationale": "Edge vision shelf OCR/detection"},
            {"domain": "mechanical_engineering", "relevance": "primary", "rationale": "Drivetrain & mast frame"},
            {"domain": "power_systems", "relevance": "secondary", "rationale": "24V BMS & motor bus protection"},
        ],
        "feasibility": {
            "technical_feasibility": "Feasible using ROS 2 nav stack and FOC BLDC hub motors",
            "estimated_complexity": "High — multi-sensor fusion & safety interlocks",
            "available_technologies": ["ROS 2 Nav2", "2D LiDAR + depth camera", "CAN-FD motor drives"],
            "technical_limitations": ["Reflective aisle surfaces"],
            "major_engineering_risks": ["Wheel slip odometry drift"],
            "safety_concerns": ["Collision energy at 1.2 m/s"],
            "development_difficulty": "High",
            "required_expertise": ["Robotics SLAM", "Motor control", "Edge AI"],
            "prototype_possibilities": ["Aluminum extrusion testbed chassis"],
            "alternative_approaches": ["Fiducial-guided AGV instead of full SLAM"],
            "verification_status": "preliminary_ai_estimate_not_physically_tested",
        },
        "engineering_breakdown": {
            "project_overview": "Autonomous 24V differential-drive inventory rover.",
            "mechanical_architecture": "Aluminum 2020/sheet chassis with suspension casters and sensor mast.",
            "ai_architecture": "Edge NPU running quantized shelf-label detection.",
            "software_architecture": "ROS 2 navigation + real-time MCU safety supervisor.",
            "power_architecture": "24V LiFePO4 pack with docking charge contacts.",
            "safety_considerations": "Hardware E-stop relay cutting motor bus independently of Linux host.",
        },
        "design_alternatives": [],
        "development_roadmap": [
            {
                "id": "stage_1",
                "stage": "Stage 1",
                "title": "Drive Base & CAN-FD Motor Control",
                "deliverables": ["Closed-loop wheel velocity control", "E-stop circuit"],
                "domains": ["robotics", "control_systems"],
                "verification_gate": "Bench dynamometer & E-stop latency test",
                "status": "pending",
            }
        ],
        "preliminary_component_categories": [
            {"name": "24V BLDC Hub Motor + Encoder", "subsystem": "actuation", "notes": "Differential drive"}
        ],
    },
    "drone": {
        "title": "AeroPocket 4K Folding Flying Camera",
        "idea_understanding": {
            "purpose": "Sub-250g folding quadcopter with 3-axis stabilized 4K camera.",
            "problem_solved": "Portable aerial cinematography without heavy gimbal rigs.",
            "target_users": "Travelers and creators",
            "operating_environment": "Outdoor light wind",
            "main_functions": ["Stabilized flight", "4K video capture", "Low-latency digital video downlink"],
            "size_weight": "<249 g takeoff weight",
            "power": "2S/3S high-discharge LiPo",
            "connectivity": "2.4/5.8 GHz digital RF link",
            "performance": "20-25 min hover target",
            "budget": "Not specified by user",
            "safety": "Propeller guards, geo-fencing & return-to-home",
            "portability": "Foldable palm-size",
            "expected_lifetime": "3 years",
            "manufacturing_constraints": "PA12-CF folding arms",
            "custom_requirements": {},
            "missing_information_questions": ["What minimum video downlink range and wind-resistance rating are needed?"],
        },
        "detected_domains": [
            {"domain": "robotics", "relevance": "primary", "rationale": "Quadrotor flight dynamics"},
            {"domain": "optics", "relevance": "primary", "rationale": "4K CMOS sensor + stabilized lens"},
            {"domain": "control_systems", "relevance": "primary", "rationale": "1 kHz IMU attitude PID"},
            {"domain": "wireless_communication", "relevance": "primary", "rationale": "HD video + RC telemetry"},
            {"domain": "thermal_engineering", "relevance": "secondary", "rationale": "SoC encoder heat in <249g shell"},
        ],
        "feasibility": {
            "technical_feasibility": "Moderately high; tight mass budget (<249g)",
            "estimated_complexity": "High — vibration isolation & RF link",
            "available_technologies": ["4-in-1 BLDC ESC", "EIS+gimbal hybrid"],
            "technical_limitations": ["Battery energy density vs 249g limit"],
            "major_engineering_risks": ["Jello effect from rotor harmonics"],
            "safety_concerns": ["Spinning propellers & LiPo crash fire"],
            "development_difficulty": "High",
            "required_expertise": ["Flight control", "Optics/ISP", "RF video"],
            "prototype_possibilities": ["3D-printed PA12-CF folding frame"],
            "alternative_approaches": ["1-axis mechanical pitch + EIS to save 18g"],
            "verification_status": "preliminary_ai_estimate_not_physically_tested",
        },
        "engineering_breakdown": {
            "project_overview": "Sub-250g foldable 4K aerial camera.",
            "mechanical_architecture": "PA12-CF folding arms with silicone-damped camera mount.",
            "electronics_architecture": "Flight controller MCU + 4-in-1 ESC + camera ISP SoC.",
            "communication_architecture": "Dual-band OFDM video + telemetry.",
            "testing_requirements": "Thrust-stand efficiency & vibration spectrum sweep.",
        },
        "design_alternatives": [],
        "development_roadmap": [],
        "preliminary_component_categories": [],
    },
    "smarthome": {
        "title": "AuraNode Matter Air & Radar Hub",
        "idea_understanding": {
            "purpose": "Wall-powered smart-home air quality (CO2/VOC/PM2.5) and mmWave presence node.",
            "problem_solved": "Eliminates false HVAC/lighting timeouts from PIR-only sensors.",
            "target_users": "Homeowners",
            "operating_environment": "Indoor residential",
            "main_functions": ["Air quality sensing", "mmWave static presence", "Matter over Thread/Wi-Fi"],
            "size_weight": "Compact wall/desk module",
            "power": "USB-C 5V mains adapter",
            "connectivity": "Matter over Thread / Wi-Fi",
            "performance": "Sub-second presence trigger",
            "budget": "Not specified by user",
            "safety": "UL 94 V-0 PC/ABS housing, 60 GHz FCC compliance",
            "portability": "Fixed indoor",
            "expected_lifetime": "7+ years",
            "manufacturing_constraints": "PC/ABS injection molding",
            "custom_requirements": {},
            "missing_information_questions": ["Should the device include a local e-ink/OLED display or stay headless?"],
        },
        "detected_domains": [
            {"domain": "wireless_communication", "relevance": "primary", "rationale": "Matter/Thread/Wi-Fi"},
            {"domain": "electronics", "relevance": "primary", "rationale": "CO2/VOC/PM2.5 + 60 GHz radar"},
            {"domain": "embedded_systems", "relevance": "primary", "rationale": "Matter SDK firmware"},
            {"domain": "manufacturing", "relevance": "secondary", "rationale": "Vented PC/ABS airflow slots"},
        ],
        "feasibility": {
            "technical_feasibility": "High — mature Matter SDK and sensor modules",
            "estimated_complexity": "Medium",
            "available_technologies": ["Thread/Wi-Fi combo SoC", "60 GHz mmWave module"],
            "technical_limitations": ["Self-heating skewing ambient temp/RH readings"],
            "major_engineering_risks": ["Thermal coupling from Wi-Fi SoC to temp sensor"],
            "safety_concerns": ["USB-C power surge protection"],
            "development_difficulty": "Medium",
            "required_expertise": ["Matter embedded firmware", "Enclosure airflow"],
            "prototype_possibilities": ["SLA vented shell + eval boards"],
            "alternative_approaches": ["BLE + bridge instead of Thread"],
            "verification_status": "preliminary_ai_estimate_not_physically_tested",
        },
        "engineering_breakdown": {
            "project_overview": "Mains-powered Matter indoor environmental + radar presence hub.",
            "electronics_architecture": "Isolated thermal island for temp/RH + Matter SoC + 60 GHz radar.",
            "communication_architecture": "Matter over Thread (802.15.4) with BLE commissioning.",
            "safety_considerations": "TVS ESD protection on USB-C and UL 94 V-0 enclosure.",
        },
        "design_alternatives": [],
        "development_roadmap": [],
        "preliminary_component_categories": [],
    },
    "portable": {
        "title": "PocketScope USB-C Mixed-Signal Analyzer",
        "idea_understanding": {
            "purpose": "Pocket-sized 2-channel oscilloscope and logic analyzer with IPS display.",
            "problem_solved": "Field debugging of embedded buses without carrying a bench scope.",
            "target_users": "Field hardware engineers",
            "operating_environment": "Lab & field service",
            "main_functions": ["Analog waveform capture", "I2C/SPI/UART decode", "USB-C PD power"],
            "size_weight": "Pocketable <220g",
            "power": "Internal Li-Ion + USB-C PD",
            "connectivity": "USB-C data export",
            "performance": "100 MS/s sample rate",
            "budget": "Not specified by user",
            "safety": "Input overvoltage clamping & CAT-rated probe boundary",
            "portability": "Handheld",
            "expected_lifetime": "5 years",
            "manufacturing_constraints": "CNC aluminum shell + silicone bumper",
            "custom_requirements": {},
            "missing_information_questions": ["What maximum input voltage rating (+/-30V vs isolated) is required?"],
        },
        "detected_domains": [
            {"domain": "electronics", "relevance": "primary", "rationale": "High-speed ADC analog front-end"},
            {"domain": "electrical_engineering", "relevance": "primary", "rationale": "Input attenuation & protection"},
            {"domain": "embedded_systems", "relevance": "primary", "rationale": "FPGA/MCU DMA capture & UI"},
            {"domain": "power_systems", "relevance": "secondary", "rationale": "Low-noise LDO rails for AFE"},
        ],
        "feasibility": {
            "technical_feasibility": "High with low-noise analog front-end + FPGA/fast MCU",
            "estimated_complexity": "Medium-High — analog noise floor & ESD protection",
            "available_technologies": ["100 MS/s ADC", "Compact FPGA"],
            "technical_limitations": ["Switching regulator noise coupling into AFE"],
            "major_engineering_risks": ["Input capacitance degrading high-frequency bandwidth"],
            "safety_concerns": ["Non-isolated USB-C ground loop hazard"],
            "development_difficulty": "Medium-High",
            "required_expertise": ["Analog front-end PCB layout", "FPGA HDL"],
            "prototype_possibilities": ["4-layer impedance-controlled PCB"],
            "alternative_approaches": ["Galvanically isolated USB-C transceiver"],
            "verification_status": "preliminary_ai_estimate_not_physically_tested",
        },
        "engineering_breakdown": {
            "project_overview": "Handheld 100 MS/s field scope and protocol decoder.",
            "electronics_architecture": "Shielded AFE + ADC + FPGA trigger buffer + display MCU.",
            "power_architecture": "1S Li-Ion + shielded buck + ultra-low-noise LDOs for analog rails.",
            "testing_requirements": "Sine flatness sweep, step rise-time, and ESD contact test.",
        },
        "design_alternatives": [],
        "development_roadmap": [],
        "preliminary_component_categories": [],
    },
    "experimental": {
        "title": "Sonolev Micro-Droplet Acoustic Synthesizer",
        "idea_understanding": {
            "purpose": "Containerless ultrasonic standing-wave acoustic levitator for mixing micro-droplets.",
            "problem_solved": "Avoids wall-adsorption contamination in microliter chemical/bio reactions.",
            "target_users": "Research laboratories",
            "operating_environment": "Clean benchtop",
            "main_functions": ["40 kHz phased ultrasonic array", "Optical droplet tracking", "Thermal control"],
            "size_weight": "Benchtop 200x200x250 mm",
            "power": "24V bench DC supply",
            "connectivity": "USB serial telemetry",
            "performance": "Sub-millimeter trap stability",
            "budget": "Not specified by user",
            "safety": "High-SPL ultrasonic shielding & high-voltage piezo driver guards",
            "portability": "Benchtop",
            "expected_lifetime": "3 years",
            "manufacturing_constraints": "CNC anodized aluminum transducer mount",
            "custom_requirements": {},
            "missing_information_questions": ["What droplet volume range (uL) and target fluid viscosity must be supported?"],
        },
        "detected_domains": [
            {"domain": "acoustics", "relevance": "primary", "rationale": "40 kHz phased ultrasonic standing wave"},
            {"domain": "control_systems", "relevance": "primary", "rationale": "Real-time phase-shift droplet steering"},
            {"domain": "electronics", "relevance": "primary", "rationale": "FPGA phase synthesizer + half-bridge piezo drivers"},
            {"domain": "optics", "relevance": "secondary", "rationale": "Optical shadowgraph position feedback"},
            {"domain": "thermal_engineering", "relevance": "secondary", "rationale": "Transducer self-heating stabilization"},
        ],
        "feasibility": {
            "technical_feasibility": "Experimental — acoustic radiation force depends strongly on droplet density & air currents",
            "estimated_complexity": "Extreme — closed-loop phased-array acoustics",
            "available_technologies": ["40 kHz ultrasonic transducers", "FPGA PWM phase array"],
            "technical_limitations": ["Evaporation & air turbulence destabilizing traps"],
            "major_engineering_risks": ["Standing-wave drift with ambient temperature change"],
            "safety_concerns": ["40 kHz acoustic exposure & >40Vpp piezo drive rails"],
            "development_difficulty": "Extreme",
            "required_expertise": ["Ultrasonic acoustics", "FPGA timing", "High-voltage analog"],
            "prototype_possibilities": ["Single-axis 2-transducer resonant trap before 2D phased array"],
            "alternative_approaches": ["Open-surface electrowetting-on-dielectric (EWOD) microfluidics"],
            "verification_status": "preliminary_ai_estimate_not_physically_tested",
        },
        "engineering_breakdown": {
            "project_overview": "Experimental containerless phased-array acoustic micro-reactor.",
            "functional_architecture": "Optical feedback -> FPGA phase calculator -> multi-channel piezo array.",
            "mechanical_architecture": "Draft-shielded acrylic chamber with precision CNC array spacing.",
            "electronics_architecture": "FPGA + MOSFET half-bridge drivers + optical line-scan sensor.",
            "safety_considerations": "Acoustic baffle enclosure and interlocked piezo drive rail.",
        },
        "design_alternatives": [],
        "development_roadmap": [],
        "preliminary_component_categories": [],
    },
}


def test_step3_six_gadget_archetypes_and_isolation(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _register_headers(test_client, "step3_arch@barbarik.ai")
    headers_other = _register_headers(test_client, "step3_other@barbarik.ai")

    # 1. Unconfigured provider must fail explicitly (no fake templates)
    os.environ["AI_PROVIDER"] = "none"
    get_settings.cache_clear()
    unconf = test_client.post(
        "/api/v1/gadget-engine/analyze",
        headers=headers,
        json={"idea_prompt": "Build a solar-powered BLE smart ring"},
    )
    assert unconf.status_code == 503
    assert unconf.json()["code"] == "AI_PROVIDER_NOT_CONFIGURED"

    # 2. Configure Gemini and test all 6 distinct gadget concepts
    os.environ["AI_PROVIDER"] = "gemini"
    os.environ["GEMINI_API_KEY"] = "AIza-step3-test"
    get_settings.cache_clear()

    def _pick_blueprint(prompt_text: str) -> Dict[str, Any]:
        concept_section = prompt_text.split("GADGET CONCEPT:\n", 1)[-1].split(
            "\n\nEXISTING PRODUCT REFERENCES:", 1
        )[0].lower()
        if "smart wearable" in concept_section or "smart ring" in concept_section:
            return ARCHETYPE_BLUEPRINTS["wearable"]
        if "warehouse" in concept_section or "rover" in concept_section:
            return ARCHETYPE_BLUEPRINTS["robot"]
        if "flying camera" in concept_section or "quadcopter" in concept_section:
            return ARCHETYPE_BLUEPRINTS["drone"]
        if "smart home" in concept_section or "matter" in concept_section:
            return ARCHETYPE_BLUEPRINTS["smarthome"]
        if "oscilloscope" in concept_section or "portable" in concept_section:
            return ARCHETYPE_BLUEPRINTS["portable"]
        return ARCHETYPE_BLUEPRINTS["experimental"]

    captured = _patch_httpx(
        monkeypatch,
        lambda u, h, j: httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": f"```json\n{json.dumps(_pick_blueprint(j['contents'][-1]['parts'][0]['text']))}\n```"
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {"totalTokenCount": 300},
            },
        ),
    )

    prompts = {
        "wearable": "A biometric smart wearable ring tracking PPG and sleep.",
        "robot": "An autonomous warehouse inventory robot rover with SLAM.",
        "drone": "A sub-250g folding flying camera gadget with 4K stabilization.",
        "smarthome": "A Matter smart home indoor air-quality and radar presence hub.",
        "portable": "A pocket portable electronic oscilloscope and logic analyzer.",
        "experimental": "A brand-new experimental ultrasonic acoustic-levitation micro-droplet synthesizer.",
    }

    results: Dict[str, Dict[str, Any]] = {}
    tiny_png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR").decode("ascii")

    for key, prompt_text in prompts.items():
        body: Dict[str, Any] = {"idea_prompt": prompt_text}
        if key == "experimental":
            body["attachments"] = [
                {"filename": "levitator_sketch.png", "mime_type": "image/png", "base64_data": tiny_png_b64}
            ]
            body["reference_product"] = "Acoustic trap concept sketch v1"
        resp = test_client.post("/api/v1/gadget-engine/analyze", headers=headers, json=body)
        assert resp.status_code == 201, resp.text
        results[key] = resp.json()
        assert results[key]["feasibility_json"]["verification_status"] == "preliminary_ai_estimate_not_physically_tested"
        assert len(results[key]["requirements_json"]["missing_information_questions"]) >= 1

    # Verify multimodal image attachment reached Gemini inlineData payload
    last_parts = captured[-1]["json"]["contents"][-1]["parts"]
    assert any("inlineData" in p for p in last_parts)

    # Verify tailored domain detection & non-generic conditional breakdowns
    wearable_domains = {d["domain"] for d in results["wearable"]["domains_json"]}
    robot_domains = {d["domain"] for d in results["robot"]["domains_json"]}
    drone_domains = {d["domain"] for d in results["drone"]["domains_json"]}
    exp_domains = {d["domain"] for d in results["experimental"]["domains_json"]}

    assert "wireless_communication" in wearable_domains and "robotics" not in wearable_domains
    assert "robotics" in robot_domains and "artificial_intelligence" in robot_domains
    assert "optics" in drone_domains and "control_systems" in drone_domains
    assert "acoustics" in exp_domains

    assert "ai_architecture" in results["robot"]["breakdown_json"]
    assert "ai_architecture" not in results["wearable"]["breakdown_json"]
    assert "ai_architecture" not in results["smarthome"]["breakdown_json"]

    # Cross-user 403 isolation
    wearable_id = results["wearable"]["id"]
    assert (
        test_client.get(f"/api/v1/gadget-engine/analyses/{wearable_id}", headers=headers_other).status_code
        == 403
    )

    os.environ["AI_PROVIDER"] = "none"
    os.environ["GEMINI_API_KEY"] = ""
    get_settings.cache_clear()


def test_step3_requirements_compare_roadmap_project_followup_and_knowledge(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _register_headers(test_client, "step3_flow@barbarik.ai")

    # 1. Searchable Engineering Knowledge Base across all 8 types
    kb_all = test_client.get("/api/v1/gadget-engine/knowledge", headers=headers)
    assert kb_all.status_code == 200
    kb_data = kb_all.json()
    assert kb_data["total"] >= 16
    assert set(kb_data["entry_types"]) == {
        "technology",
        "component",
        "domain",
        "design_method",
        "protocol",
        "material",
        "manufacturing_method",
        "standard",
    }

    kb_search = test_client.get(
        "/api/v1/gadget-engine/knowledge?entry_type=protocol&search=BLE",
        headers=headers,
    )
    assert kb_search.status_code == 200
    assert kb_search.json()["total"] >= 1

    kb_add = test_client.post(
        "/api/v1/gadget-engine/knowledge",
        headers=headers,
        json={
            "entry_type": "standard",
            "name": "IEC 60601-1 Medical Electrical Equipment",
            "domain": "electrical_engineering",
            "summary": "Safety and essential performance standard for medical gadgets.",
            "source_reference": "IEC 60601-1 Edition 3.2",
            "applicable_domains": ["electrical_engineering", "electronics"],
            "tags": ["medical", "safety"],
        },
    )
    assert kb_add.status_code == 201, kb_add.text

    # 2. Run analysis, edit + reanalyze, compare alternatives, track roadmap, create project, follow-up
    os.environ["AI_PROVIDER"] = "gemini"
    os.environ["GEMINI_API_KEY"] = "AIza-step3-flow"
    get_settings.cache_clear()

    def _flow_handler(url, h, j):
        text_prompt = j["contents"][-1]["parts"][0]["text"]
        if "Compare architectural" in text_prompt:
            payload = {
                "design_alternatives": [
                    {
                        "name": "nRF54L15 Single-Chip Architecture",
                        "summary": "Integrated BLE 5.4 MCU.",
                        "pros": ["Lowest standby power"],
                        "cons": ["Limited DSP headroom"],
                        "estimated_complexity": "Medium",
                        "best_when": "7+ day battery priority",
                    }
                ]
            }
        elif "Analyze the following gadget" in text_prompt:
            payload = ARCHETYPE_BLUEPRINTS["wearable"]
        else:
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "Recommend 22 mAh curved LiPo with NTC."}]}}]},
            )
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": f"```json\n{json.dumps(payload)}\n```"}]}}]},
        )

    _patch_httpx(monkeypatch, _flow_handler)

    try:
        created = test_client.post(
            "/api/v1/gadget-engine/analyze",
            headers=headers,
            json={"idea_prompt": "Smart wearable biometric ring with 7-day battery."},
        )
        assert created.status_code == 201, created.text
        aid = created.json()["id"]

        # Edit requirements & reanalyze (revision 1 -> 2)
        reanalyzed = test_client.patch(
            f"/api/v1/gadget-engine/analyses/{aid}/requirements",
            headers=headers,
            json={"requirements_json": {"budget": "$35 BOM at 5k units"}, "reanalyze": True},
        )
        assert reanalyzed.status_code == 200, reanalyzed.text
        assert reanalyzed.json()["revision"] == 2
        assert reanalyzed.json()["requirements_json"]["budget"] == "$35 BOM at 5k units"

        # Compare design alternatives
        compared = test_client.post(
            f"/api/v1/gadget-engine/analyses/{aid}/compare",
            headers=headers,
            json={"criteria": "power and BOM cost"},
        )
        assert compared.status_code == 200
        assert compared.json()["alternatives_json"][0]["name"] == "nRF54L15 Single-Chip Architecture"

        # Update roadmap progress
        stages = compared.json()["roadmap_json"]
        stages[0]["status"] = "completed"
        roadmap_res = test_client.patch(
            f"/api/v1/gadget-engine/analyses/{aid}/roadmap",
            headers=headers,
            json={"stages": stages},
        )
        assert roadmap_res.status_code == 200
        assert roadmap_res.json()["roadmap_json"][0]["status"] == "completed"

        # Generate full engineering project from analysis
        proj_res = test_client.post(
            f"/api/v1/gadget-engine/analyses/{aid}/create-project",
            headers=headers,
            json={"category": "wearables", "include_preliminary_components": True},
        )
        assert proj_res.status_code == 201, proj_res.text
        proj = proj_res.json()
        assert "universal_gadget_engine" in proj["architecture_json"]
        assert len(proj["components"]) >= 1

        # Verify ProjectMemory was seeded
        mem_res = test_client.get(f"/api/v1/projects/{proj['id']}/memories", headers=headers)
        assert mem_res.status_code == 200 and mem_res.json()["total"] >= 2

        # Follow-up chat bound to analysis & Step 2 Conversation
        fu_res = test_client.post(
            f"/api/v1/gadget-engine/analyses/{aid}/follow-up",
            headers=headers,
            json={"content": "What battery cell capacity should we target?"},
        )
        assert fu_res.status_code == 200, fu_res.text
        assert "22 mAh" in fu_res.json()["assistant_message"]["content"]
    finally:
        os.environ["AI_PROVIDER"] = "none"
        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()
