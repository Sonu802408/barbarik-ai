import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pymupdf

from app.core.exceptions import ValidationError
from app.services.workspace_service import WorkspaceService

_NAT_SORT_RE = re.compile(r"(\d+)")


def _natural_sort_key(text: str) -> List[Any]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in _NAT_SORT_RE.split(text)]


def _detect_content_bbox(page: pymupdf.Page, pad: float = 6.0) -> Optional[pymupdf.Rect]:
    """Compute tight bounding box around all text, images, and vector drawings on a page."""
    rects: List[pymupdf.Rect] = []
    page_rect = page.rect

    try:
        for blk in page.get_text("blocks") or []:
            # (x0, y0, x1, y1, text, block_no, block_type)
            if len(blk) >= 5:
                btype = blk[6] if len(blk) >= 7 else 0
                txt = str(blk[4] or "").strip()
                if btype == 1 or txt:
                    r = pymupdf.Rect(blk[0], blk[1], blk[2], blk[3])
                    if r.width > 0.5 and r.height > 0.5:
                        rects.append(r)
    except Exception:
        pass

    try:
        for img in page.get_images(full=True) or []:
            xref = img[0]
            for r in page.get_image_rects(xref) or []:
                if r.width > 1 and r.height > 1:
                    rects.append(r)
    except Exception:
        pass

    try:
        for dr in page.get_drawings() or []:
            r = dr.get("rect")
            if r is not None:
                rr = pymupdf.Rect(r)
                # Ignore full-page white background fills
                if (
                    rr.width > 0.5
                    and rr.height > 0.5
                    and not (rr.width >= page_rect.width * 0.96 and rr.height >= page_rect.height * 0.96)
                ):
                    rects.append(rr)
    except Exception:
        pass

    if not rects:
        return None

    merged = pymupdf.Rect(rects[0])
    for r in rects[1:]:
        merged |= r

    merged = pymupdf.Rect(
        max(page_rect.x0, merged.x0 - pad),
        max(page_rect.y0, merged.y0 - pad),
        min(page_rect.x1, merged.x1 + pad),
        min(page_rect.y1, merged.y1 + pad),
    )
    if merged.width < 4 or merged.height < 4:
        return None
    return merged


def _safe_pdf_text(text: str) -> str:
    return (
        (text or "")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .strip()
    )


def _apply_watermark_and_ads(
    doc: pymupdf.Document,
    watermark_text: str,
    ad_header: str,
    ad_footer: str,
    brand_subline: str = "",
) -> None:
    total = len(doc)
    wm = _safe_pdf_text(watermark_text)
    hdr = _safe_pdf_text(ad_header)
    ftr = _safe_pdf_text(ad_footer)
    sub = _safe_pdf_text(brand_subline)

    for idx, page in enumerate(doc, start=1):
        pr = page.rect

        # 1. Diagonal semi-transparent watermark centered on page
        if wm:
            cx, cy = pr.width / 2.0, pr.height / 2.0
            font_size = max(24.0, min(46.0, 520.0 / max(len(wm), 6)))
            tw = pymupdf.get_text_length(wm, fontname="helv", fontsize=font_size)
            pos = pymupdf.Point(cx - tw / 2.0, cy + font_size * 0.32)
            mat = pymupdf.Matrix(-34)
            page.insert_text(
                pos,
                wm,
                fontname="helv",
                fontsize=font_size,
                color=(0.18, 0.27, 0.45),
                fill_opacity=0.14,
                morph=(pymupdf.Point(cx, cy), mat),
                overlay=True,
            )

        # 2. Top Advertisement / Coaching Header Strip
        if hdr:
            bar = pymupdf.Rect(20, 10, pr.width - 20, 34)
            page.draw_rect(bar, color=(0.12, 0.35, 0.65), fill=(0.93, 0.96, 1.0), width=0.8, overlay=True)
            page.insert_text(
                pymupdf.Point(28, 25),
                hdr[:95],
                fontname="helv",
                fontsize=10.5,
                color=(0.07, 0.22, 0.48),
                overlay=True,
            )
            if sub:
                sub_len = pymupdf.get_text_length(sub[:45], fontname="helv", fontsize=8.5)
                page.insert_text(
                    pymupdf.Point(max(pr.width - 28 - sub_len, 260), 24.5),
                    sub[:45],
                    fontname="helv",
                    fontsize=8.5,
                    color=(0.22, 0.32, 0.48),
                    overlay=True,
                )

        # 3. Bottom Advertisement Banner + Page Counter
        if ftr:
            fbar = pymupdf.Rect(20, pr.height - 34, pr.width - 20, pr.height - 10)
            page.draw_rect(fbar, color=(0.75, 0.55, 0.12), fill=(1.0, 0.98, 0.92), width=0.8, overlay=True)
            page.insert_text(
                pymupdf.Point(28, pr.height - 18.5),
                ftr[:88],
                fontname="helv",
                fontsize=9.5,
                color=(0.45, 0.28, 0.02),
                overlay=True,
            )
        page_tag = f"Page {idx} / {total}"
        tag_len = pymupdf.get_text_length(page_tag, fontname="helv", fontsize=8.5)
        page.insert_text(
            pymupdf.Point(pr.width - 28 - tag_len, pr.height - 18.5),
            page_tag,
            fontname="helv",
            fontsize=8.5,
            color=(0.3, 0.35, 0.42),
            overlay=True,
        )


class PdfStudioService:
    """High-accuracy PyMuPDF merger with blank-space trimming, A4 compact packing, watermarks & ads."""

    @staticmethod
    def merge_and_pack(
        user_id: str,
        workspace_id: str,
        input_paths: Optional[List[str]] = None,
        output_path: str = "merged_print_ready.pdf",
        compact_pack: bool = True,
        watermark_text: str = "",
        ad_header: str = "",
        ad_footer: str = "",
        brand_subline: str = "",
    ) -> Dict[str, Any]:
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)

        out_rel = (output_path or "merged_print_ready.pdf").strip()
        if not out_rel.lower().endswith(".pdf"):
            out_rel += ".pdf"
        out_file = WorkspaceService._resolve_safe_path(root, out_rel)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_rel_posix = out_file.relative_to(root).as_posix()

        resolved_inputs: List[Path] = []
        if input_paths:
            for raw in input_paths:
                p = WorkspaceService._resolve_safe_path(root, raw)
                if not p.is_file() and (root / "uploads" / Path(raw).name).is_file():
                    p = WorkspaceService._resolve_safe_path(root, f"uploads/{Path(raw).name}")
                if p.is_file() and p.suffix.lower() == ".pdf" and p != out_file:
                    resolved_inputs.append(p)
        else:
            uploads_dir = root / "uploads"
            pool = list(uploads_dir.rglob("*.pdf")) if uploads_dir.is_dir() else []
            if not pool:
                pool = [p for p in root.rglob("*.pdf") if p != out_file]
            resolved_inputs = sorted(
                [p for p in pool if p.is_file() and p != out_file],
                key=lambda p: _natural_sort_key(p.name),
            )

        if not resolved_inputs:
            raise ValidationError(
                "Koi PDF file nahi mili. Pehle attach icon se apni PDF files upload karein."
            )

        a4_w, a4_h = 595.0, 842.0
        margin_x = 24.0
        top_margin = 44.0 if (ad_header or "").strip() else 24.0
        bottom_margin = 44.0 if (ad_footer or "").strip() else 24.0
        usable_w = a4_w - 2 * margin_x
        usable_h = a4_h - top_margin - bottom_margin
        block_gap = 10.0

        dest_doc = pymupdf.open()
        source_pages_total = 0
        blank_pages_skipped = 0
        blocks_placed = 0

        cur_page: Optional[pymupdf.Page] = None
        cursor_y = top_margin

        def _new_page() -> Tuple[pymupdf.Page, float]:
            pg = dest_doc.new_page(width=a4_w, height=a4_h)
            return pg, top_margin

        for pdf_path in resolved_inputs:
            src_doc = pymupdf.open(str(pdf_path))
            try:
                for page_idx in range(len(src_doc)):
                    source_pages_total += 1
                    src_page = src_doc[page_idx]

                    if not compact_pack:
                        cur_page, cursor_y = _new_page()
                        target_rect = pymupdf.Rect(margin_x, top_margin, a4_w - margin_x, a4_h - bottom_margin)
                        cur_page.show_pdf_page(target_rect, src_doc, page_idx, keep_proportion=True)
                        blocks_placed += 1
                        continue

                    bbox = _detect_content_bbox(src_page, pad=6.0)
                    if bbox is None:
                        blank_pages_skipped += 1
                        continue

                    bw = max(bbox.width, 1.0)
                    bh = max(bbox.height, 1.0)
                    # Fit cleanly within usable width and max single-page height while never upscaling needlessly
                    scale = min(1.0, usable_w / bw, usable_h / bh)
                    draw_w = bw * scale
                    draw_h = bh * scale

                    if cur_page is None:
                        cur_page, cursor_y = _new_page()
                    elif cursor_y + draw_h > a4_h - bottom_margin:
                        cur_page, cursor_y = _new_page()
                    elif cursor_y > top_margin + 2.0:
                        # Subtle divider rule between stacked blocks on same sheet
                        div_y = cursor_y - block_gap / 2.0
                        cur_page.draw_line(
                            pymupdf.Point(margin_x, div_y),
                            pymupdf.Point(a4_w - margin_x, div_y),
                            color=(0.82, 0.85, 0.9),
                            width=0.5,
                        )

                    x_offset = margin_x + max(0.0, (usable_w - draw_w) / 2.0)
                    dest_rect = pymupdf.Rect(x_offset, cursor_y, x_offset + draw_w, cursor_y + draw_h)
                    cur_page.show_pdf_page(dest_rect, src_doc, page_idx, clip=bbox, keep_proportion=True)
                    cursor_y += draw_h + block_gap
                    blocks_placed += 1
            finally:
                src_doc.close()

        if len(dest_doc) == 0:
            raise ValidationError("Uploaded PDFs contained no printable content.")

        _apply_watermark_and_ads(
            dest_doc,
            watermark_text=watermark_text,
            ad_header=ad_header,
            ad_footer=ad_footer,
            brand_subline=brand_subline,
        )
        dest_doc.save(str(out_file), deflate=True, garbage=3)
        output_pages_total = len(dest_doc)
        dest_doc.close()

        pages_saved = max(0, source_pages_total - output_pages_total)
        space_saved_pct = (
            round((pages_saved / source_pages_total) * 100.0, 1) if source_pages_total > 0 else 0.0
        )

        return {
            "action": "merge_and_pack",
            "path": out_rel_posix,
            "source_files_count": len(resolved_inputs),
            "source_files": [p.relative_to(root).as_posix() for p in resolved_inputs],
            "source_pages_total": source_pages_total,
            "blank_pages_skipped": blank_pages_skipped,
            "blocks_packed": blocks_placed,
            "output_pages_total": output_pages_total,
            "pages_saved": pages_saved,
            "space_saved_percent": space_saved_pct,
            "compact_pack": compact_pack,
            "watermark_applied": watermark_text.strip() or None,
            "ad_applied": bool((ad_header or "").strip() or (ad_footer or "").strip()),
            "preview_token": WorkspaceService.create_preview_token(user_id, workspace_id),
        }
