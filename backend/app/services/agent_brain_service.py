import json
import re
from typing import Any, AsyncIterator, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.exceptions import BarbarikError
from app.integrations.ai.base import AIProvider, AIRequest
from app.models.ai_brain import Conversation
from app.models.user import User
from app.schemas.agents import AgentWorkflowStartRequest
from app.schemas.memory import ProjectMemoryCreate
from app.schemas.project import (
    PROJECT_STATUSES,
    ProjectComponentCreate,
    ProjectCreate,
    ProjectUpdate,
)
from app.services.agent_orchestrator_service import AgentOrchestratorService
from app.services.companion_service import CompanionService
from app.services.electronics_library_service import CURATED_COMPONENTS_SEED
from app.services.knowledge_service import CURATED_KNOWLEDGE_SEED
from app.services.laptop_control_service import LaptopControlService
from app.services.memory_service import MemoryService
from app.services.multimodal_research_service import MultimodalResearchService
from app.services.pdf_studio_service import PdfStudioService
from app.services.precision_engines import PrecisionEngines
from app.services.project_service import ProjectService
from app.services.video_studio_service import VideoStudioService
from app.services.web_knowledge_service import WebKnowledgeService
from app.services.workspace_service import WorkspaceService

AGENT_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "update_plan",
        "description": "Show or update a step-by-step checklist ONLY for multi-file software/website builds or multi-source research.",
        "parameters": {
            "type": "object",
            "properties": {
                "steps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "status": {"type": "string", "enum": ["pending", "in_progress", "done", "failed"]},
                        },
                        "required": ["title", "status"],
                    },
                }
            },
            "required": ["steps"],
        },
    },
    {
        "name": "solve_math",
        "description": "Exact SymPy math engine: arithmetic, algebra/equations, calculus (diff/integrate), simplify, stats, and unit conversion (e.g. '12 km to mi', '100 C to F'). ALWAYS use this for any calculation.",
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Math expression, equation, comma-separated stats numbers, or unit conversion"},
                "mode": {"type": "string", "enum": ["auto", "solve", "diff", "integrate", "simplify", "stats", "convert"]},
                "variable": {"type": "string", "description": "Variable name (default 'x')"},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "finance_calc",
        "description": "Exact Decimal finance & accounting calculator: emi_loan, compound_interest, roi, cagr, gst_tax, break_even, npv.",
        "parameters": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["emi_loan", "compound_interest", "roi", "cagr", "gst_tax", "break_even", "npv"]},
                "params": {"type": "object", "description": "Numeric inputs required for the chosen operation"},
            },
            "required": ["operation", "params"],
        },
    },
    {
        "name": "science_and_engineering_calc",
        "description": "Exact deterministic calculators for chemistry (molar_mass, element_info, ideal_gas), physics (kinematics, energy, wave), electronics (ohms_law, led_resistor, voltage_divider, rc_filter, battery_life, trace_width), and network (subnet).",
        "parameters": {
            "type": "object",
            "properties": {
                "domain": {"type": "string", "enum": ["chemistry", "physics", "electronics", "network"]},
                "operation": {"type": "string"},
                "params": {"type": "object"},
            },
            "required": ["domain", "operation", "params"],
        },
    },
    {
        "name": "analyze_data",
        "description": "Analyze CSV/JSON data or workspace data files: exact statistics, linear trend forecasting, or weighted decision matrix.",
        "parameters": {
            "type": "object",
            "properties": {
                "data_or_path": {"type": "string", "description": "Inline CSV/JSON string or workspace file path"},
                "operation": {"type": "string", "enum": ["summary", "forecast"]},
                "target_column": {"type": "string"},
                "forecast_steps": {"type": "integer"},
            },
            "required": ["data_or_path"],
        },
    },
    {
        "name": "web_search",
        "description": "Search the live internet for docs, tutorials, prices, news, libraries, or solutions.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_results": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "fetch_webpage",
        "description": "Fetch a live http/https webpage to read its content (`mode='read'`) or run a full technical SEO audit (`mode='seo'`).",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "mode": {"type": "string", "enum": ["read", "seo"]},
                "max_chars": {"type": "integer"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "academic_and_weather_lookup",
        "description": "Search real peer-reviewed papers (`kind='papers'` via arXiv+Crossref) or fetch live weather & coordinates (`kind='weather'` via Open-Meteo).",
        "parameters": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["papers", "weather"]},
                "query": {"type": "string", "description": "Research topic or city/location name"},
                "max_results": {"type": "integer"},
            },
            "required": ["kind", "query"],
        },
    },
    {
        "name": "workspace_files",
        "description": "Manage code/website files in the workspace: list, read, write, edit, or search.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "read", "write", "edit", "search"]},
                "path": {"type": "string", "description": "Relative file or directory path"},
                "content": {"type": "string", "description": "Full content for write"},
                "target": {"type": "string", "description": "Exact target text for edit"},
                "replacement": {"type": "string", "description": "Replacement text for edit"},
                "query": {"type": "string", "description": "Search text for search"},
                "start_line": {"type": "integer"},
                "end_line": {"type": "integer"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "run_command_or_sql",
        "description": "Execute shell commands/tests (`mode='shell'`), run SQLite SQL queries (`mode='sql'`), scan code for security vulnerabilities (`mode='security_scan'`), or test public HTTP APIs (`mode='api_test'`).",
        "parameters": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["shell", "sql", "security_scan", "api_test"]},
                "command_or_sql": {"type": "string", "description": "Shell command, SQL query, folder path, or API URL"},
                "db_name": {"type": "string", "description": "SQLite file name in workspace (default 'workspace.db')"},
                "method": {"type": "string", "description": "HTTP method for api_test (GET/POST/PUT/DELETE)"},
                "body": {"type": "object", "description": "Optional JSON body for api_test"},
            },
            "required": ["mode", "command_or_sql"],
        },
    },
    {
        "name": "analyze_document",
        "description": "Extract and read pages from PDFs (PyMuPDF), CSV, JSON, or text/code files in the workspace.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path in workspace (e.g. 'uploads/report.pdf')"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "media_and_3d",
        "description": "Generate/edit visual, audio & 3D assets rendered live in chat: image_generate (.png), image_edit (resize/crop/rotate/grayscale/blur), wav_audio (.wav sound/melody), model_3d (.obj/.stl 3D model rendered interactively in chat).",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["image_generate", "image_edit", "wav_audio", "model_3d"]},
                "spec": {"type": "object", "description": "Parameters (e.g. prompt, source_path, operation, frequencies_hz, shape, width, height)"},
                "output_path": {"type": "string", "description": "Output filename in workspace"},
            },
            "required": ["action", "spec"],
        },
    },
    {
        "name": "project_manager",
        "description": "Manage BARBARIK engineering projects & knowledge: list, get, create, update (status: concept/architecture/prototyping/validation/manufacturing_ready/archived), add_component, run_pipeline, save_memory, search_kb.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "get", "create", "update", "add_component", "run_pipeline", "save_memory", "search_kb"],
                },
                "project_id": {"type": "string", "description": "Project UUID or project name (defaults to active project)"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "category": {"type": "string"},
                "status": {"type": "string"},
                "component_name": {"type": "string"},
                "subsystem": {"type": "string"},
                "quantity": {"type": "integer"},
                "part_number": {"type": "string"},
                "goal": {"type": "string"},
                "archetype": {"type": "string"},
                "query": {"type": "string"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "laptop_control",
        "description": "Inspect or control Boss's Windows laptop on command: system_info (CPU/RAM/battery/disks/Wi-Fi), list_processes, list_directory, open_app (notepad/calc/chrome/edge/code/explorer/settings/wifi_settings/url), set_volume (0-100/mute), set_brightness (5-100), screenshot, lock_screen.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "system_info",
                        "list_processes",
                        "list_directory",
                        "open_app",
                        "set_volume",
                        "set_brightness",
                        "screenshot",
                        "lock_screen",
                    ],
                },
                "params": {
                    "type": "object",
                    "description": "Action parameters: target (for open_app), path (for list_directory), level (0-100 for volume/brightness), mute (bool), limit (int for processes).",
                },
            },
            "required": ["action"],
        },
    },
    {
        "name": "companion_memory",
        "description": "Grow BARBARIK AI's wisdom & permanently remember Boss's family/social relationships (Papa, Mummy, Brother, Sister, Kids, Friends) and personal lessons.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["save_person", "list_people", "save_lesson", "get_growth_profile"],
                },
                "person_name": {"type": "string", "description": "Person's name (e.g. 'Papa', 'Sunita', 'Rohan')"},
                "relation_role": {
                    "type": "string",
                    "description": "father, mother, brother, sister, child, elder, friend, or colleague",
                },
                "how_to_address": {"type": "string", "description": "Honorific like 'Papa ji', 'Mummy ji', 'Didi', 'Beta'"},
                "notes": {"type": "string", "description": "Preferences or relationship notes"},
                "lesson": {"type": "string", "description": "Personal lesson or preference taught by Boss"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "pdf_studio",
        "description": "Merge any number of uploaded PDFs (10+) into one compact print-ready A4 PDF: trims blank whitespace & packs half-empty pages together to save paper (`compact_pack=true`), adds diagonal watermark (`watermark_text`), and top/bottom advertisement banner (`ad_header`, `ad_footer`, `brand_subline`). If `input_paths` is omitted or empty, automatically merges all PDFs in `uploads/` in natural order.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["merge_and_pack"]},
                "input_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of workspace PDF paths; leave empty to merge all uploaded PDFs in order",
                },
                "output_path": {
                    "type": "string",
                    "description": "Output filename (default 'merged_print_ready.pdf')",
                },
                "compact_pack": {
                    "type": "boolean",
                    "description": "Trim blank space and align/pack content blocks onto A4 sheets to save print pages (default true)",
                },
                "watermark_text": {
                    "type": "string",
                    "description": "Diagonal watermark text on every page (e.g. 'TECH KARMA CLASSES')",
                },
                "ad_header": {
                    "type": "string",
                    "description": "Top advertisement header text on every page",
                },
                "ad_footer": {
                    "type": "string",
                    "description": "Bottom advertisement banner text on every page",
                },
                "brand_subline": {
                    "type": "string",
                    "description": "Optional right-aligned tagline/contact in top header strip",
                },
            },
            "required": ["action"],
        },
    },
    {
        "name": "video_studio",
        "description": "Multi-YouTube Video Cut & Paste Studio. Accepts multiple YouTube URLs, cuts timestamped segments (`start`, `end` like '0:15', '1:20', or seconds), pastes/merges/reorders/splits/updates clips in `video_cut_project.json`, and displays an interactive live timeline + player directly on screen where Boss can preview and control everything manually too.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["set_project", "add_videos", "cut_and_paste", "update_clip", "remove_clip", "split_clip", "reorder_clips", "get_project", "clear"],
                },
                "project_name": {"type": "string", "description": "Optional project title"},
                "video_urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of YouTube video URLs or IDs to add to the source bin",
                },
                "clips": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "video_url": {"type": "string", "description": "YouTube URL, video ID, or 1-based source index like '1', '2'"},
                            "start": {"type": "string", "description": "Start timestamp e.g. '0:15' or '15'"},
                            "end": {"type": "string", "description": "End timestamp e.g. '0:45' or '45'"},
                            "label": {"type": "string", "description": "Short clip label"},
                        },
                    },
                    "description": "Cut segments to paste in order onto the timeline",
                },
                "replace": {"type": "boolean", "description": "Replace existing clips instead of appending (default false)"},
                "clip_index": {"type": "integer", "description": "1-based clip index for update_clip / remove_clip / split_clip"},
                "clip_id": {"type": "string", "description": "Clip ID if known"},
                "start": {"type": "string", "description": "New start timestamp for update_clip"},
                "end": {"type": "string", "description": "New end timestamp for update_clip"},
                "label": {"type": "string", "description": "New label for update_clip"},
                "split_at": {"type": "string", "description": "Timestamp inside clip where split_clip cuts into two parts"},
                "order": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "New 1-based ordering of clips for reorder_clips e.g. [2, 1, 3]",
                },
            },
            "required": ["action"],
        },
    },
]

_TOOL_INTENT_RE = re.compile(
    r"(\d+\s*[\+\-\*\/\^%]\s*\d+|"
    r"\b(calculate|calc|solve|equation|derivative|integrate|convert|emi|loan|gst|tax|roi|cagr|npv|break[- ]?even|"
    r"ohm|resistor|capacitor|subnet|cidr|molar|chemistry|physics|forecast|csv|json|sql|database|query|pdf|pdfs|merge|combine|align|pack|trim|watermark|advertisement|ad|banner|print|pages|page|jodo|mila|bache|space|"
    r"youtube|youtu\.be|youtuve|video|videos|cut|cutting|cuting|paste|pest|clip|clips|timeline|shorts|reel|kaat|kat|jod|"
    r"search|google|internet|online|website|webpage|url|http|weather|mausam|temperature|paper|arxiv|seo|"
    r"html|css|react|python|node|javascript|code|script|debug|test|api|security|scan|vulnerability|"
    r"file|folder|directory|workspace|read|write|edit|create|build|generate|make|banao|bana|"
    r"3d|obj|stl|gltf|glb|lamp|mesh|model|image|photo|poster|picture|diagram|audio|sound|wav|melody|"
    r"project|component|bom|pipeline|memory|remember|save|knowledge|"
    r"papa|mummy|father|mother|brother|sister|bhai|behen|didi|bhaiya|dadaji|dadiji|beta|bacha|bache|kid|kids|family|rishta|relationship|lesson|seekho|yaad|"
    r"laptop|computer|pc|system|battery|ram|cpu|disk|storage|drive|volume|sound|brightness|screen|"
    r"screenshot|snap|lock|open|launch|khol|chala|band|process|task|chrome|edge|notepad|vscode|settings|wifi|bluetooth)\b)",
    re.IGNORECASE,
)


def _should_use_direct_fast_stream(
    user_prompt: str,
    attachments: Optional[List[Dict[str, str]]] = None,
) -> bool:
    if attachments:
        return False
    cleaned = (user_prompt or "").strip()
    if not cleaned:
        return True
    return not bool(_TOOL_INTENT_RE.search(cleaned))


def _resolve_user_project_id(db: Session, user: User, conv: Conversation, raw_ref: str) -> str:
    ref = (raw_ref or "").strip()
    if not ref:
        if conv.project_id:
            return conv.project_id
        listing = ProjectService.list_projects(db, user)
        if len(listing.items) == 1:
            return listing.items[0].id
        raise BarbarikError(
            "No project specified and no active project selected. Specify project name or id.",
            code="PROJECT_REQUIRED",
            status_code=400,
        )
    listing = ProjectService.list_projects(db, user)
    for item in listing.items:
        if item.id == ref:
            return item.id
    lowered = ref.lower()
    for item in listing.items:
        if item.name.strip().lower() == lowered:
            return item.id
    for item in listing.items:
        if lowered in item.name.strip().lower():
            return item.id
    return ref


def _normalize_project_status(raw_status: str) -> str:
    s = (raw_status or "").strip().lower().replace(" ", "_")
    if s in {"complete", "completed", "done", "finished", "ready", "production"}:
        return "manufacturing_ready"
    if s in PROJECT_STATUSES:
        return s
    return "prototyping"


def _search_engineering_kb(query: str) -> Dict[str, Any]:
    terms = [t.lower() for t in (query or "").split() if len(t) >= 2]
    kb_hits: List[Dict[str, Any]] = []
    for item in CURATED_KNOWLEDGE_SEED:
        hay = f"{item['name']} {item['domain']} {item['summary']}".lower()
        if any(t in hay for t in terms):
            kb_hits.append(
                {
                    "name": item["name"],
                    "domain": item["domain"],
                    "summary": item["summary"],
                    "reference": item["source_reference"],
                }
            )
    comp_hits: List[Dict[str, Any]] = []
    for comp in CURATED_COMPONENTS_SEED:
        hay = f"{comp['name']} {comp['part_number']} {comp['category']} {comp['notes']}".lower()
        if any(t in hay for t in terms):
            comp_hits.append(
                {
                    "name": comp["name"],
                    "part_number": comp["part_number"],
                    "manufacturer": comp["manufacturer"],
                    "category": comp["category"],
                    "package": comp["package"],
                    "notes": comp["notes"],
                }
            )
    return {"query": query, "knowledge": kb_hits[:5], "components": comp_hits[:5]}


def _summarize_tool_result(name: str, result: Dict[str, Any], ok: bool) -> str:
    if not ok:
        return str(result.get("error") or "Tool execution failed")
    if name == "update_plan":
        steps = result.get("steps") or []
        done_count = sum(1 for s in steps if s.get("status") == "done")
        return f"Plan updated ({done_count}/{len(steps)} steps done)"
    if name == "solve_math":
        val = result.get("numeric") or result.get("exact") or result.get("exact_solutions") or result.get("result") or result.get("mean")
        return f"Math ({result.get('mode', 'eval')}): {val}"
    if name == "finance_calc":
        return f"Finance ({result.get('operation', '')}) computed"
    if name == "science_and_engineering_calc":
        return "Science/Engineering calculation computed"
    if name == "analyze_data":
        return f"Data analyzed ({result.get('operation', 'summary')})"
    if name == "web_search":
        return f"Found {result.get('count', 0)} web results"
    if name == "fetch_webpage":
        return f"Fetched: {result.get('title', result.get('url', ''))[:80]}"
    if name == "academic_and_weather_lookup":
        if "papers" in result:
            return f"Found {result.get('count', 0)} academic paper(s)"
        return f"Weather loaded for {result.get('location', '')}"
    if name in {"workspace_files", "write_file", "edit_file", "read_file", "list_files", "search_files"}:
        if "path" in result and "bytes_written" in result:
            return f"Saved {result['path']} ({result['bytes_written']} bytes)"
        if "entries" in result:
            return f"Listed {len(result['entries'])} workspace item(s)"
        if "matches" in result:
            return f"Found {len(result['matches'])} match(es)"
        return f"Processed {result.get('path', 'workspace')}"
    if name in {"run_command_or_sql", "run_command"}:
        if "findings" in result:
            return f"Security scan: {len(result['findings'])} finding(s)"
        if "tables" in result:
            return f"SQL executed ({result.get('row_count', 0)} rows)"
        if "status_code" in result:
            return f"API HTTP {result['status_code']} ({result.get('latency_ms', 0)} ms)"
        return f"Exit code {result.get('exit_code', -1)}: {result.get('command', '')[:50]}"
    if name == "analyze_document":
        return f"Analyzed {result.get('path', 'document')}"
    if name == "media_and_3d":
        return f"Generated {result.get('path', result.get('action', 'media'))}"
    if name in {"project_manager", "list_projects", "get_project", "create_project", "update_project", "add_project_component", "run_project_pipeline", "save_memory", "search_engineering_knowledge"}:
        if "projects" in result:
            return f"Listed {result.get('total', 0)} project(s)"
        if "run_id" in result:
            return f"Pipeline {result.get('status', 'done')} ({result.get('task_count', 0)} agents)"
        if "name" in result and "status" in result:
            return f"Project '{result['name']}' -> {result['status']}"
        return "Project/KB action completed"
    if name == "laptop_control":
        act = result.get("action") or (result.get("command") or {}).get("action") or "laptop"
        if result.get("bridge_required"):
            return f"Dispatched '{act}' to Laptop Agent"
        return f"Laptop {act} executed"
    if name == "companion_memory":
        if "person_name" in result:
            return f"Remembered {result['person_name']} ({result.get('relation_role', '')})"
        if "maturity_label" in result:
            return f"{result['maturity_label']} ({result.get('experience_points', 0)} XP)"
        return "Companion memory updated"
    if name == "pdf_studio":
        return (
            f"Merged {result.get('source_files_count', 0)} PDFs ({result.get('source_pages_total', 0)} -> "
            f"{result.get('output_pages_total', 0)} pages, saved {result.get('pages_saved', 0)}) -> {result.get('path', 'merged.pdf')}"
        )
    if name == "video_studio":
        return (
            f"Video Cut Studio: {result.get('sources_count', 0)} video(s), "
            f"{result.get('clips_count', 0)} pasted clip(s) ({result.get('total_duration_label', '00:00')})"
        )
    return "Completed"


class AgentBrainService:
    """Executes fast, high-precision multi-step tool loops across 100-AI capabilities."""

    MAX_AGENT_STEPS = 8

    @staticmethod
    async def _execute_tool(
        db: Session,
        user: User,
        conv: Conversation,
        workspace_id: str,
        name: str,
        args: Dict[str, Any],
        plan_state: List[Dict[str, str]],
        files_changed: List[str],
        media_files: List[Dict[str, str]],
    ) -> tuple[Dict[str, Any], bool]:
        try:
            # --- 1. Plan ---
            if name == "update_plan":
                raw_steps = args.get("steps") or []
                normalized: List[Dict[str, str]] = []
                for step in raw_steps[:12]:
                    if not isinstance(step, dict):
                        continue
                    title = str(step.get("title") or "").strip()[:120]
                    status = str(step.get("status") or "pending").strip().lower()
                    if status not in {"pending", "in_progress", "done", "failed"}:
                        status = "pending"
                    if title:
                        normalized.append({"title": title, "status": status})
                plan_state[:] = normalized
                return {"steps": normalized}, True

            # --- 2. Precision Engines (Math, Finance, Science, Engineering, Data) ---
            if name == "solve_math":
                res = PrecisionEngines.solve_math(
                    expression=str(args.get("expression") or ""),
                    mode=str(args.get("mode") or "auto"),
                    variable=str(args.get("variable") or "x"),
                )
                return res, True

            if name == "finance_calc":
                res = PrecisionEngines.finance_calc(
                    operation=str(args.get("operation") or ""),
                    params=dict(args.get("params") or {}),
                )
                return res, True

            if name == "science_and_engineering_calc":
                res = PrecisionEngines.science_and_engineering_calc(
                    domain=str(args.get("domain") or ""),
                    operation=str(args.get("operation") or ""),
                    params=dict(args.get("params") or {}),
                )
                return res, True

            if name == "analyze_data":
                res = PrecisionEngines.analyze_data(
                    user_id=user.id,
                    workspace_id=workspace_id,
                    data_or_path=str(args.get("data_or_path") or ""),
                    operation=str(args.get("operation") or "summary"),
                    target_column=str(args.get("target_column") or ""),
                    forecast_steps=int(args.get("forecast_steps") or 3),
                )
                return res, True

            # --- 3. Web, Academic, Weather & SEO ---
            if name == "web_search":
                res = await WebKnowledgeService.web_search(
                    query=str(args.get("query") or ""),
                    max_results=int(args.get("max_results") or 6),
                )
                return res, "error" not in res

            if name == "fetch_webpage":
                if str(args.get("mode") or "read").lower() == "seo":
                    res = await MultimodalResearchService.seo_audit(str(args.get("url") or ""))
                else:
                    res = await WebKnowledgeService.fetch_webpage(
                        url=str(args.get("url") or ""),
                        max_chars=int(args.get("max_chars") or 8000),
                    )
                return res, bool(res.get("ok"))

            if name == "academic_and_weather_lookup":
                kind = str(args.get("kind") or "papers").lower()
                if kind == "weather":
                    res = await MultimodalResearchService.weather_and_geo(str(args.get("query") or ""))
                    return res, bool(res.get("ok"))
                res = await MultimodalResearchService.academic_search(
                    query=str(args.get("query") or ""),
                    max_results=int(args.get("max_results") or 5),
                )
                return res, True

            def _track_media(rel_path: str, action_label: str) -> None:
                lower_path = rel_path.lower()
                if lower_path.endswith(
                    (".png", ".jpg", ".jpeg", ".svg", ".wav", ".pdf", ".obj", ".stl", ".glb", ".gltf")
                ) or lower_path == "video_cut_project.json":
                    if not any(m.get("path") == rel_path for m in media_files):
                        media_files.append({"path": rel_path, "action": action_label})

            # --- 4. Unified Workspace File Tool (+ legacy aliases) ---
            if name in {"workspace_files", "list_files", "read_file", "write_file", "edit_file", "search_files"}:
                action = (
                    args.get("action")
                    if name == "workspace_files"
                    else name.replace("_files", "").replace("_file", "")
                )
                act = str(action or "list").lower()
                if act == "list":
                    return WorkspaceService.list_files(user.id, workspace_id, str(args.get("path") or ".")), True
                if act == "read":
                    res = WorkspaceService.read_file(
                        user.id,
                        workspace_id,
                        str(args.get("path") or ""),
                        int(args.get("start_line") or 1),
                        int(args.get("end_line") or 250),
                    )
                    if res.get("path"):
                        _track_media(res["path"], "preview")
                    return res, True
                if act == "write":
                    res = WorkspaceService.write_file(
                        user.id, workspace_id, str(args.get("path") or ""), str(args.get("content") or "")
                    )
                    if res["path"] not in files_changed:
                        files_changed.append(res["path"])
                    _track_media(
                        res["path"],
                        "write_3d" if res["path"].lower().endswith((".obj", ".stl", ".glb", ".gltf")) else "write",
                    )
                    return res, True
                if act == "edit":
                    res = WorkspaceService.edit_file(
                        user.id,
                        workspace_id,
                        str(args.get("path") or ""),
                        str(args.get("target") or ""),
                        str(args.get("replacement") or ""),
                    )
                    if res["path"] not in files_changed:
                        files_changed.append(res["path"])
                    _track_media(res["path"], "edit")
                    return res, True
                if act == "search":
                    return (
                        WorkspaceService.search_files(
                            user.id, workspace_id, str(args.get("query") or ""), str(args.get("path") or ".")
                        ),
                        True,
                    )
                return {"error": f"Unknown workspace_files action '{act}'"}, False

            # --- 5. Command, SQL, Security Scan, API Test (+ legacy run_command) ---
            if name in {"run_command_or_sql", "run_command"}:
                mode = str(args.get("mode") or "shell").lower() if name == "run_command_or_sql" else "shell"
                target_arg = str(args.get("command_or_sql") or args.get("command") or "")
                if mode == "shell":
                    res = WorkspaceService.run_command(
                        user.id, workspace_id, target_arg, int(args.get("timeout_seconds") or 25)
                    )
                    return res, res.get("exit_code") == 0
                if mode == "sql":
                    res = MultimodalResearchService.run_sql_sandbox(
                        user.id, workspace_id, target_arg, str(args.get("db_name") or "workspace.db")
                    )
                    return res, True
                if mode == "security_scan":
                    res = MultimodalResearchService.security_scan(user.id, workspace_id, target_arg or ".")
                    return res, True
                if mode == "api_test":
                    res = await MultimodalResearchService.test_api_endpoint(
                        method=str(args.get("method") or "GET"),
                        url=target_arg,
                        body=args.get("body"),
                    )
                    return res, bool(res.get("ok"))
                return {"error": f"Unknown mode '{mode}'"}, False

            # --- 6. Document Reader (PDF/CSV/JSON/Text) ---
            if name == "analyze_document":
                return MultimodalResearchService.analyze_document(user.id, workspace_id, str(args.get("path") or "")), True

            # --- 7. Media & 3D ---
            if name == "media_and_3d":
                res = await MultimodalResearchService.media_and_3d(
                    user_id=user.id,
                    workspace_id=workspace_id,
                    action=str(args.get("action") or ""),
                    spec=dict(args.get("spec") or {}),
                    output_path=str(args.get("output_path") or ""),
                )
                if res.get("path"):
                    if res["path"] not in files_changed:
                        files_changed.append(res["path"])
                    _track_media(res["path"], str(res.get("action") or "media"))
                return res, True

            # --- 8. Project Manager & Knowledge (+ legacy aliases) ---
            if name in {
                "project_manager",
                "list_projects",
                "get_project",
                "create_project",
                "update_project",
                "add_project_component",
                "run_project_pipeline",
                "save_memory",
                "search_engineering_knowledge",
            }:
                if name == "project_manager":
                    p_act = str(args.get("action") or "list").lower()
                elif name == "search_engineering_knowledge":
                    p_act = "search_kb"
                elif name == "save_memory":
                    p_act = "save_memory"
                elif name == "list_projects":
                    p_act = "list"
                elif name == "get_project":
                    p_act = "get"
                elif name == "create_project":
                    p_act = "create"
                elif name == "update_project":
                    p_act = "update"
                elif name == "add_project_component":
                    p_act = "add_component"
                else:
                    p_act = "run_pipeline"

                if p_act == "list":
                    listing = ProjectService.list_projects(db, user)
                    return {
                        "total": listing.total,
                        "projects": [
                            {
                                "id": p.id,
                                "name": p.name,
                                "category": p.category,
                                "status": p.status,
                                "description": p.description[:200],
                                "component_count": p.component_count,
                            }
                            for p in listing.items
                        ],
                    }, True

                if p_act == "get":
                    pid = _resolve_user_project_id(db, user, conv, str(args.get("project_id") or ""))
                    detail = ProjectService.get_project_detail(db, pid, user)
                    return {
                        "id": detail.id,
                        "name": detail.name,
                        "category": detail.category,
                        "status": detail.status,
                        "description": detail.description[:800],
                        "components": [
                            {"name": c.name, "subsystem": c.subsystem, "quantity": c.quantity, "part_number": c.part_number}
                            for c in detail.components[:25]
                        ],
                        "recent_history": [h.summary for h in detail.history[:8]],
                    }, True

                if p_act == "create":
                    created = ProjectService.create_project(
                        db,
                        user,
                        ProjectCreate(
                            name=str(args.get("name") or "New Gadget")[:160],
                            description=str(args.get("description") or "Engineering project")[:2000],
                            category=str(args.get("category") or "custom_gadget")[:60],
                            status=_normalize_project_status(str(args.get("status") or "concept")),  # type: ignore[arg-type]
                        ),
                    )
                    return {"id": created.id, "name": created.name, "category": created.category, "status": created.status}, True

                if p_act == "update":
                    pid = _resolve_user_project_id(db, user, conv, str(args.get("project_id") or ""))
                    patch_kwargs: Dict[str, Any] = {}
                    if args.get("status"):
                        patch_kwargs["status"] = _normalize_project_status(str(args["status"]))
                    if args.get("name"):
                        patch_kwargs["name"] = str(args["name"])[:160]
                    if args.get("description"):
                        patch_kwargs["description"] = str(args["description"])[:4000]
                    if not patch_kwargs:
                        return {"error": "Provide status, name, or description to update."}, False
                    updated = ProjectService.update_project(db, pid, user, ProjectUpdate(**patch_kwargs))
                    return {"id": updated.id, "name": updated.name, "status": updated.status, "description": updated.description[:400]}, True

                if p_act == "add_component":
                    pid = _resolve_user_project_id(db, user, conv, str(args.get("project_id") or ""))
                    comp_name = str(args.get("component_name") or args.get("name") or "")[:160]
                    comp = ProjectService.add_component(
                        db,
                        pid,
                        user,
                        ProjectComponentCreate(
                            name=comp_name,
                            subsystem=str(args.get("subsystem") or "electronics")[:80],
                            quantity=max(1, int(args.get("quantity") or 1)),
                            part_number=str(args.get("part_number") or "")[:120] or None,
                            notes=str(args.get("description") or args.get("notes") or "")[:2000],
                        ),
                    )
                    return {"id": comp.id, "project_id": comp.project_id, "name": comp.name, "subsystem": comp.subsystem, "quantity": comp.quantity}, True

                if p_act == "run_pipeline":
                    pid = _resolve_user_project_id(db, user, conv, str(args.get("project_id") or ""))
                    archetype = str(args.get("archetype") or "custom_gadget").strip()
                    if archetype not in {"smart_wearable", "small_robot", "iot_sensor", "custom_gadget"}:
                        archetype = "custom_gadget"
                    goal = str(args.get("goal") or "Complete full multi-agent hardware engineering pipeline")[:4000]
                    if len(goal) < 5:
                        goal = "Complete full multi-agent hardware engineering pipeline"
                    run_detail = await AgentOrchestratorService.start_workflow(
                        db, user, AgentWorkflowStartRequest(project_id=pid, goal=goal, archetype=archetype)  # type: ignore[arg-type]
                    )
                    return {
                        "run_id": run_detail.id,
                        "project_id": run_detail.project_id,
                        "status": run_detail.status,
                        "task_count": len(run_detail.tasks),
                        "completed_agents": [{"agent": t.agent_id, "status": t.status} for t in run_detail.tasks],
                    }, run_detail.status in {"completed", "awaiting_approval"}

                if p_act == "save_memory":
                    if not conv.project_id:
                        return {"error": "No active project is bound to this conversation."}, False
                    mem = MemoryService.create_memory(
                        db=db,
                        user=user,
                        project_id=conv.project_id,
                        payload=ProjectMemoryCreate(
                            title=str(args.get("name") or args.get("title") or "Agent Note")[:200],
                            content=str(args.get("description") or args.get("content") or "")[:4000],
                            memory_type="design_decision",
                            importance=4,
                            source_conversation_id=conv.id,
                        ),
                    )
                    return {"id": mem.id, "title": mem.title, "saved": True}, True

                if p_act == "search_kb":
                    return _search_engineering_kb(str(args.get("query") or "")), True

            # --- 9. Laptop Control ---
            if name == "laptop_control":
                act = str(args.get("action") or "system_info").lower()
                params = dict(args.get("params") or {})
                res = LaptopControlService.execute(act, params)
                if res.get("image_base64"):
                    saved = WorkspaceService.write_binary_attachment(
                        user_id=user.id,
                        workspace_id=workspace_id,
                        filename="laptop_screenshot.png",
                        base64_data=str(res.pop("image_base64")),
                    )
                    res["path"] = saved["path"]
                    if saved["path"] not in files_changed:
                        files_changed.append(saved["path"])
                    _track_media(saved["path"], "screenshot")
                return res, True

            # --- 10. Companion Growth & Relationship Memory ---
            if name == "companion_memory":
                act = str(args.get("action") or "get_growth_profile").lower()
                if act == "save_person":
                    rel = CompanionService.upsert_relationship(
                        db=db,
                        user=user,
                        person_name=str(args.get("person_name") or ""),
                        relation_role=str(args.get("relation_role") or "friend"),
                        how_to_address=str(args.get("how_to_address") or ""),
                        notes=str(args.get("notes") or ""),
                    )
                    return {
                        "id": rel.id,
                        "person_name": rel.person_name,
                        "relation_role": rel.relation_role,
                        "how_to_address": rel.how_to_address,
                        "respect_level": rel.respect_level,
                        "saved": True,
                    }, True
                if act == "save_lesson":
                    prof = CompanionService.save_lesson(db, user, str(args.get("lesson") or ""))
                    return {
                        "maturity_stage": prof.maturity_stage,
                        "maturity_label": prof.maturity_label,
                        "experience_points": prof.experience_points,
                        "lessons_count": len(prof.learned_lessons_json or []),
                    }, True
                return CompanionService.get_full_state(db, user), True

            # --- 11. PDF Studio (Multi-PDF Merge, Blank-Space Packing, Watermark & Ads) ---
            if name == "pdf_studio":
                res = PdfStudioService.merge_and_pack(
                    user_id=user.id,
                    workspace_id=workspace_id,
                    input_paths=list(args.get("input_paths") or []) or None,
                    output_path=str(args.get("output_path") or "merged_print_ready.pdf"),
                    compact_pack=bool(args.get("compact_pack", True)),
                    watermark_text=str(args.get("watermark_text") or ""),
                    ad_header=str(args.get("ad_header") or ""),
                    ad_footer=str(args.get("ad_footer") or ""),
                    brand_subline=str(args.get("brand_subline") or ""),
                )
                if res.get("path"):
                    if res["path"] not in files_changed:
                        files_changed.append(res["path"])
                    _track_media(res["path"], "pdf_merge")
                return res, True

            # --- 12. YouTube Cut & Paste Video Studio ---
            if name == "video_studio":
                res = await VideoStudioService.apply_action(
                    user_id=user.id,
                    workspace_id=workspace_id,
                    action=str(args.get("action") or "get_project"),
                    project_name=args.get("project_name"),
                    video_urls=list(args.get("video_urls") or []) or None,
                    clips=list(args.get("clips") or []) or None,
                    replace=bool(args.get("replace", False)),
                    clip_index=args.get("clip_index"),
                    clip_id=args.get("clip_id"),
                    start=args.get("start"),
                    end=args.get("end"),
                    label=args.get("label"),
                    split_at=args.get("split_at"),
                    order=list(args.get("order") or []) or None,
                )
                if res.get("path"):
                    if res["path"] not in files_changed:
                        files_changed.append(res["path"])
                    _track_media(res["path"], "video_project")
                return res, True

            return {"error": f"Unknown tool '{name}'"}, False
        except BarbarikError as exc:
            return {"error": exc.message, "code": exc.code}, False
        except Exception as exc:
            return {"error": f"Tool '{name}' error: {exc}"}, False

    @staticmethod
    async def run_agent_stream(
        db: Session,
        user: User,
        conv: Conversation,
        provider: AIProvider,
        system_prompt: str,
        history_turns: List[Dict[str, str]],
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        timeout_seconds: float,
        workspace_id: str,
        attachments: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        plan_state: List[Dict[str, str]] = []
        tool_events: List[Dict[str, Any]] = []
        files_changed: List[str] = []
        media_files: List[Dict[str, str]] = []

        if not provider.supports_tools() or _should_use_direct_fast_stream(user_prompt, attachments):
            yield {"type": "status", "data": {"message": f"Responding quickly ({provider.provider_name})..."}}
            collected: List[str] = []
            final_provider = provider.provider_name
            final_model = provider.default_model()
            final_usage: Dict[str, Any] = {}
            async for chunk in provider.stream(
                AIRequest(
                    prompt=user_prompt,
                    system_prompt=system_prompt,
                    messages=history_turns + [{"role": "user", "content": user_prompt}],
                    attachments=attachments or [],
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout_seconds=timeout_seconds,
                )
            ):
                if chunk.provider:
                    final_provider = chunk.provider
                if chunk.model:
                    final_model = chunk.model
                if chunk.usage:
                    final_usage = chunk.usage
                if chunk.delta:
                    collected.append(chunk.delta)
                    yield {"type": "token", "data": {"delta": chunk.delta, "provider": final_provider, "model": final_model}}
            yield {
                "type": "final",
                "data": {
                    "content": "".join(collected).strip(),
                    "provider": final_provider,
                    "model": final_model,
                    "usage": final_usage,
                    "agent_trace": {
                        "workspace_id": workspace_id,
                        "plan": [],
                        "tool_events": [],
                        "files_changed": [],
                        "media_files": [],
                        "has_index_html": False,
                    },
                },
            }
            return

        tool_messages: List[Dict[str, Any]] = [
            {"role": m["role"], "content": m["content"]}
            for m in history_turns
            if m.get("role") in ("user", "assistant") and m.get("content")
        ]
        if not tool_messages or tool_messages[-1]["role"] != "user" or tool_messages[-1]["content"] != user_prompt:
            tool_messages.append({"role": "user", "content": user_prompt})

        final_content = ""
        final_provider = provider.provider_name
        final_model = provider.default_model()
        final_usage: Dict[str, Any] = {}

        for step_idx in range(AgentBrainService.MAX_AGENT_STEPS):
            yield {
                "type": "status",
                "data": {
                    "message": "Thinking & planning next action..."
                    if step_idx == 0
                    else f"Reasoning after step {step_idx}..."
                },
            }
            try:
                resp = await provider.generate_with_tools(
                    AIRequest(
                        prompt=user_prompt,
                        system_prompt=system_prompt,
                        attachments=(attachments or []) if step_idx == 0 else [],
                        tools=AGENT_TOOLS,
                        tool_messages=tool_messages,
                        temperature=temperature,
                        max_tokens=max(max_tokens, 3072),
                        timeout_seconds=timeout_seconds,
                    )
                )
            except BarbarikError as exc:
                if tool_events:
                    completed_lines = "\n".join(f"- {ev['name']}: {ev['summary']}" for ev in tool_events)
                    final_content = (
                        f"Maine ye actions complete kar diye hain:\n{completed_lines}\n\n"
                        f"Note: Agli step me provider temporary issue aaya ({exc.message})."
                    )
                    break
                raise

            final_provider = resp.provider
            final_model = resp.model
            if resp.usage:
                final_usage = resp.usage

            if not resp.tool_calls:
                final_content = resp.content.strip()
                break

            tool_messages.append(
                {
                    "role": "assistant",
                    "content": resp.content or "",
                    "tool_calls": [
                        {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                        for tc in resp.tool_calls
                    ],
                    "raw": resp.raw_assistant_message,
                }
            )

            for tc in resp.tool_calls:
                yield {"type": "tool_call", "data": {"id": tc.id, "name": tc.name, "arguments": tc.arguments}}
                result_data, ok = await AgentBrainService._execute_tool(
                    db=db,
                    user=user,
                    conv=conv,
                    workspace_id=workspace_id,
                    name=tc.name,
                    args=tc.arguments,
                    plan_state=plan_state,
                    files_changed=files_changed,
                    media_files=media_files,
                )
                if tc.name == "update_plan" and ok:
                    yield {"type": "plan", "data": {"steps": plan_state}}

                summary = _summarize_tool_result(tc.name, result_data, ok)
                event_record = {
                    "id": tc.id,
                    "name": tc.name,
                    "ok": ok,
                    "summary": summary,
                    "arguments": {
                        k: (v[:160] + "..." if isinstance(v, str) and len(v) > 160 else v)
                        for k, v in tc.arguments.items()
                    },
                }
                if tc.name == "laptop_control" and isinstance(result_data, dict) and result_data.get("bridge_required"):
                    event_record["bridge_command"] = result_data.get("command")
                tool_events.append(event_record)
                yield {"type": "tool_result", "data": {**event_record, "result": result_data}}

                serialized = json.dumps(result_data, ensure_ascii=False)
                if len(serialized) > 6000:
                    serialized = serialized[:6000] + "... [truncated]"
                tool_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": serialized,
                    }
                )
        else:
            yield {"type": "status", "data": {"message": "Wrapping up step-by-step summary..."}}
            tool_messages.append(
                {
                    "role": "user",
                    "content": "Summarize everything completed so far and clear next steps for the user.",
                }
            )
            try:
                resp = await provider.generate_with_tools(
                    AIRequest(
                        prompt=user_prompt,
                        system_prompt=system_prompt,
                        tools=[],
                        tool_messages=tool_messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        timeout_seconds=timeout_seconds,
                    )
                )
                final_content = resp.content.strip()
            except BarbarikError:
                final_content = ""

        if not final_content and tool_events:
            completed_lines = "\n".join(f"- {ev['name']}: {ev['summary']}" for ev in tool_events)
            final_content = f"Kaam complete ho gaya:\n{completed_lines}"

        if final_content:
            words = final_content.split(" ")
            chunk_size = 8
            for idx in range(0, len(words), chunk_size):
                piece = " ".join(words[idx : idx + chunk_size])
                if idx + chunk_size < len(words):
                    piece += " "
                yield {"type": "token", "data": {"delta": piece, "provider": final_provider, "model": final_model}}

        ws_info = WorkspaceService.list_files(user.id, workspace_id)
        preview_token: Optional[str] = None
        if ws_info.get("has_index_html") or media_files:
            preview_token = WorkspaceService.create_preview_token(user.id, workspace_id)

        yield {
            "type": "final",
            "data": {
                "content": final_content,
                "provider": final_provider,
                "model": final_model,
                "usage": final_usage,
                "agent_trace": {
                    "workspace_id": workspace_id,
                    "plan": plan_state,
                    "tool_events": tool_events,
                    "files_changed": files_changed,
                    "media_files": media_files,
                    "has_index_html": bool(ws_info.get("has_index_html")),
                    "preview_token": preview_token,
                    "file_count": len(ws_info.get("entries", [])),
                },
            },
        }
