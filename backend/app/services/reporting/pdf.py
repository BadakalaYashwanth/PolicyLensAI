"""ReportLab PDF rendering (Step 10 §3).

Renders a ReportData snapshot (saved analysis rows only) into a
professionally formatted multi-page PDF: cover page, headers/footers,
page numbers ("Page X of Y"), tables, wrapped long clauses, and the
PolicyLens AI visual identity (deep-blue accent matching the web UI).

Fonts: DejaVu Sans is registered when available (full Unicode incl.
₹). Without it we fall back to Helvetica and transliterate ₹ -> Rs.
(evidence wording otherwise preserved verbatim).
"""

import os
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.services.reporting.data import (
    NOT_FOUND_LABEL,
    PRIORITY_LABELS,
    VALIDATION_LABELS,
    ReportData,
    executive_summary,
)

PRIMARY = colors.HexColor("#14508C")
ACCENT = colors.HexColor("#1B6AC9")
INK = colors.HexColor("#1A2733")
MUTED = colors.HexColor("#5A6B7B")
LIGHT_BG = colors.HexColor("#F2F6FB")
BORDER = colors.HexColor("#D7E3F0")
GREEN = colors.HexColor("#177245")
AMBER = colors.HexColor("#9A6A12")
RED = colors.HexColor("#B3261E")

_FONT_DIRS = [
    os.environ.get("POLICYLENS_FONT_DIR", ""),
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/TTF",
    "/usr/share/fonts/truetype",
]
_unicode_ok = False


def _register_fonts() -> bool:
    global _unicode_ok
    if _unicode_ok:
        return True
    for directory in _FONT_DIRS:
        if not directory:
            continue
        regular = os.path.join(directory, "DejaVuSans.ttf")
        bold = os.path.join(directory, "DejaVuSans-Bold.ttf")
        if os.path.exists(regular) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("PLSans", regular))
                pdfmetrics.registerFont(TTFont("PLSans-Bold", bold))
                oblique = os.path.join(directory, "DejaVuSans-Oblique.ttf")
                if os.path.exists(oblique):
                    pdfmetrics.registerFont(TTFont("PLSans-Oblique", oblique))
                else:
                    pdfmetrics.registerFont(TTFont("PLSans-Oblique", regular))
                pdfmetrics.registerFontFamily(
                    "PLSans", normal="PLSans", bold="PLSans-Bold", italic="PLSans-Oblique"
                )
                _unicode_ok = True
                return True
            except Exception:
                continue
    return False


def _font() -> str:
    return "PLSans" if _register_fonts() else "Helvetica"


def _bold() -> str:
    return "PLSans-Bold" if _unicode_ok else "Helvetica-Bold"


def _italic() -> str:
    return "PLSans-Oblique" if _unicode_ok else "Helvetica-Oblique"


def _text(value) -> str:
    """Escape for ReportLab markup; transliterate ₹ only on Helvetica."""
    text = "" if value is None else str(value)
    if not _unicode_ok:
        text = text.replace("₹", "Rs. ")
    return escape(text)


def _styles():
    ss = getSampleStyleSheet()
    base = _font()
    bold = _bold()
    return {
        "cover_title": ParagraphStyle("cover_title", parent=ss["Normal"], fontName=bold, fontSize=26, leading=32, textColor=PRIMARY),
        "cover_sub": ParagraphStyle("cover_sub", parent=ss["Normal"], fontName=base, fontSize=13, leading=18, textColor=MUTED),
        "h1": ParagraphStyle("h1", parent=ss["Normal"], fontName=bold, fontSize=15, leading=19, textColor=PRIMARY, spaceBefore=16, spaceAfter=8, keepWithNext=1),
        "h2": ParagraphStyle("h2", parent=ss["Normal"], fontName=bold, fontSize=11.5, leading=15, textColor=INK, spaceBefore=10, spaceAfter=4, keepWithNext=1),
        "body": ParagraphStyle("body", parent=ss["Normal"], fontName=base, fontSize=10, leading=14.5, textColor=INK, spaceAfter=6, alignment=TA_LEFT),
        "small": ParagraphStyle("small", parent=ss["Normal"], fontName=base, fontSize=8.5, leading=12, textColor=MUTED, spaceAfter=4),
        "bullet": ParagraphStyle("bullet", parent=ss["Normal"], fontName=base, fontSize=10, leading=14.5, textColor=INK, leftIndent=14, bulletIndent=4, spaceAfter=4),
        "quote": ParagraphStyle("quote", parent=ss["Normal"], fontName=_italic(), fontSize=9.5, leading=13.5, textColor=INK),
        "quote_long": ParagraphStyle("quote_long", parent=ss["Normal"], fontName=_italic(), fontSize=9.5, leading=13.5, textColor=INK, leftIndent=6, borderPadding=(0, 0, 0), spaceAfter=4),
        "cell": ParagraphStyle("cell", parent=ss["Normal"], fontName=base, fontSize=9.5, leading=13, textColor=INK),
        "cell_bold": ParagraphStyle("cell_bold", parent=ss["Normal"], fontName=bold, fontSize=9.5, leading=13, textColor=INK),
        "cell_head": ParagraphStyle("cell_head", parent=ss["Normal"], fontName=bold, fontSize=9.5, leading=13, textColor=colors.white),
        "finding_title": ParagraphStyle("finding_title", parent=ss["Normal"], fontName=bold, fontSize=10.5, leading=14, textColor=INK, spaceBefore=8, spaceAfter=2, keepWithNext=1),
    }


def _validation_label(status: str | None) -> str:
    return VALIDATION_LABELS.get(status or "", status or "Requires review")


def _validation_color(status: str | None):
    return {
        "verified": GREEN,
        "partially_supported": AMBER,
        "conflicting": RED,
    }.get(status or "", AMBER)


def _excerpt_flowable(text: str, styles):
    """Boxed quote for normal excerpts; a plain (page-splittable)
    Paragraph for very long clauses — a single table cell taller than
    the frame cannot split and would fail layout."""
    if len(text) > 900:
        return Paragraph(_text(text), styles["quote_long"])
    return _quote_table(text, styles)


def _quote_table(text: str, styles) -> Table:
    inner = [[Paragraph(_text(text), styles["quote"])]]
    t = Table(inner, colWidths=[170 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _finding_block(f, styles, *, impact_label: str) -> list:
    parts = []
    title_bits = [_text(f.title)]
    if f.priority:
        title_bits.append(
            f'<font color="#14508C">[{_text(PRIORITY_LABELS.get(f.priority, f.priority))} priority]</font>'
        )
    parts.append(Paragraph(" ".join(title_bits), styles["finding_title"]))
    if f.explanation:
        parts.append(Paragraph(_text(f.explanation), styles["body"]))
    if f.importance:
        parts.append(Paragraph(f"<b>{impact_label}:</b> {_text(f.importance)}", styles["body"]))
    if f.related_condition:
        parts.append(Paragraph(f"<b>Related condition:</b> {_text(f.related_condition)}", styles["body"]))
    meta_bits = []
    if f.page_number is not None:
        meta_bits.append(f"Page {f.page_number}")
    if f.section_name:
        meta_bits.append(_text(f.section_name))
    if f.clause_reference:
        meta_bits.append(_text(f.clause_reference))
    if meta_bits:
        parts.append(Paragraph(" · ".join(meta_bits), styles["small"]))
    # Evidence status line (colour-coded, never hidden)
    status_text = _validation_label(f.validation_status)
    parts.append(Paragraph(
        f'<b>Evidence status:</b> {_text(status_text)}', styles["small"]
    ))
    if f.excerpt:
        parts.append(Spacer(1, 2 * mm))
        parts.append(_excerpt_flowable(f'"{f.excerpt}"', styles))
    parts.append(Spacer(1, 3 * mm))
    return parts


def _section_table(rows: list[tuple[str, str]], styles, col_widths=(52 * mm, 118 * mm)) -> Table:
    data = [[Paragraph(_text(k), styles["cell_bold"]), Paragraph(_text(v), styles["cell"])] for k, v in rows]
    t = Table(data, colWidths=list(col_widths))
    style_cmds = [
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for i in range(len(data)):
        if i % 2 == 0:
            style_cmds.append(("BACKGROUND", (0, i), (-1, i), LIGHT_BG))
    t.setStyle(TableStyle(style_cmds))
    return t


def _or_not_found(value) -> str:
    value = "" if value is None else str(value).strip()
    return value if value else NOT_FOUND_LABEL


DISCLAIMERS = [
    "This report is based solely on the uploaded policy document. It is an informational summary of that document's wording as extracted by automated processing.",
    "Document extraction (including OCR, where applicable) may contain errors. Page references point to the uploaded PDF so you can verify every statement in the original wording.",
    "Information not found in the uploaded document is shown as \"Not found in uploaded document\". Absence of mention is not confirmation of coverage or exclusion.",
    "This report is informational only and is not a guarantee of claim approval. Whether any claim is payable depends on the insurer's assessment of the actual circumstances.",
    "PolicyLens AI does not provide legally binding insurance advice. Please check the insurer's official policy wording and obtain written clarification from the insurer before making decisions.",
]


def render_report(data: ReportData) -> bytes:
    """Render the full or executive report; returns PDF bytes.

    Step 14: English reports keep this ReportLab path. Localized
    reports (ReportLab cannot shape Indic scripts) are rendered by
    the HTML/WeasyPrint pipeline in `reporting.pdf_html`.
    """
    if getattr(data, "language", "en") != "en":
        from app.services.reporting.pdf_html import render_report_html

        return render_report_html(data)
    _register_fonts()
    styles = _styles()
    buffer = BytesIO()
    doc = BaseDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=22 * mm, bottomMargin=18 * mm,
        title="PolicyLens AI — Policy Analysis Report",
        author="PolicyLens AI",
    )
    frame_cover = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="cover")
    frame_body = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates([
        PageTemplate(id="cover", frames=[frame_cover], onPage=_cover_decor),
        PageTemplate(id="body", frames=[frame_body], onPage=lambda c, d: _body_decor(c, d, data)),
    ])

    story: list = []
    generated = data.generated_at.strftime("%d %B %Y")
    # ---- Cover ------------------------------------------------------
    story.append(Spacer(1, 38 * mm))
    story.append(Paragraph("PolicyLens AI", ParagraphStyle("brand", parent=styles["cover_title"], fontSize=15, textColor=ACCENT)))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("Insurance Policy Analysis Report", styles["cover_title"]))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        "Executive summary" if data.report_type == "executive" else "Full analysis report",
        styles["cover_sub"],
    ))
    story.append(Spacer(1, 14 * mm))
    cover_rows = [
        ("Report ID", data.report_id),
        ("Report version", str(data.version)),
        ("Generated on", generated),
        ("Policy document", data.document_name),
        ("Analysis reference", data.analysis_id),
    ]
    story.append(_section_table(cover_rows, styles))
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph(
        "This report summarises only what your uploaded policy document states. "
        "Every finding cites its supporting clause and page number.",
        styles["body"],
    ))
    story.append(NextPageTemplate("body"))
    story.append(PageBreak())

    ov = data.overview
    # ---- Executive summary -------------------------------------------
    summary = executive_summary(data)
    story.append(Paragraph("Executive Summary", styles["h1"]))
    insurer_line = _or_not_found(ov.get("insurer"))
    if ov.get("policy_name"):
        story.append(Paragraph(
            f"This report analyses <b>{_text(ov['policy_name'])}</b> issued by {_text(insurer_line)} "
            f"based on the uploaded document <b>{_text(data.document_name)}</b>.", styles["body"]))
    else:
        story.append(Paragraph(
            f"This report analyses the uploaded document <b>{_text(data.document_name)}</b> "
            f"(insurer: {_text(insurer_line)}).", styles["body"]))
    if summary["pros_titles"]:
        story.append(Paragraph("<b>Major benefits found:</b>", styles["body"]))
        for t in summary["pros_titles"]:
            story.append(Paragraph(_text(t), styles["bullet"], bulletText="•"))
    else:
        story.append(Paragraph(f"<b>Major benefits:</b> {_text(NOT_FOUND_LABEL)}", styles["body"]))
    if summary["cons_titles"]:
        story.append(Paragraph("<b>Important restrictions:</b>", styles["body"]))
        for t in summary["cons_titles"]:
            story.append(Paragraph(_text(t), styles["bullet"], bulletText="•"))
    if data.exclusions:
        story.append(Paragraph(
            f"<b>Exclusions:</b> {len(data.exclusions)} exclusion finding(s) were identified; see the Exclusions section.",
            styles["body"]))
    if summary["waiting_titles"]:
        story.append(Paragraph("<b>Key waiting periods:</b>", styles["body"]))
        for t in summary["waiting_titles"]:
            story.append(Paragraph(_text(t), styles["bullet"], bulletText="•"))
    if summary["attention_titles"]:
        story.append(Paragraph("<b>Conditions requiring attention (high priority):</b>", styles["body"]))
        for t in summary["attention_titles"]:
            story.append(Paragraph(_text(t), styles["bullet"], bulletText="•"))
    if data.conflicts_open:
        story.append(Paragraph(
            f"<b>Conflicts:</b> {data.conflicts_open} conflicting clause(s) were detected in the document "
            "and are flagged in the findings — the policy wording should be clarified with the insurer.",
            styles["body"]))

    # ---- Policy overview ----------------------------------------------
    story.append(Paragraph("Policy Overview", styles["h1"]))
    story.append(_section_table([
        ("Insurance provider", _or_not_found(ov.get("insurer"))),
        ("Policy name", _or_not_found(ov.get("policy_name"))),
        ("Policy type", _or_not_found(ov.get("policy_type"))),
        ("Policy number", _or_not_found(ov.get("policy_number"))),
        ("Sum insured", _or_not_found(ov.get("sum_insured"))),
        ("Premium", _or_not_found(ov.get("premium"))),
        ("Policy period", _or_not_found(ov.get("policy_period"))),
        ("Waiting periods (summary)", _or_not_found(ov.get("waiting_periods"))),
        ("Co-payment (summary)", _or_not_found(ov.get("copayment"))),
        ("Important conditions (summary)", _or_not_found(ov.get("important_conditions"))),
    ], styles))

    # ---- Pros -----------------------------------------------------------
    story.append(Paragraph("Pros", styles["h1"]))
    story.append(Paragraph("Benefits and coverage features stated in the policy, each with its supporting clause.", styles["body"]))
    if data.pros:
        for f in data.pros:
            story.extend(_finding_block(f, styles, impact_label="Why it may be beneficial"))
    else:
        story.append(Paragraph(_text(NOT_FOUND_LABEL), styles["body"]))

    # ---- Cons -----------------------------------------------------------
    story.append(Paragraph("Cons and Restrictions", styles["h1"]))
    story.append(Paragraph(
        "Restrictions and limitations stated in the policy. A restriction is not automatically "
        "harmful — its potential impact depends on your circumstances.", styles["body"]))
    if data.cons:
        for f in data.cons:
            story.extend(_finding_block(f, styles, impact_label="Potential impact"))
    else:
        story.append(Paragraph(_text(NOT_FOUND_LABEL), styles["body"]))

    if data.report_type == "full":
        # ---- Waiting periods -----------------------------------------
        story.append(Paragraph("Waiting Periods", styles["h1"]))
        if data.waiting_periods:
            for f in data.waiting_periods:
                story.extend(_finding_block(f, styles, impact_label="Potential impact"))
        else:
            story.append(Paragraph(_text(NOT_FOUND_LABEL), styles["body"]))

        # ---- Exclusions ----------------------------------------------
        story.append(Paragraph("Exclusions", styles["h1"]))
        story.append(Paragraph(
            "Matters the policy does not pay for. Exceptions anywhere else in the policy are "
            "preserved in the cited wording — read the full clause.", styles["body"]))
        if data.exclusions:
            for f in data.exclusions:
                story.extend(_finding_block(f, styles, impact_label="Potential impact"))
        else:
            story.append(Paragraph(_text(NOT_FOUND_LABEL), styles["body"]))

        # ---- Important conditions -------------------------------------
        story.append(Paragraph("Important Policy Conditions", styles["h1"]))
        story.append(Paragraph(
            "Co-payments, deductibles, room-rent and sub-limits, claim notification and "
            "documentation conditions found in this policy.", styles["body"]))
        if data.conditions:
            for f in data.conditions:
                story.extend(_finding_block(f, styles, impact_label="Potential impact"))
        else:
            story.append(Paragraph(_text(NOT_FOUND_LABEL), styles["body"]))

    # ---- Questions -------------------------------------------------------
    story.append(Paragraph("Questions to Ask", styles["h1"]))
    story.append(Paragraph(
        "Questions generated from this policy's actual restrictions, missing information and "
        "ambiguities. Ask these of the insurer or your advisor before deciding.", styles["body"]))
    if data.questions:
        for f in data.questions:
            story.extend(_finding_block(f, styles, impact_label="Why the question matters"))
    else:
        story.append(Paragraph(_text(NOT_FOUND_LABEL), styles["body"]))

    if data.report_type == "full":
        # ---- Supporting evidence ---------------------------------------
        story.append(Paragraph("Supporting Evidence", styles["h1"]))
        story.append(Paragraph(
            "Verbatim excerpts from the uploaded document supporting the findings above, with the "
            "page of the original PDF where each excerpt appears.", styles["body"]))
        if data.evidence:
            # Blocks (not one big table): a single table row taller than
            # the frame cannot split; blocks with splittable long
            # excerpts always lay out. Short excerpts keep the boxed
            # quote style via _excerpt_flowable.
            for idx, e in enumerate(data.evidence, start=1):
                meta = []
                if e.page_number is not None:
                    meta.append(f"Page {e.page_number}")
                if e.section_name:
                    meta.append(e.section_name)
                if e.clause_reference:
                    meta.append(e.clause_reference)
                meta.append(_validation_label(e.validation_status))
                story.append(Paragraph(
                    f"<b>Evidence {idx}</b> · {_text(' · '.join(str(m) for m in meta))}",
                    styles["small"],
                ))
                story.append(_excerpt_flowable(f'"{e.excerpt}"', styles))
                story.append(Spacer(1, 3 * mm))
            if data.evidence_truncated:
                story.append(Spacer(1, 3 * mm))
                story.append(Paragraph(
                    "Additional cited excerpts exist in the online analysis; the first 50 are shown here.",
                    styles["small"]))
        else:
            story.append(Paragraph(_text(NOT_FOUND_LABEL), styles["body"]))

    # ---- Limitations & disclaimer -----------------------------------------
    story.append(Paragraph("Limitations and Disclaimer", styles["h1"]))
    for item in DISCLAIMERS:
        story.append(Paragraph(_text(item), styles["bullet"], bulletText="•"))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        f"Report generated by PolicyLens AI on {generated} from analysis {data.analysis_id} "
        f"(report version {data.version}). Page references correspond to the uploaded PDF "
        f"\"{data.document_name}\".",
        styles["small"]))

    doc.build(story)
    # Two-pass: stamp "Page X of Y" footers now that the total is known.
    stamped = BytesIO()
    _stamp_page_totals(buffer.getvalue(), stamped)
    return stamped.getvalue()


def _stamp_page_totals(pdf_bytes: bytes, out) -> None:
    """Overlay 'Page X of Y' on body pages using PyMuPDF if available."""
    try:
        import fitz  # PyMuPDF (Step 4 dependency)
    except Exception:
        out.write(pdf_bytes)
        return
    src = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = src.page_count
    for i, page in enumerate(src):
        if i == 0:
            continue  # cover page keeps its own footer
        page.insert_text(
            (page.rect.width - 18 * mm, page.rect.height - 10 * mm),
            f"Page {i + 1} of {total}",
            fontsize=8, fontname="helv", color=(0.35, 0.42, 0.49),
        )
    out.write(src.tobytes())
    src.close()


def _cover_decor(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFillColor(PRIMARY)
    canvas.rect(0, A4[1] - 14 * mm, A4[0], 14 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont(_bold(), 11)
    canvas.drawString(18 * mm, A4[1] - 9 * mm, "PolicyLens AI")
    canvas.setFont(_font(), 9)
    canvas.drawRightString(A4[0] - 18 * mm, A4[1] - 9 * mm, "Insurance Policy Analysis")
    canvas.setFillColor(MUTED)
    canvas.setFont(_font(), 8)
    canvas.drawCentredString(
        A4[0] / 2, 12 * mm,
        "Informational report based solely on the uploaded policy document. Not insurance advice.",
    )
    canvas.restoreState()


def _body_decor(canvas, doc, data: ReportData) -> None:
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.6)
    canvas.line(18 * mm, A4[1] - 14 * mm, A4[0] - 18 * mm, A4[1] - 14 * mm)
    canvas.setFillColor(PRIMARY)
    canvas.setFont(_bold(), 9)
    canvas.drawString(18 * mm, A4[1] - 11 * mm, "PolicyLens AI")
    canvas.setFillColor(MUTED)
    canvas.setFont(_font(), 8)
    canvas.drawRightString(A4[0] - 18 * mm, A4[1] - 11 * mm, f"Report {data.report_id[:8]}… · v{data.version}")
    canvas.setStrokeColor(BORDER)
    canvas.line(18 * mm, 14 * mm, A4[0] - 18 * mm, 14 * mm)
    canvas.setFont(_font(), 8)
    canvas.drawString(18 * mm, 10 * mm, "Confidential — generated for the policy owner")
    canvas.restoreState()
