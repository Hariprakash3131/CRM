"""Dashboard export: Excel (.xlsx written with the standard library — an xlsx is a zip of
SpreadsheetML; no extra package) and PDF (WeasyPrint, approved). Data comes from metrics.py,
i.e. only from the reporting views."""

from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import escape

from apps.analytics.services import metrics
from apps.hiring.services.pdf import render_html, to_pdf

REPORTS = {
    "overview": ["Summary", "Funnel", "Sources", "Recruiters"],
    "funnel": ["Funnel"],
    "sources": ["Sources"],
    "recruiters": ["Recruiters"],
}


def tables(f: metrics.Filters) -> dict[str, list[list]]:
    s = metrics.summary(f)
    kpis = [
        ["Metric", "Value"],
        ["Open jobs", s["open_jobs"]],
        ["Open positions", s["open_positions"]],
        ["Applications today", s["applications_today"]],
        ["Applications this week", s["applications_week"]],
        ["Applications (period)", s["applications"]],
        ["Shortlist rate %", s["shortlist_rate"]],
        ["Aptitude pass rate %", s["aptitude_pass_rate"]],
        ["Avg screening score", s["average_scores"]["screening"]],
        ["Avg aptitude %", s["average_scores"]["aptitude"]],
        ["Avg Round 1 score", s["average_scores"]["round1"]],
        ["Avg Round 2 %", s["average_scores"]["round2"]],
        ["Interviews today", s["interviews_today"]],
        ["Offers sent", s["offers"]["sent"]],
        ["Offers accepted", s["offers"]["accepted"]],
        ["Offers declined", s["offers"]["declined"]],
        ["Joinings", s["joinings"]],
        ["Avg time to hire (days)", s["time_to_hire_days"]["average"]],
        ["Cost per hire (Rs)", s["cost_per_hire"]["cost_per_hire"]],
        ["Integrity flags pending", s["integrity_flags_pending"]],
    ]
    funnel = [["Stage", "Applications"]] + [
        [r["stage"].replace("_", " ").capitalize(), r["applications"]] for r in s["funnel"]
    ]
    src = [["Source", "Applications", "Shortlisted", "Hires", "Shortlist rate %"]] + [
        [r["source"], r["applications"], r["shortlisted"], r["hires"], r["shortlist_rate"]]
        for r in metrics.sources(f)
    ]
    rec = [["Recruiter", "Jobs", "Applications", "Shortlisted", "Hires", "Avg days to hire"]] + [
        [
            r["recruiter"],
            r["jobs_owned"],
            r["applications"],
            r["shortlisted"],
            r["hires"],
            r["avg_time_to_hire_days"],
        ]
        for r in metrics.recruiters(f)
    ]
    return {"Summary": kpis, "Funnel": funnel, "Sources": src, "Recruiters": rec}


# ------------------------------------------------------------------ xlsx


def _col(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _sheet(rows: list[list]) -> str:
    out = []
    for i, row in enumerate(rows, 1):
        cells = []
        for j, v in enumerate(row, 1):
            ref = f"{_col(j)}{i}"
            if v is None:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:
                style = ' s="1"' if i == 1 else ""
                cells.append(
                    f'<c r="{ref}" t="inlineStr"{style}><is><t>{escape(str(v))}</t></is></c>'
                )
        out.append(f'<row r="{i}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(out)}</sheetData></worksheet>'
    )


def xlsx(sheets: dict[str, list[list]]) -> bytes:
    names = list(sheets)
    buf = io.BytesIO()
    ct = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
        'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.spreadsheetml.styles+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(names) + 1)
        )
        + "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
    )
    wb = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        + "".join(
            f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>'
            for i, n in enumerate(names, 1)
        )
        + "</sheets></workbook>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
        'relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/'
            'officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(names) + 1)
        )
        + f'<Relationship Id="rId{len(names) + 1}" Type="http://schemas.openxmlformats.'
        'org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
        '<cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs>'
        "</styleSheet>"
    )
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/styles.xml", styles)
        for i, n in enumerate(names, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _sheet(sheets[n]))
    return buf.getvalue()


# ------------------------------------------------------------------ pdf

PDF_TEMPLATE = """<h1>Hiring dashboard</h1>
<p class="muted">{{ company }} · {{ period }} · generated {{ generated }}</p>
{% for name, rows in sheets %}<h2>{{ name }}</h2><table>
{% for row in rows %}<tr>{% for v in row %}{% if forloop.parentloop.first %}<th>{{ v }}</th>
{% else %}<td>{{ v|default_if_none:"–" }}</td>{% endif %}{% endfor %}</tr>{% endfor %}
</table>{% endfor %}"""


def pdf(sheets: dict[str, list[list]], *, company: str, period: str, generated: str) -> bytes:
    html = render_html(
        PDF_TEMPLATE,
        {
            "sheets": list(sheets.items()),
            "company": company,
            "period": period,
            "generated": generated,
        },
    )
    return to_pdf(html)
