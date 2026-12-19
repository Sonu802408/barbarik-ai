import base64
import json
import math
import re
import sqlite3
import time
import wave
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationError
from app.services.web_knowledge_service import _validate_public_url
from app.services.workspace_service import WorkspaceService

_SECURITY_RULES = [
    ("HARDCODED_SECRET", re.compile(r"(AIza[0-9A-Za-z_\-]{12,}|sk-[0-9A-Za-z_\-]{12,}|AKIA[0-9A-Z]{16})"), "HIGH"),
    ("DANGEROUS_EXEC", re.compile(r"\b(eval|exec)\s*\("), "HIGH"),
    ("SHELL_INJECTION", re.compile(r"subprocess\.\w+\([^)]*shell\s*=\s*True"), "MEDIUM"),
    ("DOM_XSS", re.compile(r"\.(innerHTML|outerHTML)\s*="), "MEDIUM"),
    ("SQL_INTERPOLATION", re.compile(r"(SELECT|INSERT|UPDATE|DELETE)\b[^\n]*(f['\"]|%s|\+\s*\w+)", re.IGNORECASE), "HIGH"),
    ("WEAK_HASH", re.compile(r"hashlib\.(md5|sha1)\("), "LOW"),
]


class _SEOParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self._in_title = False
        self.meta_description = ""
        self.canonical = ""
        self.og_tags: Dict[str, str] = {}
        self.h1: List[str] = []
        self.h2_count = 0
        self._current_h1: List[str] | None = None
        self.img_total = 0
        self.img_with_alt = 0
        self.word_parts: List[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: List[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr = dict(attrs)
        if t in {"script", "style", "noscript"}:
            self._skip += 1
            return
        if t == "title":
            self._in_title = True
        elif t == "meta":
            name = (attr.get("name") or "").lower()
            prop = (attr.get("property") or "").lower()
            content = (attr.get("content") or "").strip()
            if name == "description":
                self.meta_description = content
            elif prop.startswith("og:") and content:
                self.og_tags[prop] = content[:160]
        elif t == "link" and (attr.get("rel") or "").lower() == "canonical":
            self.canonical = (attr.get("href") or "").strip()
        elif t == "h1":
            self._current_h1 = []
        elif t == "h2":
            self.h2_count += 1
        elif t == "img":
            self.img_total += 1
            if (attr.get("alt") or "").strip():
                self.img_with_alt += 1

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"} and self._skip > 0:
            self._skip -= 1
            return
        if t == "title":
            self._in_title = False
        elif t == "h1" and self._current_h1 is not None:
            self.h1.append(" ".join("".join(self._current_h1).split()))
            self._current_h1 = None

    def handle_data(self, data: str) -> None:
        if self._skip > 0:
            return
        if self._in_title:
            self.title += data
        if self._current_h1 is not None:
            self._current_h1.append(data)
        if data.strip():
            self.word_parts.append(data.strip())


class MultimodalResearchService:
    """Academic papers, live weather, SEO audits, SQL sandbox, security scans, PDF reader & media."""

    @staticmethod
    async def academic_search(query: str, max_results: int = 5) -> Dict[str, Any]:
        q = (query or "").strip()
        if not q:
            raise ValidationError("Academic search query cannot be empty.")
        limit = max(1, min(int(max_results or 5), 10))
        papers: List[Dict[str, Any]] = []

        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            # 1. arXiv API (fast, free, structured XML)
            try:
                resp = await client.get(
                    "http://export.arxiv.org/api/query",
                    params={"search_query": f"all:{q}", "start": 0, "max_results": limit},
                )
                if resp.status_code == 200:
                    root = ET.fromstring(resp.text)
                    ns = {"atom": "http://www.w3.org/2005/Atom"}
                    for entry in root.findall("atom:entry", ns)[:limit]:
                        title = " ".join((entry.findtext("atom:title", "", ns) or "").split())
                        summary = " ".join((entry.findtext("atom:summary", "", ns) or "").split())[:350]
                        url = (entry.findtext("atom:id", "", ns) or "").strip()
                        published = (entry.findtext("atom:published", "", ns) or "")[:10]
                        authors = [
                            a.findtext("atom:name", "", ns)
                            for a in entry.findall("atom:author", ns)[:4]
                        ]
                        papers.append(
                            {
                                "source": "arXiv",
                                "title": title,
                                "authors": authors,
                                "published": published,
                                "url": url,
                                "abstract": summary,
                            }
                        )
            except (httpx.HTTPError, ET.ParseError):
                pass

            # 2. Crossref fallback/supplement if fewer than limit
            if len(papers) < limit:
                try:
                    cr = await client.get(
                        "https://api.crossref.org/works",
                        params={"query": q, "rows": limit - len(papers)},
                    )
                    if cr.status_code == 200:
                        items = cr.json().get("message", {}).get("items", [])
                        for item in items:
                            titles = item.get("title") or []
                            if not titles:
                                continue
                            authors = [
                                f"{a.get('given', '')} {a.get('family', '')}".strip()
                                for a in (item.get("author") or [])[:4]
                            ]
                            papers.append(
                                {
                                    "source": "Crossref",
                                    "title": str(titles[0]),
                                    "authors": authors,
                                    "published": str(
                                        (item.get("created", {}).get("date-parts") or [[""]])[0][0]
                                    ),
                                    "url": str(item.get("URL") or ""),
                                    "doi": str(item.get("DOI") or ""),
                                }
                            )
                except (httpx.HTTPError, ValueError):
                    pass

        return {"query": q, "count": len(papers), "papers": papers}

    @staticmethod
    async def weather_and_geo(location: str) -> Dict[str, Any]:
        loc = (location or "").strip()
        if not loc:
            raise ValidationError("Provide a city or location name.")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                geo = await client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": loc, "count": 1, "language": "en", "format": "json"},
                )
                geo_data = geo.json()
                results = geo_data.get("results") or []
                if not results:
                    return {"location": loc, "ok": False, "error": f"Location '{loc}' not found."}
                place = results[0]
                lat, lon = place["latitude"], place["longitude"]

                wx = await client.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m,weather_code",
                        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                        "forecast_days": 3,
                        "timezone": "auto",
                    },
                )
                wx_data = wx.json()
                return {
                    "ok": True,
                    "location": f"{place.get('name')}, {place.get('country', '')}".strip(", "),
                    "latitude": lat,
                    "longitude": lon,
                    "timezone": wx_data.get("timezone"),
                    "current": wx_data.get("current", {}),
                    "daily_3day": wx_data.get("daily", {}),
                }
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            return {"location": loc, "ok": False, "error": f"Weather lookup failed: {exc}"}

    @staticmethod
    async def seo_audit(url: str) -> Dict[str, Any]:
        safe_url = _validate_public_url(url)
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
                resp = await client.get(safe_url, headers={"User-Agent": "BARBARIK-SEO-Auditor/1.0"})
        except httpx.HTTPError as exc:
            return {"url": safe_url, "ok": False, "error": str(exc)}

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        parser = _SEOParser()
        parser.feed(resp.text)
        title = " ".join(parser.title.split())
        words = len(" ".join(parser.word_parts).split())

        issues: List[str] = []
        if not title:
            issues.append("Missing <title> tag.")
        elif len(title) < 20 or len(title) > 65:
            issues.append(f"Title length ({len(title)} chars) outside ideal 20-65 char range.")
        if not parser.meta_description:
            issues.append("Missing meta description.")
        if len(parser.h1) != 1:
            issues.append(f"Expected 1 H1 tag, found {len(parser.h1)}.")
        if parser.img_total > 0 and parser.img_with_alt < parser.img_total:
            issues.append(f"{parser.img_total - parser.img_with_alt} image(s) missing alt text.")

        return {
            "ok": True,
            "url": str(resp.url),
            "status_code": resp.status_code,
            "response_time_ms": elapsed_ms,
            "title": title,
            "title_length": len(title),
            "meta_description": parser.meta_description,
            "meta_description_length": len(parser.meta_description),
            "h1_tags": parser.h1[:5],
            "h2_count": parser.h2_count,
            "word_count": words,
            "canonical": parser.canonical,
            "images_total": parser.img_total,
            "images_with_alt": parser.img_with_alt,
            "open_graph": parser.og_tags,
            "issues": issues,
        }

    @staticmethod
    def analyze_document(user_id: str, workspace_id: str, rel_path: str) -> Dict[str, Any]:
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        target = WorkspaceService._resolve_safe_path(root, rel_path)
        if not target.is_file():
            raise NotFoundError("Document", rel_path)

        suffix = target.suffix.lower()
        if suffix == ".pdf":
            doc = pymupdf.open(str(target))
            pages_text: List[Dict[str, Any]] = []
            total_chars = 0
            for idx, page in enumerate(doc):
                txt = page.get_text("text").strip()
                pages_text.append({"page": idx + 1, "text": txt[:2500]})
                total_chars += len(txt)
                if total_chars >= 12000:
                    break
            return {
                "path": target.relative_to(root).as_posix(),
                "type": "pdf",
                "page_count": len(doc),
                "extracted_pages": pages_text,
            }

        text = target.read_text(encoding="utf-8", errors="replace")
        return {
            "path": target.relative_to(root).as_posix(),
            "type": suffix.lstrip(".") or "text",
            "line_count": len(text.splitlines()),
            "char_count": len(text),
            "content_preview": text[:10000],
        }

    @staticmethod
    def run_sql_sandbox(
        user_id: str,
        workspace_id: str,
        sql: str,
        db_name: str = "workspace.db",
    ) -> Dict[str, Any]:
        query = (sql or "").strip()
        if not query:
            raise ValidationError("SQL query cannot be empty.")
        clean_db = re.sub(r"[^a-zA-Z0-9_.-]", "_", db_name.strip() or "workspace.db")
        if not clean_db.endswith(".db"):
            clean_db += ".db"
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        db_path = WorkspaceService._resolve_safe_path(root, clean_db)

        conn = sqlite3.connect(str(db_path))
        try:
            cur = conn.cursor()
            statements = [s.strip() for s in query.split(";") if s.strip()]
            last_rows: List[List[Any]] = []
            columns: List[str] = []
            rows_affected = 0

            if len(statements) > 1:
                cur.executescript(query)
                conn.commit()
                # Also run last SELECT if present
                if statements[-1].lower().startswith(("select", "pragma", "explain", "with")):
                    cur.execute(statements[-1])
                    columns = [d[0] for d in (cur.description or [])]
                    last_rows = [list(r) for r in cur.fetchmany(100)]
            else:
                cur.execute(query)
                if cur.description:
                    columns = [d[0] for d in cur.description]
                    last_rows = [list(r) for r in cur.fetchmany(100)]
                else:
                    conn.commit()
                    rows_affected = cur.rowcount

            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall()
            ]
            return {
                "db_file": clean_db,
                "columns": columns,
                "rows": last_rows,
                "row_count": len(last_rows),
                "rows_affected": rows_affected,
                "tables": tables,
            }
        except sqlite3.Error as exc:
            raise ValidationError(f"SQL error: {exc}") from exc
        finally:
            conn.close()

    @staticmethod
    def security_scan(user_id: str, workspace_id: str, rel_path: str = ".") -> Dict[str, Any]:
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        base = WorkspaceService._resolve_safe_path(root, rel_path)
        files = [base] if base.is_file() else sorted(base.rglob("*"))
        findings: List[Dict[str, Any]] = []
        scanned = 0

        for item in files:
            if not item.is_file():
                continue
            if any(p in {"node_modules", ".git", "__pycache__", ".venv"} for p in item.parts):
                continue
            if item.suffix.lower() in {".png", ".jpg", ".jpeg", ".wav", ".db", ".pdf", ".stl"}:
                continue
            scanned += 1
            rel = item.relative_to(root).as_posix()
            for line_no, line in enumerate(item.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                for rule_id, pat, severity in _SECURITY_RULES:
                    if pat.search(line):
                        findings.append(
                            {
                                "file": rel,
                                "line": line_no,
                                "rule": rule_id,
                                "severity": severity,
                                "snippet": line.strip()[:140],
                            }
                        )
                        if len(findings) >= 50:
                            return {"scanned_files": scanned, "findings": findings, "truncated": True}

        return {"scanned_files": scanned, "findings": findings, "truncated": False}

    @staticmethod
    async def test_api_endpoint(
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        body: Any = None,
    ) -> Dict[str, Any]:
        safe_url = _validate_public_url(url)
        verb = (method or "GET").strip().upper()
        if verb not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}:
            raise ValidationError(f"Unsupported HTTP method '{verb}'.")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
                kwargs: Dict[str, Any] = {"headers": headers or {}}
                if body is not None and verb in {"POST", "PUT", "PATCH"}:
                    if isinstance(body, (dict, list)):
                        kwargs["json"] = body
                    else:
                        kwargs["content"] = str(body)
                resp = await client.request(verb, safe_url, **kwargs)
        except httpx.HTTPError as exc:
            return {"ok": False, "url": safe_url, "error": str(exc)}

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": resp.status_code < 400,
            "method": verb,
            "url": str(resp.url),
            "status_code": resp.status_code,
            "latency_ms": elapsed_ms,
            "content_type": resp.headers.get("content-type", ""),
            "body_preview": resp.text[:4000],
        }

    @staticmethod
    async def media_and_3d(
        user_id: str,
        workspace_id: str,
        action: str,
        spec: Dict[str, Any],
        output_path: str = "",
    ) -> Dict[str, Any]:
        act = (action or "").strip().lower()
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)

        if act == "image_generate":
            rel = output_path.strip() or "generated_image.png"
            target = WorkspaceService._resolve_safe_path(root, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            prompt_text = str(spec.get("prompt") or "BARBARIK AI Visual").strip()

            # Try Gemini Imagen if API key configured and user requested AI image
            settings = get_settings()
            if settings.AI_PROVIDER.strip().lower() == "gemini" and settings.GEMINI_API_KEY.strip():
                try:
                    url = "https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict"
                    async with httpx.AsyncClient(timeout=25.0) as client:
                        resp = await client.post(
                            url,
                            headers={"x-goog-api-key": settings.GEMINI_API_KEY.strip()},
                            json={
                                "instances": [{"prompt": prompt_text}],
                                "parameters": {"sampleCount": 1},
                            },
                        )
                    if resp.status_code == 200:
                        preds = resp.json().get("predictions") or []
                        b64 = preds[0].get("bytesBase64Encoded") if preds else None
                        if b64:
                            target.write_bytes(base64.b64decode(b64))
                            return {
                                "action": act,
                                "engine": "gemini_imagen",
                                "path": target.relative_to(root).as_posix(),
                                "preview_token": WorkspaceService.create_preview_token(user_id, workspace_id),
                            }
                except Exception:
                    pass

            # Deterministic Pillow graphic / poster generator fallback
            width = max(256, min(int(spec.get("width") or 1024), 1920))
            height = max(256, min(int(spec.get("height") or 640), 1080))
            bg_color = str(spec.get("background") or "#0f172a")
            accent = str(spec.get("accent") or "#38bdf8")
            img = Image.new("RGB", (width, height), bg_color)
            draw = ImageDraw.Draw(img)
            draw.rectangle([24, 24, width - 24, height - 24], outline=accent, width=4)
            draw.text((56, 64), "BARBARIK AI STUDIO", fill=accent)
            wrapped = [prompt_text[i : i + 54] for i in range(0, min(len(prompt_text), 240), 54)]
            y = 130
            for line in wrapped:
                draw.text((56, y), line, fill="#f8fafc")
                y += 32
            img.save(target, format="PNG")
            return {
                "action": act,
                "engine": "pillow_graphic",
                "path": target.relative_to(root).as_posix(),
                "width": width,
                "height": height,
                "preview_token": WorkspaceService.create_preview_token(user_id, workspace_id),
            }

        if act == "image_edit":
            src_rel = str(spec.get("source_path") or "").strip()
            if not src_rel:
                raise ValidationError("Provide spec.source_path for image_edit.")
            src = WorkspaceService._resolve_safe_path(root, src_rel)
            if not src.is_file():
                raise NotFoundError("Source image", src_rel)
            dst_rel = output_path.strip() or f"edited_{src.name}"
            dst = WorkspaceService._resolve_safe_path(root, dst_rel)
            dst.parent.mkdir(parents=True, exist_ok=True)

            img = Image.open(src)
            op = str(spec.get("operation") or "resize").lower()
            if op == "resize":
                w = int(spec.get("width") or max(64, img.width // 2))
                h = int(spec.get("height") or max(64, img.height // 2))
                img = img.resize((w, h))
            elif op == "rotate":
                img = img.rotate(float(spec.get("angle") or 90), expand=True)
            elif op == "grayscale":
                img = ImageOps.grayscale(img)
            elif op == "blur":
                img = img.filter(ImageFilter.GaussianBlur(radius=float(spec.get("radius") or 3.0)))
            elif op == "crop":
                box = (
                    int(spec.get("left") or 0),
                    int(spec.get("top") or 0),
                    int(spec.get("right") or img.width),
                    int(spec.get("bottom") or img.height),
                )
                img = img.crop(box)
            img.save(dst)
            return {
                "action": act,
                "operation": op,
                "path": dst.relative_to(root).as_posix(),
                "size": list(img.size),
                "preview_token": WorkspaceService.create_preview_token(user_id, workspace_id),
            }

        if act == "wav_audio":
            rel = output_path.strip() or "sound_output.wav"
            if not rel.lower().endswith(".wav"):
                rel += ".wav"
            target = WorkspaceService._resolve_safe_path(root, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            sample_rate = 44100
            notes = spec.get("frequencies_hz") or [440.0, 554.37, 659.25]
            dur_each = max(0.08, min(float(spec.get("note_duration_s") or 0.35), 3.0))
            samples_all: List[np.ndarray] = []
            for freq in notes[:24]:
                t = np.linspace(0, dur_each, int(sample_rate * dur_each), endpoint=False)
                env = np.minimum(1.0, np.minimum(t / 0.02, (dur_each - t) / 0.03))
                wave_arr = 0.45 * np.sin(2.0 * math.pi * float(freq) * t) * env
                samples_all.append(wave_arr)
            pcm = (np.concatenate(samples_all) * 32767).astype(np.int16)
            with wave.open(str(target), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(pcm.tobytes())
            return {
                "action": act,
                "path": target.relative_to(root).as_posix(),
                "duration_seconds": round(len(notes[:24]) * dur_each, 2),
                "preview_token": WorkspaceService.create_preview_token(user_id, workspace_id),
            }

        if act == "model_3d":
            from app.services.cad_geometry_service import (
                _make_box_mesh,
                _make_cylinder_mesh,
                _make_gear_mesh,
                _make_ring_mesh,
                _make_sphere_mesh,
                _merge_meshes,
            )

            shape = str(spec.get("shape") or "box").lower().strip()
            w = max(0.2, float(spec.get("width") or 2.0))
            h = max(0.2, float(spec.get("height") or 1.2))
            d = max(0.2, float(spec.get("depth") or 1.5))
            rel = output_path.strip() or f"{shape}_model.obj"
            if not rel.lower().endswith((".obj", ".stl")):
                rel += ".obj"
            target = WorkspaceService._resolve_safe_path(root, rel)
            target.parent.mkdir(parents=True, exist_ok=True)

            def _make_cone(radius: float, height: float, top_radius: float = 0.0, segs: int = 28, cy: float = 0.0):
                rb = max(radius, 0.1)
                rt = max(top_radius, 0.0)
                hy = max(height, 0.1) / 2.0
                angles = np.linspace(0, 2 * math.pi, segs, endpoint=False)
                verts_l: List[List[float]] = []
                for a in angles:
                    verts_l.append([rb * math.cos(a), cy - hy, rb * math.sin(a)])
                for a in angles:
                    verts_l.append([rt * math.cos(a), cy + hy, rt * math.sin(a)])
                bc = len(verts_l)
                verts_l.append([0.0, cy - hy, 0.0])
                tc = len(verts_l)
                verts_l.append([0.0, cy + hy, 0.0])
                faces_l: List[List[int]] = []
                for i in range(segs):
                    n = (i + 1) % segs
                    faces_l.append([i, segs + n, segs + i])
                    faces_l.append([i, n, segs + n])
                    faces_l.append([bc, i, n])
                    if rt > 0.01:
                        faces_l.append([tc, segs + n, segs + i])
                return np.array(verts_l, dtype=np.float32), np.array(faces_l, dtype=np.int32)

            def _make_torus(major_r: float, tube_r: float, segs: int = 28, tube_segs: int = 14):
                verts_l: List[List[float]] = []
                faces_l: List[List[int]] = []
                for i in range(segs):
                    u = 2.0 * math.pi * i / segs
                    cu, su = math.cos(u), math.sin(u)
                    for j in range(tube_segs):
                        v = 2.0 * math.pi * j / tube_segs
                        r_xy = major_r + tube_r * math.cos(v)
                        verts_l.append([r_xy * cu, tube_r * math.sin(v), r_xy * su])
                for i in range(segs):
                    ni = (i + 1) % segs
                    for j in range(tube_segs):
                        nj = (j + 1) % tube_segs
                        a = i * tube_segs + j
                        b = ni * tube_segs + j
                        c = ni * tube_segs + nj
                        d_i = i * tube_segs + nj
                        faces_l.append([a, b, c])
                        faces_l.append([a, c, d_i])
                return np.array(verts_l, dtype=np.float32), np.array(faces_l, dtype=np.int32)

            def _shape_mesh(kind: str, sw: float, sh: float, sd: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0):
                if kind in {"cylinder", "tube", "shaft", "column"}:
                    return _make_cylinder_mesh(max(sw, sd) / 2.0, sh, segments=28, cx=cx, cy=cy, cz=cz)
                if kind in {"sphere", "orb", "dome", "ball"}:
                    sv, sf = _make_sphere_mesh(max(sw, sh, sd) / 2.0, segs=24, rings=16)
                    sv = sv + np.array([cx, cy, cz], dtype=np.float32)
                    return sv, sf
                if kind in {"cone", "pyramid"}:
                    segs = 4 if kind == "pyramid" else 28
                    return _make_cone(max(sw, sd) / 2.0, sh, top_radius=0.0, segs=segs, cy=cy)
                if kind in {"torus", "donut"}:
                    tv, tf = _make_torus(max(sw, sd) * 0.35, min(sh, sw) * 0.16)
                    return tv + np.array([cx, cy, cz], dtype=np.float32), tf
                if kind in {"ring", "bearing", "washer"}:
                    r_out = max(sw, sd) / 2.0
                    return _make_ring_mesh(r_out, r_out * 0.55, sh, segments=28, cx=cx, cy=cy, cz=cz)
                if kind == "gear":
                    gv, gf = _make_gear_mesh(max(sw, sd), sh, int(spec.get("teeth") or 16), max(sw, sd) * 0.25)
                    return gv + np.array([cx, cy, cz], dtype=np.float32), gf
                if kind in {"lamp", "night_lamp", "desk_lamp"}:
                    base_r = max(sw, sd) * 0.42
                    base_h = sh * 0.14
                    stem_h = sh * 0.42
                    shade_h = sh * 0.44
                    p1 = _make_cylinder_mesh(base_r, base_h, segments=28, cy=-sh / 2 + base_h / 2)
                    p2 = _make_cylinder_mesh(base_r * 0.18, stem_h, segments=20, cy=-sh / 2 + base_h + stem_h / 2)
                    p3 = _make_cone(base_r * 1.15, shade_h, top_radius=base_r * 0.55, segs=28, cy=sh / 2 - shade_h / 2)
                    return _merge_meshes([p1, p2, p3])
                if kind in {"enclosure", "case", "housing"}:
                    wall = min(sw, sh, sd) * 0.12
                    bot = _make_box_mesh(sw, wall, sd, cx, cy - sh / 2 + wall / 2, cz)
                    w_l = _make_box_mesh(wall, sh, sd, cx - sw / 2 + wall / 2, cy, cz)
                    w_r = _make_box_mesh(wall, sh, sd, cx + sw / 2 - wall / 2, cy, cz)
                    w_f = _make_box_mesh(sw, sh, wall, cx, cy, cz + sd / 2 - wall / 2)
                    w_b = _make_box_mesh(sw, sh, wall, cx, cy, cz - sd / 2 + wall / 2)
                    return _merge_meshes([bot, w_l, w_r, w_f, w_b])
                return _make_box_mesh(sw, sh, sd, cx, cy, cz)

            custom_parts = spec.get("parts")
            if isinstance(custom_parts, list) and custom_parts:
                mesh_parts = []
                for p in custom_parts[:24]:
                    if not isinstance(p, dict):
                        continue
                    pos = p.get("position") or [0.0, 0.0, 0.0]
                    mesh_parts.append(
                        _shape_mesh(
                            str(p.get("shape") or "box").lower(),
                            float(p.get("width") or 1.0),
                            float(p.get("height") or 1.0),
                            float(p.get("depth") or 1.0),
                            float(pos[0]),
                            float(pos[1]),
                            float(pos[2]),
                        )
                    )
                verts, faces = _merge_meshes(mesh_parts) if mesh_parts else _shape_mesh(shape, w, h, d)
            else:
                verts, faces = _shape_mesh(shape, w, h, d)

            if rel.lower().endswith(".stl"):
                stl_lines = [f"solid barbarik_{shape}"]
                for f_idx in faces:
                    v0, v1, v2 = verts[f_idx[0]], verts[f_idx[1]], verts[f_idx[2]]
                    n = np.cross(v1 - v0, v2 - v0)
                    norm = float(np.linalg.norm(n))
                    if norm > 1e-8:
                        n = n / norm
                    stl_lines.append(f"  facet normal {n[0]:.5f} {n[1]:.5f} {n[2]:.5f}")
                    stl_lines.append("    outer loop")
                    stl_lines.append(f"      vertex {v0[0]:.5f} {v0[1]:.5f} {v0[2]:.5f}")
                    stl_lines.append(f"      vertex {v1[0]:.5f} {v1[1]:.5f} {v1[2]:.5f}")
                    stl_lines.append(f"      vertex {v2[0]:.5f} {v2[1]:.5f} {v2[2]:.5f}")
                    stl_lines.append("    endloop")
                    stl_lines.append("  endfacet")
                stl_lines.append(f"endsolid barbarik_{shape}")
                target.write_text("\n".join(stl_lines) + "\n", encoding="utf-8")
            else:
                obj_lines = [f"# BARBARIK AI Parametric 3D {shape}", f"o {shape}_model"]
                for vx, vy, vz in verts:
                    obj_lines.append(f"v {vx:.5f} {vy:.5f} {vz:.5f}")
                for a, b, c in faces:
                    obj_lines.append(f"f {int(a) + 1} {int(b) + 1} {int(c) + 1}")
                target.write_text("\n".join(obj_lines) + "\n", encoding="utf-8")

            return {
                "action": act,
                "shape": shape,
                "dimensions": [w, h, d],
                "vertex_count": int(len(verts)),
                "face_count": int(len(faces)),
                "path": target.relative_to(root).as_posix(),
                "preview_token": WorkspaceService.create_preview_token(user_id, workspace_id),
            }

        raise ValidationError("Unsupported media_and_3d action. Use: image_generate, image_edit, wav_audio, model_3d.")
