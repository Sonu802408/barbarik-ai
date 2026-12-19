import re
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationError
from app.models.gadget_engine import EngineeringKnowledgeEntry
from app.models.user import User
from app.schemas.gadget_engine import (
    ENGINEERING_DOMAINS,
    KNOWLEDGE_ENTRY_TYPES,
    KnowledgeEntryCreate,
    KnowledgeEntryOut,
    KnowledgeListResponse,
)

# Curated, attribution-backed reference knowledge across all 8 required categories.
# Never invent vendor datasheet parameters; cite standards bodies and general category principles.
CURATED_KNOWLEDGE_SEED = [
    {
        "slug": "domain-embedded-systems",
        "entry_type": "domain",
        "name": "Embedded Systems & Real-Time Firmware",
        "domain": "embedded_systems",
        "summary": "Microcontroller/SoC selection, RTOS task scheduling, peripheral buses (I2C/SPI/UART/CAN), and low-power sleep states.",
        "specs_json": {"key_buses": ["I2C", "SPI", "UART", "I2S", "CAN-FD"], "focus": "deterministic timing & power states"},
        "applicable_domains": ["embedded_systems", "electronics", "robotics", "power_systems"],
        "source_reference": "ARM Cortex-M Architecture Reference & IEEE Embedded Systems Taxonomy",
        "tags": ["mcu", "rtos", "firmware", "low-power"],
    },
    {
        "slug": "domain-mechanical-thermal",
        "entry_type": "domain",
        "name": "Mechanical & Thermal Enclosure Engineering",
        "domain": "mechanical_engineering",
        "summary": "Structural geometry, ingress sealing (IP ratings), kinematic mechanisms, fastener tolerances, and passive/active heat dissipation.",
        "specs_json": {"key_concerns": ["tolerance stackup", "drop/shock", "thermal path"], "sealing_std": "IEC 60529 (IPxx)"},
        "applicable_domains": ["mechanical_engineering", "thermal_engineering", "materials_engineering", "manufacturing"],
        "source_reference": "ASME Y14.5 GD&T & IEC 60529 Ingress Protection Standard",
        "tags": ["enclosure", "cad", "thermal", "ip67"],
    },
    {
        "slug": "protocol-ble-5x",
        "entry_type": "protocol",
        "name": "Bluetooth Low Energy (BLE 5.x)",
        "domain": "wireless_communication",
        "summary": "2.4 GHz short-range low-power wireless protocol suited for wearables, smartphone companions, and periodic telemetry.",
        "specs_json": {"ism_band": "2.4 GHz", "phy_modes": ["1M", "2M", "Coded (Long Range)"], "typical_role": "mobile companion link"},
        "applicable_domains": ["wireless_communication", "embedded_systems", "electronics"],
        "source_reference": "Bluetooth SIG Core Specification v5.x",
        "tags": ["ble", "wearable", "iot", "2.4ghz"],
    },
    {
        "slug": "protocol-matter-thread",
        "entry_type": "protocol",
        "name": "Thread / Matter over IEEE 802.15.4 & Wi-Fi",
        "domain": "wireless_communication",
        "summary": "IPv6-based low-power mesh (Thread) and interoperable smart-home application layer (Matter) over Thread or Wi-Fi.",
        "specs_json": {"network_layer": "IPv6 / 6LoWPAN", "radio_std": "IEEE 802.15.4 or IEEE 802.11", "topology": "mesh / star"},
        "applicable_domains": ["wireless_communication", "computer_science", "embedded_systems"],
        "source_reference": "Connectivity Standards Alliance (CSA) Matter & Thread Group Specs",
        "tags": ["smart-home", "matter", "thread", "wifi"],
    },
    {
        "slug": "protocol-can-fd",
        "entry_type": "protocol",
        "name": "CAN-FD & RS-485 Differential Field Buses",
        "domain": "robotics",
        "summary": "Noise-immune differential serial buses for multi-actuator robotics, motor controllers, and distributed sensor nodes.",
        "specs_json": {"signaling": "differential twisted-pair", "termination": "120 ohm", "strength": "EMI immunity"},
        "applicable_domains": ["robotics", "control_systems", "electrical_engineering", "embedded_systems"],
        "source_reference": "ISO 11898-1 (CAN-FD) & TIA/EIA-485",
        "tags": ["robotics", "actuator", "bus", "motor"],
    },
    {
        "slug": "tech-edge-tinyml",
        "entry_type": "technology",
        "name": "On-Device TinyML / NPU Inference",
        "domain": "artificial_intelligence",
        "summary": "Quantized INT8 neural inference running on MCUs or edge NPUs for wake-word, anomaly, IMU gesture, or vision detection without cloud latency.",
        "specs_json": {"precision": "INT8 / FP16 quantized", "frameworks": ["LiteRT / TFLite Micro", "ONNX Runtime"]},
        "applicable_domains": ["artificial_intelligence", "embedded_systems", "computer_science"],
        "source_reference": "MLCommons Tiny & TFLite Micro Reference",
        "tags": ["tinyml", "edge-ai", "inference", "npu"],
    },
    {
        "slug": "tech-lidar-optical-tof",
        "entry_type": "technology",
        "name": "Optical Time-of-Flight (ToF) & Depth Sensing",
        "domain": "optics",
        "summary": "Active IR illumination and photodiode phase/time measurement for compact obstacle avoidance and proximity mapping.",
        "specs_json": {"eye_safety": "IEC 60825-1 Class 1 IR laser/VCSEL", "tradeoff": "ambient sunlight rejection"},
        "applicable_domains": ["optics", "robotics", "electronics", "embedded_systems"],
        "source_reference": "IEC 60825-1 Laser Safety Standard",
        "tags": ["optics", "tof", "lidar", "navigation"],
    },
    {
        "slug": "component-pmic-bms",
        "entry_type": "component",
        "name": "Li-Ion / LiPo Charger IC, Fuel Gauge & Protection (BMS)",
        "domain": "power_systems",
        "summary": "Power-path battery management subsystem covering CC/CV charging, cell balancing/protection (OV/UV/OC/OT), and buck/LDO rails.",
        "specs_json": {"nominal_cell_v": "3.6-3.7 V", "charge_max_v": "4.20 V (standard LiCoO2)", "protections": ["OVP", "UVP", "OCP", "NTC thermal"]},
        "applicable_domains": ["power_systems", "electronics", "electrical_engineering", "thermal_engineering"],
        "source_reference": "IEC 62133-2 & UL 2054 Secondary Lithium Battery Safety",
        "tags": ["battery", "lipo", "bms", "pmic", "power"],
    },
    {
        "slug": "component-bldc-esc",
        "entry_type": "component",
        "name": "Brushless DC (BLDC) Motor & FOC/ESC Driver Category",
        "domain": "control_systems",
        "summary": "High-efficiency three-phase propulsion or precision actuator drive using Field-Oriented Control (FOC) or trapezoidal ESCs.",
        "specs_json": {"control_methods": ["FOC with encoder/current sense", "sensorless BEMF"], "subsystems": ["3-phase MOSFET bridge", "gate driver"]},
        "applicable_domains": ["control_systems", "robotics", "power_systems", "mechanical_engineering"],
        "source_reference": "IEEE Power Electronics Motor Drive Principles",
        "tags": ["bldc", "drone", "robot", "esc", "actuator"],
    },
    {
        "slug": "component-mems-imu-sensor",
        "entry_type": "component",
        "name": "6-Axis / 9-Axis MEMS IMU & Barometric Sensor Category",
        "domain": "electronics",
        "summary": "Solid-state accelerometer + gyroscope (+ magnetometer/barometer) for attitude estimation, stabilization, and activity tracking.",
        "specs_json": {"interfaces": ["SPI", "I2C"], "calibration": "factory bias/temp compensation + sensor fusion (Madgwick/EKF)"},
        "applicable_domains": ["electronics", "robotics", "control_systems", "embedded_systems"],
        "source_reference": "IEEE Inertial Sensor Standards & MEMS Sensor Fusion Practice",
        "tags": ["imu", "gyro", "wearable", "drone", "stabilization"],
    },
    {
        "slug": "material-pa12-cf-nylon",
        "entry_type": "material",
        "name": "Carbon-Fiber Reinforced Nylon (PA12-CF) & Engineering Polymers",
        "domain": "materials_engineering",
        "summary": "High stiffness-to-weight polymer suitable for drone frames, robotic brackets, and ruggedized functional prototypes via SLS/FDM or molding.",
        "specs_json": {"advantages": ["high stiffness-to-weight", "low moisture uptake vs PA6"], "rf_note": "carbon fibers attenuate 2.4 GHz RF—keep antennas clear"},
        "applicable_domains": ["materials_engineering", "mechanical_engineering", "manufacturing", "wireless_communication"],
        "source_reference": "ISO 1043 Plastics & RF Enclosure Guidelines",
        "tags": ["nylon", "carbon-fiber", "frame", "lightweight"],
    },
    {
        "slug": "material-pc-abs-enclosure",
        "entry_type": "material",
        "name": "PC/ABS Flame-Retardant Enclosure Blend",
        "domain": "materials_engineering",
        "summary": "Impact-resistant, RF-transparent thermoplastic widely used in consumer electronics, smart-home hubs, and handheld enclosures.",
        "specs_json": {"rf_transparency": "high at 2.4/5 GHz", "flammability_target": "UL 94 V-0 grade option"},
        "applicable_domains": ["materials_engineering", "manufacturing", "mechanical_engineering"],
        "source_reference": "UL 94 Flammability Standard & Consumer Plastic Design Practice",
        "tags": ["enclosure", "pc-abs", "smart-home", "rf-transparent"],
    },
    {
        "slug": "method-dfm-v-model",
        "entry_type": "design_method",
        "name": "Systems V-Model & Design for Manufacturing (DFM/DFA)",
        "domain": "manufacturing",
        "summary": "Structured hardware engineering methodology linking requirements to subsystem verification, EVT/DVT/PVT milestones, and assembly tolerances.",
        "specs_json": {"stages": ["EVT (Engineering Validation)", "DVT (Design Validation)", "PVT (Production Validation)"]},
        "applicable_domains": ["manufacturing", "mechanical_engineering", "electronics", "embedded_systems"],
        "source_reference": "INCOSE Systems Engineering Handbook & IPC-A-610",
        "tags": ["evt", "dvt", "pvt", "dfm", "roadmap"],
    },
    {
        "slug": "mfg-sla-sls-cnc-im",
        "entry_type": "manufacturing_method",
        "name": "Rapid Prototyping (SLA/SLS/CNC) to Injection Molding Transition",
        "domain": "manufacturing",
        "summary": "Low-volume CNC/SLA/SLS validation before committing to hard steel/aluminum injection-molding tooling with draft angles and uniform wall thickness.",
        "specs_json": {"draft_angle_guideline": "1-2 deg typical", "volume_crossover": "3D print/urethane cast (<500) vs injection mold (>1k units)"},
        "applicable_domains": ["manufacturing", "mechanical_engineering", "materials_engineering"],
        "source_reference": "SME Tool & Manufacturing Engineers Handbook",
        "tags": ["cnc", "3d-printing", "injection-molding", "prototyping"],
    },
    {
        "slug": "std-fcc-ce-emc",
        "entry_type": "standard",
        "name": "FCC Part 15 / CE RED / RoHS / IEC 62368-1 Compliance",
        "domain": "electrical_engineering",
        "summary": "Core regulatory standards covering intentional/unintentional RF emissions, electrical safety, and hazardous substance limits for commercial gadgets.",
        "specs_json": {"rf_regimes": ["FCC Part 15 (US)", "CE RED / ETSI EN 300 328 (EU)"], "safety": "IEC 62368-1"},
        "applicable_domains": ["electrical_engineering", "wireless_communication", "electronics", "manufacturing"],
        "source_reference": "FCC 47 CFR Part 15, EU RED 2014/53/EU, IEC 62368-1",
        "tags": ["fcc", "ce", "emc", "safety", "certification"],
    },
    {
        "slug": "std-ipc-2221-pcb",
        "entry_type": "standard",
        "name": "IPC-2221 Generic Standard on Printed Board Design",
        "domain": "electronics",
        "summary": "Foundational PCB trace width, conductor spacing (creepage/clearance by voltage), via current capacity, and thermal relief design rules.",
        "specs_json": {"scope": ["creepage/clearance", "ampacity", "stackup & DFM"]},
        "applicable_domains": ["electronics", "electrical_engineering", "power_systems", "thermal_engineering"],
        "source_reference": "IPC-2221B Printed Board Design Standard",
        "tags": ["pcb", "ipc", "clearance", "layout"],
    },
]


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:130] or "entry"


class EngineeringKnowledgeService:
    """Searchable curated & user-verified engineering knowledge architecture."""

    @staticmethod
    def ensure_seeded(db: Session) -> None:
        existing_slugs = set(db.scalars(select(EngineeringKnowledgeEntry.slug)).all())
        added = False
        for item in CURATED_KNOWLEDGE_SEED:
            if item["slug"] in existing_slugs:
                continue
            db.add(
                EngineeringKnowledgeEntry(
                    slug=item["slug"],
                    entry_type=item["entry_type"],
                    name=item["name"],
                    domain=item["domain"],
                    summary=item["summary"],
                    specs_json=item["specs_json"],
                    applicable_domains_json=item["applicable_domains"],
                    source_reference=item["source_reference"],
                    tags_json=item["tags"],
                    is_curated=True,
                )
            )
            added = True
        if added:
            db.commit()

    @staticmethod
    def list_entries(
        db: Session,
        entry_type: Optional[str] = None,
        domain: Optional[str] = None,
        search: Optional[str] = None,
    ) -> KnowledgeListResponse:
        EngineeringKnowledgeService.ensure_seeded(db)
        stmt = select(EngineeringKnowledgeEntry)
        if entry_type:
            stmt = stmt.where(EngineeringKnowledgeEntry.entry_type == entry_type)
        if domain:
            stmt = stmt.where(EngineeringKnowledgeEntry.domain == domain)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                EngineeringKnowledgeEntry.name.ilike(pattern)
                | EngineeringKnowledgeEntry.summary.ilike(pattern)
                | EngineeringKnowledgeEntry.source_reference.ilike(pattern)
            )
        stmt = stmt.order_by(EngineeringKnowledgeEntry.is_curated.desc(), EngineeringKnowledgeEntry.name.asc())
        rows = list(db.scalars(stmt).all())
        return KnowledgeListResponse(
            items=[KnowledgeEntryOut.model_validate(r) for r in rows],
            total=len(rows),
            entry_types=list(KNOWLEDGE_ENTRY_TYPES),
            domains=list(ENGINEERING_DOMAINS),
        )

    @staticmethod
    def create_entry(
        db: Session,
        user: User,
        payload: KnowledgeEntryCreate,
    ) -> KnowledgeEntryOut:
        EngineeringKnowledgeService.ensure_seeded(db)
        base_slug = _slugify(f"{payload.entry_type}-{payload.name}")
        slug = base_slug
        counter = 1
        while db.scalar(select(EngineeringKnowledgeEntry.id).where(EngineeringKnowledgeEntry.slug == slug)):
            counter += 1
            slug = f"{base_slug[:120]}-{counter}"

        cleaned_tags = [t.strip().lower() for t in payload.tags if t.strip()][:20]
        if not payload.source_reference.strip():
            raise ValidationError("A verified source_reference is required.")

        record = EngineeringKnowledgeEntry(
            slug=slug,
            entry_type=payload.entry_type,
            name=payload.name.strip(),
            domain=payload.domain.strip().lower(),
            summary=payload.summary.strip(),
            specs_json=payload.specs_json,
            applicable_domains_json=[d.strip().lower() for d in payload.applicable_domains if d.strip()],
            source_reference=payload.source_reference.strip(),
            tags_json=cleaned_tags,
            is_curated=False,
            created_by=user.id,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return KnowledgeEntryOut.model_validate(record)

    @staticmethod
    def find_relevant_for_prompt(
        db: Session,
        query: str,
        limit: int = 6,
    ) -> List[EngineeringKnowledgeEntry]:
        EngineeringKnowledgeService.ensure_seeded(db)
        rows = list(db.scalars(select(EngineeringKnowledgeEntry)).all())
        terms = {w for w in re.findall(r"[a-z0-9_]{3,}", query.lower())}
        if not terms:
            return rows[:limit]

        def _score(entry: EngineeringKnowledgeEntry) -> tuple[int, int]:
            haystack = (
                f"{entry.name} {entry.domain} {entry.summary} "
                f"{' '.join(entry.tags_json)} {' '.join(entry.applicable_domains_json)}"
            ).lower()
            overlap = sum(1 for t in terms if t in haystack)
            return (overlap, 1 if entry.is_curated else 0)

        ranked = sorted(rows, key=_score, reverse=True)
        return [r for r in ranked[:limit]]
