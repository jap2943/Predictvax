
# exporters.py
# PPT branding + cover; PDF poster one-pager; standard PDF export.

from io import BytesIO
from typing import Dict, Optional

import pandas as pd
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage
from reportlab.lib import colors

TITLE = "PredictVax — Quarterly Supply Projection"

def export_projection_to_pptx(df: pd.DataFrame, meta: Dict, chart_png: Optional[bytes] = None,
                              brand_title: str = "PredictVax", brand_subtitle: str = "", brand_footer: str = "") -> bytes:
    prs = Presentation()
    # Cover slide
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    title_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.0), Inches(8.5), Inches(1.2)).text_frame
    title_box.clear()
    p = title_box.paragraphs[0]
    p.text = brand_title
    p.font.size = Pt(40); p.font.bold = True
    p.font.color.rgb = RGBColor(48, 63, 159)

    sub_box = slide.shapes.add_textbox(Inches(0.8), Inches(2.2), Inches(8.5), Inches(1.0)).text_frame
    sub_box.clear()
    p2 = sub_box.paragraphs[0]
    p2.text = brand_subtitle or "AI-Assisted Vaccine Planning"
    p2.font.size = Pt(20); p2.font.color.rgb = RGBColor(55, 71, 79)

    meta_box = slide.shapes.add_textbox(Inches(0.8), Inches(3.2), Inches(8.5), Inches(1.5)).text_frame
    meta_box.clear()
    for line in [
        f"Region: {meta.get('region')}",
        f"Role: {meta.get('role')}",
        f"Eligible: {meta.get('eligible')} | Uptake: {int(meta.get('annual_uptake')*100)}% | Trend: {meta.get('trend_index')}",
        meta.get("timestamp", ""),
        brand_footer or "Confidential — For HCP/Planning Use Only"
    ]:
        p = meta_box.add_paragraph(); p.text = line; p.font.size = Pt(14)

    # Table slide
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Projection Table"
    rows = [df.columns.tolist()] + df.values.tolist()
    rows = [[str(c) for c in row] for row in rows]
    table = slide.shapes.add_table(rows=len(rows), cols=len(rows[0]), left=Inches(0.5), top=Inches(1.5), width=Inches(9)).table
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            table.cell(i,j).text = val

    # Chart slide
    if chart_png:
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = "Projected Doses by Quarter"
        slide.shapes.add_picture(BytesIO(chart_png), Inches(1.0), Inches(1.5), width=Inches(8.0))

    # Notes
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Notes & Disclaimers"
    body = slide.placeholders[1].text_frame
    body.text = "Informational planning only; not medical advice. Defaults informed by cached CDC/HHS trends."
    body.add_paragraph().text = "Seasonality weights: Q1 0.9, Q2 0.8, Q3 1.0, Q4 1.3."
    body.add_paragraph().text = "For production: connect to real CDC/HHS APIs; add auth, audit logs, and governance."

    bio = BytesIO(); prs.save(bio); return bio.getvalue()

def export_projection_to_pdf(df: pd.DataFrame, meta: Dict) -> bytes:
    bio = BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=LETTER, rightMargin=48, leftMargin=48, topMargin=48, bottomMargin=48)
    styles = getSampleStyleSheet(); story = []
    story.append(Paragraph(TITLE, styles["Title"])); story.append(Spacer(1, 12))
    sub = f"Region: {meta.get('region')} | Role: {meta.get('role')} | Eligible: {meta.get('eligible')} | Uptake: {int(meta.get('annual_uptake')*100)}% | Trend: {meta.get('trend_index')}"
    story.append(Paragraph(sub, styles["BodyText"])); story.append(Paragraph(str(meta.get('timestamp','')), styles["BodyText"])); story.append(Spacer(1, 12))
    data = [df.columns.tolist()] + df.values.tolist(); data = [[str(c) for c in row] for row in data]
    tbl = Table(data, hAlign="LEFT")
    tbl.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightgrey),("GRID",(0,0),(-1,-1),0.5,colors.grey),("FONT",(0,0),(-1,0),"Helvetica-Bold"),("ALIGN",(0,0),(-1,-1),"LEFT")]))
    story.append(tbl); story.append(Spacer(1,12))
    story.append(Paragraph("Notes: Informational planning only; not medical advice. Defaults informed by CDC/HHS trends. For production: connect to real APIs; add auth and governance.", styles["Italic"]))
    doc.build(story); return bio.getvalue()

def export_poster_onepager_pdf(df: pd.DataFrame, meta: Dict, chart_png: Optional[bytes] = None,
                               brand_title: str = "PredictVax", brand_subtitle: str = "", disclaimer: str = "") -> bytes:
    bio = BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=LETTER, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=20, spaceAfter=6)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=14, textColor=colors.HexColor("#37474F"))
    foot = ParagraphStyle("FOOT", parent=styles["BodyText"], fontSize=8, textColor=colors.grey)

    story = []
    story.append(Paragraph(f"{brand_title}", h1))
    story.append(Paragraph(brand_subtitle or "Quarterly COVID-19 Vaccine Projection", h2))
    story.append(Spacer(1, 6))
    sub = f"Region: {meta.get('region')} • Role: {meta.get('role')} • Eligible: {meta.get('eligible')} • Uptake: {int(meta.get('annual_uptake')*100)}% • Trend: {meta.get('trend_index')}"
    story.append(Paragraph(sub, styles["BodyText"]))
    story.append(Spacer(1, 8))

    if chart_png:
        story.append(RLImage(BytesIO(chart_png), width=450, height=260))
        story.append(Spacer(1, 8))

    slim = df[["Year","Quarter","Projected Doses"]]
    data = [slim.columns.tolist()] + slim.values.tolist()
    data = [[str(c) for c in row] for row in data]
    tbl = Table(data, hAlign="LEFT", colWidths=[70,70,120])
    tbl.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightgrey),("GRID",(0,0),(-1,-1),0.5,colors.grey),("FONT",(0,0),(-1,0),"Helvetica-Bold"),("ALIGN",(0,0),(-1,-1),"LEFT"),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.whitesmoke, colors.lightyellow])]))
    story.append(tbl); story.append(Spacer(1,10))
    story.append(Paragraph(disclaimer or "Informational planning only; not medical advice.", foot))

    doc.build(story); return bio.getvalue()
