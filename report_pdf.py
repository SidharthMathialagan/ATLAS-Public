"""Typeset the shared ATLAS reporting output without recalculating metrics."""
from datetime import datetime, timezone
from html import escape
from io import BytesIO
import re

from atlas_report_formatter import split_sections


def filing_table_label(value):
    if re.fullmatch(r"https://www\.sec\.gov/Archives/[^\s()]+", value):
        return f"[SEC filing]({value})"
    return value


def build_research_pdf(markdown, *, company, ticker, source, latest_session,
                       charts=None, context=None, generated_at=None, brief=False, report_title=None):
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import (
        LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle,
    )

    stream = BytesIO()
    ink = colors.HexColor("#142538")
    muted = colors.HexColor("#435B70")
    teal = colors.HexColor("#087C75")
    pale = colors.HexColor("#EDF4F7")
    divider = colors.HexColor("#D7E4E9")
    doc = SimpleDocTemplate(stream, pagesize=A4, leftMargin=47, rightMargin=47,
                            topMargin=64, bottomMargin=55,
                            title=f"ATLAS | {ticker} Research Report", author="ATLAS")
    width = doc.width
    generated_at = generated_at or datetime.now(timezone.utc)
    styles = {
        "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=12, leading=15,
                                textColor=teal, spaceAfter=12),
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=33, leading=39,
                                textColor=ink, spaceAfter=12),
        "deck": ParagraphStyle("deck", fontSize=12, leading=18, textColor=muted, spaceAfter=14),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=19, leading=24,
                             textColor=ink, spaceBefore=18, spaceAfter=9, keepWithNext=True),
        "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=11, leading=15,
                             textColor=teal, spaceBefore=9, spaceAfter=5, keepWithNext=True),
        "body": ParagraphStyle("body", fontSize=9.5, leading=14, textColor=ink, spaceAfter=7,
                               allowWidows=0, allowOrphans=0),
        "cell": ParagraphStyle("cell", fontSize=8.1, leading=10.8, textColor=ink),
        "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=8.1, leading=10.8,
                               textColor=colors.white),
    }

    def paragraph(value, role="body"):
        clean = str(value).translate(str.maketrans({"–": "-", "—": "-", "‑": "-",
                                                 "≤": "<=", "≥": ">=", "→": " to "}))
        clean = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", escape(clean))
        clean = re.sub(r"\[([^]]+)\]\((https?://[^ )]+)\)",
                       r'<link href="\2" color="#087C75"><u>\1</u></link>', clean)
        return Paragraph(clean, styles[role])

    def table(lines):
        rows = [[field.strip() for field in line.strip().strip("|").split("|")] for line in lines]
        rows = [row for row in rows if not all(re.fullmatch(r":?-{2,}:?", cell) for cell in row)]
        count = len(rows[0])
        if count == 2:
            weights = (0.36, 0.64)
        elif count == 6 and rows[0][0] == "Ticker":
            weights = (.09, .15, .28, .13, .16, .19)
        else:
            weights = [1 / count] * count
        def table_cell(cell, header):
            return paragraph(cell, "head") if header else paragraph(filing_table_label(cell), "cell")

        data = [[table_cell(cell, i == 0) for cell in row] for i, row in enumerate(rows)]
        result = LongTable(data, colWidths=[width * w for w in weights],
                           repeatRows=1, spaceBefore=4, spaceAfter=11, hAlign="LEFT")
        result.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ink),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, pale]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LINEBELOW", (0, -1), (-1, -1), .5, divider),
        ]))
        return result

    def chart(title, unit, values):
        height = 34 + len(values) * 22
        drawing = Drawing(width, height)
        drawing.add(String(0, height - 13, f"{title} ({unit})",
                           fontName="Helvetica-Bold", fontSize=10, fillColor=ink))
        minimum = min(0, min(value for _, value in values))
        maximum = max(0, max(value for _, value in values))
        scale = (width - 190) / (maximum - minimum or 1)
        zero = 120 - minimum * scale
        drawing.add(Line(zero, 5, zero, height - 21, strokeColor=divider))
        for index, (label, value) in enumerate(values):
            y = height - 33 - 22 * index
            endpoint = zero + value * scale
            drawing.add(String(0, y - 2, label, fontSize=8.5, fillColor=muted))
            drawing.add(Rect(min(zero, endpoint), y - 2, abs(value * scale), 8,
                             fillColor=teal if value >= 0 else colors.HexColor("#B14E59"), strokeColor=None))
            drawing.add(String(width - 2, y - 2, f"{value:+.2f}", textAnchor="end",
                               fontName="Helvetica-Bold", fontSize=8.5, fillColor=ink))
        return drawing

    def furniture(canvas, current_doc):
        page_width, page_height = A4
        canvas.setStrokeColor(divider)
        canvas.line(47, page_height - 44, page_width - 47, page_height - 44)
        canvas.line(47, 39, page_width - 47, 39)
        canvas.setFillColor(muted)
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(47, page_height - 33, "ATLAS   /   FINANCIAL RESEARCH")
        canvas.drawRightString(page_width - 47, page_height - 33, ticker)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(47, 26, "Research workstation")
        canvas.drawRightString(page_width - 47, 26, str(current_doc.page))

    metadata = next((line for line in markdown.splitlines() if line.startswith("Generated for first event")), "")
    story = [
        Spacer(1, 3 if brief else 33),
        paragraph("ATLAS  /  " + (report_title.upper() if report_title else "EXECUTIVE RESEARCH BRIEF" if brief else "DETAILED RESEARCH REPORT"), "label"),
        paragraph(f"{company} ({ticker})" if company != ticker else ticker, "title"),
        paragraph("Corporate credit and liquidity research" if report_title else "Equity event study and financial analysis", "deck"),
        Spacer(1, 16),
        paragraph(metadata, "deck"),
        paragraph(f"Report generated {generated_at.astimezone(timezone.utc):%Y-%m-%d %H:%M UTC}"),
        paragraph(f"Opening financial position · {latest_session}" if report_title else f"Latest trading session used in this case: {latest_session}"),
        paragraph(f"Sources · {source}" if report_title else f"Market data: {source}"),
        paragraph("Filing references and assumption details accompany the analysis." if report_title else "Financial and valuation sources are listed with the relevant sections where available."),
    ]
    if context:
        story.extend([paragraph("Event context", "h3"), paragraph(context)])
    if not brief:
        story.extend([
            Spacer(1, 20), paragraph("Research scope", "h3"),
            paragraph("Historical credit reconciliation and conditional funding scenarios." if report_title else "Market reaction and historical comparison, company disclosures, valuation, and operating scenarios where supported. "
                      "A model-adjusted return measures a deviation from an estimate. Establishing its cause requires separate evidence."),
        ])
        if not report_title:
            story.append(PageBreak())
    for heading, section in split_sections(markdown):
        story.append(paragraph(heading, "h2"))
        if charts and heading in charts:
            title, unit, values = charts[heading]
            if values:
                story.extend([chart(title, unit, values), Spacer(1, 6)])
        rows = []
        for line in [*section.splitlines(), " "]:
            if line.startswith("|"):
                rows.append(line)
                continue
            if not line and rows:
                continue
            if rows:
                story.append(table(rows))
                rows = []
            if line.startswith("### "):
                story.append(paragraph(line[4:], "h3"))
            elif line.strip():
                story.append(paragraph(line))
    doc.build(story, onFirstPage=furniture, onLaterPages=furniture)
    return stream.getvalue()
