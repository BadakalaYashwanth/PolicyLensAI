"""Localized PDF rendering via HTML + WeasyPrint (Step 14 §8).

Non-English reports render here; English reports keep the Step 10
ReportLab path untouched (no regression). WeasyPrint shapes Indic
script correctly through Pango/HarfBuzz (conjuncts, vowel signs,
reordering) — ReportLab does not — and the bundled Noto Sans families
in ``fonts/`` (OFL-licensed) cover Telugu, Devanagari (Hindi/Marathi),
Tamil, Kannada, Malayalam, Bengali, Gujarati and Gurmukhi (Punjabi).

Dual evidence (§6): localized explanations are shown with the original
wording preserved — finding excerpts and the Supporting Evidence
section always quote the stored (original-language) text verbatim,
and a translation disclaimer is printed on every localized report.
Machine translations are labelled as such; nothing here claims to be
a certified legal translation.
"""

import html
import logging
import os
from pathlib import Path

from app.services.reporting.data import ReportData, executive_summary
from app.services.translation_service import STRINGS, font_family, validate_language

logger = logging.getLogger("policylens.reporting.html")

FONTS_DIR = Path(__file__).resolve().parent / "fonts"

PRIMARY = "#14508C"
ACCENT = "#1B6AC9"
INK = "#1A2733"
MUTED = "#5A6B7B"
BORDER = "#D7E3F0"
LIGHT_BG = "#F2F6FB"

_VALIDATION_KEYS = {
    "verified": "validation_verified",
    "partially_supported": "validation_partially_supported",
    "requires_review": "validation_requires_review",
    "conflicting": "validation_conflicting",
    "unsupported": "validation_unsupported",
}
_PRIORITY_KEYS = {"high": "priority_high", "medium": "priority_medium", "low": "priority_low"}


def _esc(value) -> str:
    return html.escape("" if value is None else str(value))


def _font_faces(family: str) -> str:
    faces = []
    for suffix, weight in (("Regular", "400"), ("Bold", "700")):
        path = FONTS_DIR / f"{family}-{suffix}.ttf"
        if path.exists():
            faces.append(
                "@font-face { font-family: '%s'; font-weight: %s; src: url('file://%s'); }"
                % (family, weight, path.as_posix())
            )
    return "\n".join(faces)


def _css(family: str) -> str:
    return (
        _font_faces(family)
        + f"""
@page {{
  size: A4;
  margin: 20mm 16mm 18mm 16mm;
  @top-center {{ content: "PolicyLens AI"; font-size: 8pt; color: {MUTED}; }}
  @bottom-center {{ content: counter(page) " / " counter(pages); font-size: 8pt; color: {MUTED}; }}
}}
* {{ box-sizing: border-box; }}
body {{ font-family: '{family}', 'DejaVu Sans', sans-serif; color: {INK}; font-size: 10.5pt; line-height: 1.55; }}
.brand {{ color: {ACCENT}; font-size: 13pt; font-weight: 700; }}
h1.doc-title {{ color: {PRIMARY}; font-size: 22pt; margin: 4mm 0 2mm 0; }}
.doc-sub {{ color: {MUTED}; font-size: 12pt; margin-bottom: 10mm; }}
table.meta {{ border-collapse: collapse; width: 100%; margin-bottom: 6mm; }}
table.meta td {{ border: 0.6pt solid {BORDER}; padding: 4pt 8pt; vertical-align: top; }}
table.meta td.k {{ width: 38%; font-weight: 700; background: {LIGHT_BG}; }}
h1.section {{ color: {PRIMARY}; font-size: 15pt; border-bottom: 0.8pt solid {BORDER}; padding-bottom: 2pt; margin: 8mm 0 3mm 0; page-break-after: avoid; }}
p.intro {{ color: {MUTED}; }}
.finding {{ margin-bottom: 5mm; page-break-inside: avoid; }}
.finding .ftitle {{ font-weight: 700; font-size: 11.5pt; }}
.finding .prio {{ color: {PRIMARY}; font-weight: 700; }}
.finding .meta {{ color: {MUTED}; font-size: 9pt; }}
.finding .status {{ font-size: 9pt; }}
blockquote.evidence {{ background: {LIGHT_BG}; border-left: 2.5pt solid {ACCENT}; margin: 2mm 0 2mm 0; padding: 6pt 10pt; font-size: 10pt; }}
.evidence-head {{ font-weight: 700; color: {PRIMARY}; font-size: 9.5pt; margin-top: 2mm; }}
.fallback-note {{ color: #9A6A12; font-size: 9pt; font-style: italic; }}
ul {{ margin: 2mm 0 4mm 0; padding-left: 6mm; }}
li {{ margin-bottom: 1.5mm; }}
.footer-note {{ color: {MUTED}; font-size: 9pt; margin-top: 8mm; }}
"""
    )


def _validation_label(code: str, status) -> str:
    key = _VALIDATION_KEYS.get(status or "")
    return STRINGS[key][code] if key else (status or "")


def _priority_label(code: str, priority) -> str:
    key = _PRIORITY_KEYS.get(priority or "")
    return STRINGS[key][code] if key else (priority or "")


def _finding_block(code: str, f, impact_key: str) -> str:
    parts = ['<div class="finding">']
    title = _esc(f.title)
    if f.priority:
        prio = "%s %s" % (_priority_label(code, f.priority), STRINGS["priority_word"][code])
        title += ' <span class="prio">[%s]</span>' % _esc(prio)
    parts.append('<div class="ftitle">%s</div>' % title)
    if f.explanation:
        parts.append("<p>%s</p>" % _esc(f.explanation))
    if f.translation_status == "fallback_english":
        parts.append('<p class="fallback-note">%s</p>' % _esc(STRINGS["fallback_note"][code]))
    if f.importance:
        parts.append(
            "<p><b>%s:</b> %s</p>" % (_esc(STRINGS[impact_key][code]), _esc(f.importance))
        )
    if f.related_condition:
        parts.append(
            "<p><b>%s:</b> %s</p>"
            % (_esc(STRINGS["related_condition_label"][code]), _esc(f.related_condition))
        )
    meta_bits = []
    if f.page_number is not None:
        meta_bits.append("%s %s" % (STRINGS["page_word"][code], f.page_number))
    if f.section_name:
        meta_bits.append(_esc(f.section_name))
    if f.clause_reference:
        meta_bits.append(_esc(f.clause_reference))
    if meta_bits:
        parts.append('<div class="meta">%s</div>' % " · ".join(str(m) for m in meta_bits))
    parts.append(
        '<div class="status"><b>%s:</b> %s</div>'
        % (_esc(STRINGS["evidence_status_label"][code]), _esc(_validation_label(code, f.validation_status)))
    )
    if f.excerpt:
        parts.append(
            '<div class="evidence-head">%s</div>' % _esc(STRINGS["original_evidence"][code])
        )
        parts.append('<blockquote class="evidence">%s</blockquote>' % _esc('"' + f.excerpt + '"'))
    parts.append("</div>")
    return "".join(parts)


def _section(code: str, title_key: str, intro_key: str | None, findings, impact_key: str) -> str:
    out = ['<h1 class="section">%s</h1>' % _esc(STRINGS[title_key][code])]
    if intro_key:
        out.append('<p class="intro">%s</p>' % _esc(STRINGS[intro_key][code]))
    if findings:
        out.extend(_finding_block(code, f, impact_key) for f in findings)
    else:
        out.append("<p>%s</p>" % _esc(STRINGS["not_found"][code]))
    return "".join(out)


def build_html(data: ReportData) -> str:
    code = validate_language(data.language)
    family = font_family(code)
    ov = data.overview or {}
    generated = data.generated_at.strftime("%d %B %Y")

    def or_not_found(value):
        return _esc(value) if value else _esc(STRINGS["not_found"][code])

    meta_rows = [
        (STRINGS["report_id"][code], data.report_id),
        (STRINGS["report_version"][code], str(data.version)),
        (STRINGS["generated_on"][code], generated),
        (STRINGS["policy_document"][code], data.document_name),
        (STRINGS["analysis_reference"][code], data.analysis_id),
    ]
    meta_html = "".join(
        '<tr><td class="k">%s</td><td>%s</td></tr>' % (_esc(k), _esc(v)) for k, v in meta_rows
    )
    overview_rows = [
        (STRINGS["insurer"][code], or_not_found(ov.get("insurer"))),
        (STRINGS["policy_name"][code], or_not_found(ov.get("policy_name"))),
        (STRINGS["policy_type"][code], or_not_found(ov.get("policy_type"))),
        (STRINGS["policy_number"][code], or_not_found(ov.get("policy_number"))),
        (STRINGS["sum_insured_label"][code], or_not_found(ov.get("sum_insured"))),
        (STRINGS["premium_label"][code], or_not_found(ov.get("premium"))),
        (STRINGS["policy_period"][code], or_not_found(ov.get("policy_period"))),
        (STRINGS["overview_waiting"][code], or_not_found(ov.get("waiting_periods"))),
        (STRINGS["overview_copayment"][code], or_not_found(ov.get("copayment"))),
        (STRINGS["overview_conditions"][code], or_not_found(ov.get("important_conditions"))),
    ]
    overview_html = "".join(
        '<tr><td class="k">%s</td><td>%s</td></tr>' % (_esc(k), v) for k, v in overview_rows
    )

    # Executive summary (mirrors the English report's opening section).
    summary = executive_summary(data)
    insurer_line = ov.get("insurer") or STRINGS["not_found"][code]
    if ov.get("policy_name"):
        lead = STRINGS["exec_analyses_named"][code].format(
            policy_name=ov["policy_name"], insurer=insurer_line, document=data.document_name
        )
    else:
        lead = STRINGS["exec_analyses_doc"][code].format(
            insurer=insurer_line, document=data.document_name
        )

    def bullets(items):
        return "".join("<li>%s</li>" % _esc(t) for t in items)

    exec_parts = ['<h1 class="section">%s</h1>' % _esc(STRINGS["executive_summary"][code])]
    exec_parts.append("<p>%s</p>" % _esc(lead))
    if summary["pros_titles"]:
        exec_parts.append("<p><b>%s</b></p><ul>%s</ul>" % (_esc(STRINGS["exec_benefits"][code]), bullets(summary["pros_titles"])))
    else:
        exec_parts.append(
            "<p><b>%s</b> %s</p>"
            % (_esc(STRINGS["exec_benefits"][code].rstrip(":")), _esc(STRINGS["not_found"][code]))
        )
    if summary["cons_titles"]:
        exec_parts.append("<p><b>%s</b></p><ul>%s</ul>" % (_esc(STRINGS["exec_restrictions"][code]), bullets(summary["cons_titles"])))
    waiting_line = bullets(summary["waiting_titles"]) if summary["waiting_titles"] else _esc(STRINGS["not_found"][code])
    exec_parts.append("<p><b>%s</b></p>%s" % (_esc(STRINGS["exec_waiting"][code]), ("<ul>%s</ul>" % waiting_line) if summary["waiting_titles"] else "<p>%s</p>" % waiting_line))
    if summary["attention_titles"]:
        exec_parts.append("<p><b>%s</b></p><ul>%s</ul>" % (_esc(STRINGS["exec_attention"][code]), bullets(summary["attention_titles"])))
    if data.conflicts_open:
        exec_parts.append("<p>%s</p>" % _esc(STRINGS["conflicts_open_label"][code].format(count=data.conflicts_open)))

    parts = [
        "<html><head><meta charset='utf-8'><style>%s</style></head><body>" % _css(family),
        '<div class="brand">PolicyLens AI</div>',
        '<h1 class="doc-title">%s</h1>' % _esc(STRINGS["report_title"][code]),
        '<div class="doc-sub">%s</div>'
        % _esc(STRINGS["executive_report" if data.report_type == "executive" else "full_report"][code]),
        '<table class="meta">%s</table>' % meta_html,
        "<p>%s</p>" % _esc(STRINGS["intro_report"][code]),
        "".join(exec_parts),
        '<h1 class="section">%s</h1><table class="meta">%s</table>'
        % (_esc(STRINGS["policy_overview"][code]), overview_html),
        _section(code, "pros", "pros_intro", data.pros, "impact_beneficial"),
        _section(code, "cons_restrictions", "cons_intro", data.cons, "impact_potential"),
    ]
    if data.report_type == "full":
        parts.append(_section(code, "waiting_periods", None, data.waiting_periods, "impact_potential"))
        parts.append(_section(code, "exclusions", "exclusions_intro", data.exclusions, "impact_potential"))
        parts.append(_section(code, "important_conditions", "conditions_intro", data.conditions, "impact_potential"))
    parts.append(_section(code, "questions_to_ask", "questions_intro", data.questions, "impact_question"))
    if data.report_type == "full":
        ev = ['<h1 class="section">%s</h1>' % _esc(STRINGS["supporting_evidence"][code])]
        ev.append('<p class="intro">%s</p>' % _esc(STRINGS["evidence_intro"][code]))
        if data.evidence:
            for idx, e in enumerate(data.evidence, start=1):
                meta = []
                if e.page_number is not None:
                    meta.append("%s %s" % (STRINGS["page_word"][code], e.page_number))
                if e.section_name:
                    meta.append(_esc(e.section_name))
                if e.clause_reference:
                    meta.append(_esc(e.clause_reference))
                meta.append(_esc(_validation_label(code, e.validation_status)))
                ev.append(
                    '<div class="finding"><div class="ftitle">%s %d</div>'
                    '<div class="meta">%s</div>'
                    '<blockquote class="evidence">%s</blockquote></div>'
                    % (_esc(STRINGS["evidence_word"][code]), idx, " · ".join(str(m) for m in meta), _esc('"' + e.excerpt + '"'))
                )
            if data.evidence_truncated:
                ev.append('<p class="meta">%s</p>' % _esc(STRINGS["evidence_truncated_note"][code]))
        else:
            ev.append("<p>%s</p>" % _esc(STRINGS["not_found"][code]))
        parts.append("".join(ev))

    disclaimers = "".join(
        "<li>%s</li>" % _esc(STRINGS[f"disclaimer_{i}"][code]) for i in range(1, 6)
    )
    parts.append(
        '<h1 class="section">%s</h1><ul>%s</ul>'
        % (_esc(STRINGS["limitations_disclaimer"][code]), disclaimers)
    )
    parts.append(
        "<p>%s</p>" % _esc(STRINGS["translation_disclaimer"][code])
    )
    parts.append(
        '<p class="footer-note">%s</p>'
        % _esc(
            STRINGS["generated_footer"][code].format(
                date=generated,
                analysis=data.analysis_id,
                version=data.version,
                document=data.document_name,
            )
        )
    )
    parts.append("</body></html>")
    return "".join(parts)


def render_report_html(data: ReportData) -> bytes:
    """Render a localized report to PDF bytes (WeasyPrint)."""
    from weasyprint import HTML

    html_text = build_html(data)
    pdf = HTML(string=html_text, base_url=str(FONTS_DIR)).write_pdf()
    logger.info(
        "localized_report_rendered language=%s type=%s size=%d",
        data.language, data.report_type, len(pdf),
    )
    return pdf
