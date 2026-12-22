"""Generate the MediSaathi project presentation.

Run with a Python environment that has python-pptx and Pillow:

    backend/.venv/bin/python tools/generate_ppt.py

Output: MediSaathi-Project.pptx in the repository root. The deck is 16:9 and uses
native PowerPoint shapes for diagrams, so it stays editable.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).resolve().parent / "ppt_assets"
ASSETS.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
SW, SH = 13.333, 7.5
FONT = "Aptos"
PRIMARY = "0B5CAD"
DARK = "172B3A"
MUTED = "526575"
TEAL = "0F766E"
GREEN = "15803D"
AMBER = "B45309"
RED = "B91C1C"
PURPLE = "6D28D9"
WHITE = "FFFFFF"
LIGHT = "F3F7FC"
PALE_BLUE = "E4EFFA"
PALE_TEAL = "E4F4F1"
PALE_AMBER = "FFF3D6"
PALE_RED = "FCE8E8"
PALE_PURPLE = "F0E9FB"
SLATE = "D5DFEA"


def rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def I(value: float):
    return Inches(value)


# ---------------------------------------------------------------------------
# Small image assets (drawn with Pillow)
# ---------------------------------------------------------------------------
def font(size: int, bold: bool = False):
    path = "/usr/share/fonts/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/noto/NotoSans-Regular.ttf"
    if not Path(path).exists():
        return ImageFont.load_default()
    return ImageFont.truetype(path, size)


def make_hero() -> Path:
    path = ASSETS / "hero.png"
    w, h = 1400, 760
    image = Image.new("RGB", (w, h), "#F3F7FC")
    draw = ImageDraw.Draw(image)
    for y in range(h):
        shade = int(243 - 18 * y / h)
        draw.line([(0, y), (w, y)], fill=(shade, min(250, shade + 6), 255))

    def card(box, fill, outline=None, radius=28):
        draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=3)

    # Three prescription sheets feeding one routine.
    for index, (label, color) in enumerate(
        [("Dr. Sharma", "#0B5CAD"), ("Dr. Verma", "#0F766E"), ("Dr. Khan", "#6D28D9")]
    ):
        x = 70
        y = 90 + index * 210
        card((x, y, x + 330, y + 160), "white", "#D5DFEA")
        draw.rectangle((x, y, x + 12, y + 160), fill=color)
        draw.text((x + 34, y + 24), label, font=font(30, True), fill="#172B3A")
        for line in range(3):
            draw.rounded_rectangle(
                (x + 34, y + 76 + line * 24, x + 270 - line * 35, y + 88 + line * 24),
                radius=6,
                fill="#D5DFEA",
            )
        draw.polygon(
            [(x + 345, y + 70), (x + 395, y + 70), (x + 395, y + 58), (x + 435, y + 82),
             (x + 395, y + 106), (x + 395, y + 94), (x + 345, y + 94)],
            fill=color,
        )

    # Central routine card.
    card((520, 120, 1320, 650), "white", "#B9CBE0", radius=36)
    draw.rounded_rectangle((520, 120, 1320, 205), radius=36, fill="#0B5CAD")
    draw.rectangle((520, 175, 1320, 205), fill="#0B5CAD")
    draw.text((570, 140), "ONE DAILY ROUTINE", font=font(34, True), fill="white")
    slots = [
        ("07:00", "Synthroid", "empty stomach", "#6D28D9"),
        ("08:30", "Panadol", "after breakfast", "#0B5CAD"),
        ("13:30", "Nuromol", "after lunch", "#0F766E"),
        ("20:30", "Coumadin", "after dinner", "#B45309"),
        ("22:00", "Tums", "bedtime", "#B91C1C"),
    ]
    for index, (time_text, name, note, color) in enumerate(slots):
        y = 235 + index * 76
        draw.ellipse((575, y + 4, 627, y + 56), fill=color)
        draw.text((585, y + 13), "✓", font=font(28, True), fill="white")
        draw.text((650, y), time_text, font=font(27, True), fill="#172B3A")
        draw.text((790, y), name, font=font(29, True), fill="#172B3A")
        draw.text((1020, y + 3), note, font=font(23), fill="#526575")
        if index < len(slots) - 1:
            draw.line((601, y + 58, 601, y + 78), fill="#B9CBE0", width=5)

    # Safety badge.
    draw.ellipse((1160, 35, 1340, 215), fill="#15803D")
    draw.text((1200, 78), "✓", font=font(84, True), fill="white")
    image.save(path)
    return path


def make_dashboard_mock() -> Path:
    path = ASSETS / "dashboard_mock.png"
    w, h = 1300, 760
    image = Image.new("RGB", (w, h), "#F3F7FC")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((20, 20, w - 20, h - 20), radius=30, fill="white", outline="#D5DFEA", width=3)
    draw.rectangle((20, 20, w - 20, 95), fill="#0B5CAD")
    draw.text((60, 42), "MediSaathi · Dashboard", font=font(34, True), fill="white")
    draw.rounded_rectangle((w - 260, 38, w - 60, 78), radius=18, fill="white")
    draw.text((w - 230, 45), "English / हिन्दी", font=font(22), fill="#0B5CAD")

    stats = [("Active medicines", "6", "#0B5CAD"), ("Prescriptions", "2", "#0F766E"),
             ("Open issues", "5", "#B45309"), ("Safety", "Checked", "#15803D")]
    for index, (label, value, color) in enumerate(stats):
        x = 60 + index * 300
        draw.rounded_rectangle((x, 125, x + 270, 255), radius=22, fill="#F8FBFF", outline="#D5DFEA", width=2)
        draw.text((x + 24, 148), value, font=font(48, True), fill=color)
        draw.text((x + 24, 210), label, font=font(22), fill="#526575")

    # Today list.
    draw.rounded_rectangle((60, 290, 660, 690), radius=22, fill="#F8FBFF", outline="#D5DFEA", width=2)
    draw.text((90, 315), "Today's doses", font=font(28, True), fill="#172B3A")
    for index, (name, time_text, status, color) in enumerate(
        [("Synthroid · 50 mcg", "07:00", "Taken", "#15803D"),
         ("Panadol · 500 mg", "08:30", "Taken", "#15803D"),
         ("Nuromol · 1 tablet", "13:30", "Pending", "#B45309"),
         ("Coumadin · 5 mg", "20:30", "Pending", "#B45309")]
    ):
        y = 370 + index * 74
        draw.rounded_rectangle((90, y, 630, y + 58), radius=14, fill="white", outline="#E1E8F0", width=2)
        draw.text((110, y + 10), name, font=font(24, True), fill="#172B3A")
        draw.text((450, y + 12), time_text, font=font(22), fill="#526575")
        draw.text((545, y + 12), status, font=font(20, True), fill=color)

    # Chart.
    draw.rounded_rectangle((700, 290, 1240, 690), radius=22, fill="#F8FBFF", outline="#D5DFEA", width=2)
    draw.text((730, 315), "Last 7 days", font=font(28, True), fill="#172B3A")
    values = [(4, 1, 0), (3, 1, 1), (4, 0, 1), (5, 0, 0), (3, 2, 0), (4, 1, 0), (2, 1, 0)]
    for index, group in enumerate(values):
        x = 760 + index * 64
        base = 625
        for value, color in zip(group, ("#0B5CAD", "#B45309", "#B91C1C")):
            height = value * 22
            draw.rectangle((x, base - height, x + 38, base), fill=color)
            base -= height
    draw.line((745, 625, 1205, 625), fill="#9FB0C2", width=3)
    image.save(path)
    return path


HERO = make_hero()
DASHBOARD_MOCK = make_dashboard_mock()

# ---------------------------------------------------------------------------
# PowerPoint helpers
# ---------------------------------------------------------------------------
prs = Presentation()
prs.slide_width = I(SW)
prs.slide_height = I(SH)
BLANK = prs.slide_layouts[6]


def shape(slide, kind, x, y, w, h, fill=WHITE, line=None, radius=True):
    item = slide.shapes.add_shape(kind, I(x), I(y), I(w), I(h))
    if fill is None:
        item.fill.background()
    else:
        item.fill.solid()
        item.fill.fore_color.rgb = rgb(fill)
    if line is None:
        item.line.fill.background()
    else:
        item.line.color.rgb = rgb(line)
        item.line.width = Pt(1.2)
    return item


def text(slide, x, y, w, h, value, size=18, color=DARK, bold=False,
         align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, font_name=FONT, margin=0.02):
    box = slide.shapes.add_textbox(I(x), I(y), I(w), I(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = I(margin)
    frame.margin_top = frame.margin_bottom = I(margin)
    frame.vertical_anchor = valign
    lines = str(value).split("\n")
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        paragraph.space_after = Pt(4)
        run = paragraph.add_run()
        run.text = line
        run.font.name = font_name
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = rgb(color)
    return box


def bullets(slide, x, y, w, h, items, size=17, color=DARK, bullet_color=PRIMARY):
    box = slide.shapes.add_textbox(I(x), I(y), I(w), I(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = I(0.02)
    frame.margin_top = frame.margin_bottom = I(0.02)
    for index, item in enumerate(items):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.space_after = Pt(8)
        run = paragraph.add_run()
        run.text = f"•  {item}"
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.color.rgb = rgb(color)
    return box


def title(slide, kicker, heading, subtitle=None, number=None):
    shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, SW, 0.12, fill=PRIMARY)
    text(slide, 0.55, 0.32, 9.5, 0.3, kicker.upper(), size=12, color=PRIMARY, bold=True)
    text(slide, 0.55, 0.68, 12.1, 0.65, heading, size=30, color=DARK, bold=True)
    if subtitle:
        text(slide, 0.55, 1.34, 12.1, 0.45, subtitle, size=16, color=MUTED)
    if number is not None:
        text(slide, 12.3, 0.32, 0.55, 0.3, f"{number:02d}", size=12, color=MUTED, align=PP_ALIGN.RIGHT)
    shape(slide, MSO_SHAPE.RECTANGLE, 0.55, 7.12, 12.2, 0.02, fill=SLATE)
    text(slide, 0.55, 7.19, 8.5, 0.22, "AI reads  •  Rules decide  •  People confirm", size=10, color=MUTED)
    text(slide, 10.3, 7.19, 2.45, 0.22, "MediSaathi · SDG 3", size=10, color=MUTED, align=PP_ALIGN.RIGHT)


def card(slide, x, y, w, h, heading, body="", accent=PRIMARY, fill=WHITE, heading_size=18, body_size=14):
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill=fill, line=SLATE)
    shape(slide, MSO_SHAPE.RECTANGLE, x, y, 0.08, h, fill=accent)
    text(slide, x + 0.22, y + 0.16, w - 0.38, 0.4, heading, size=heading_size, color=DARK, bold=True)
    if body:
        text(slide, x + 0.22, y + 0.62, w - 0.4, h - 0.76, body, size=body_size, color=MUTED)


def chip(slide, x, y, w, label, fill=PALE_BLUE, color=PRIMARY, size=13):
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, 0.42, fill=fill)
    text(slide, x + 0.08, y + 0.07, w - 0.16, 0.28, label, size=size, color=color, bold=True,
         align=PP_ALIGN.CENTER)


def number_badge(slide, x, y, number, fill=PRIMARY, diameter=0.52):
    shape(slide, MSO_SHAPE.OVAL, x, y, diameter, diameter, fill=fill)
    text(slide, x, y + 0.04, diameter, diameter - 0.06, str(number), size=17, color=WHITE, bold=True,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)


def arrow(slide, x, y, w=0.55, h=0.45, color=PRIMARY, direction="right"):
    kind = {
        "right": MSO_SHAPE.RIGHT_ARROW,
        "down": MSO_SHAPE.DOWN_ARROW,
        "left": MSO_SHAPE.LEFT_ARROW,
    }[direction]
    return shape(slide, kind, x, y, w, h, fill=color)


def flow(slide, steps, y, x=0.55, total_w=12.2, h=0.9, colors=None, size=14):
    count = len(steps)
    arrow_w = 0.38
    gap = 0.12
    box_w = (total_w - (count - 1) * (arrow_w + gap)) / count
    current = x
    for index, step in enumerate(steps):
        fill = colors[index] if colors else (PALE_BLUE if index % 2 == 0 else PALE_TEAL)
        shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, current, y, box_w, h, fill=fill, line=SLATE)
        text(slide, current + 0.1, y + 0.12, box_w - 0.2, h - 0.2, step, size=size,
             color=DARK, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        current += box_w
        if index < count - 1:
            arrow(slide, current + 0.03, y + h / 2 - 0.18, w=arrow_w, h=0.36, color=MUTED)
            current += arrow_w + gap


def notes(slide, body: str):
    slide.notes_slide.notes_text_frame.text = body


def new_slide(kicker, heading, subtitle=None):
    slide = prs.slides.add_slide(BLANK)
    title(slide, kicker, heading, subtitle, number=len(prs.slides))
    return slide


# ---------------------------------------------------------------------------
# Slides
# ---------------------------------------------------------------------------
# 1. Title
slide = prs.slides.add_slide(BLANK)
shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, SW, SH, fill=DARK)
shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, 0.16, SH, fill=PRIMARY)
text(slide, 0.75, 0.65, 6.3, 0.35, "MEDISAATHI · SDG 3", size=14, color="8DB9E6", bold=True)
text(slide, 0.75, 1.35, 6.4, 1.7, "One routine.\nEvery medicine.\nUnderstood.", size=40, color=WHITE, bold=True)
text(slide, 0.75, 3.35, 5.9, 0.9, "Smart Medication Clarity Assistant\nEnglish · हिन्दी · मारवाड़ी", size=21, color="D5E6F5")
chip(slide, 0.75, 4.65, 2.1, "AI reads", fill="1E4E79", color=WHITE)
chip(slide, 3.0, 4.65, 2.35, "Rules decide", fill="1E4E79", color=WHITE)
chip(slide, 5.5, 4.65, 2.5, "People confirm", fill="1E4E79", color=WHITE)
text(slide, 0.75, 6.5, 6.2, 0.4, "From many prescriptions to one clear, safety-checked day", size=16, color="B9CCE0")
slide.shapes.add_picture(str(HERO), I(7.0), I(0.6), width=I(5.95), height=I(6.2))
notes(slide, "Open with the vision: an older adult or caregiver should not have to reconcile several doctors' prescriptions alone. MediSaathi reads, explains, and checks, but never prescribes or changes a medicine.")

# 2. Problem
slide = new_slide("The problem", "Many prescriptions. One patient.", "Different doctors, brands, and timings meet at the kitchen table.")
# Doctors left
for index, (name, color) in enumerate([("Doctor A", PRIMARY), ("Doctor B", TEAL), ("Doctor C", PURPLE)]):
    y = 2.0 + index * 1.35
    card(slide, 0.6, y, 2.6, 1.05, name, "Prescription", accent=color, heading_size=17, body_size=13)
    arrow(slide, 3.35, y + 0.32, w=0.65, h=0.4, color=color)
# Patient center
shape(slide, MSO_SHAPE.OVAL, 4.45, 2.65, 2.0, 2.0, fill=PALE_AMBER, line=AMBER)
text(slide, 4.45, 3.05, 2.0, 0.8, "Patient\n/ caregiver", size=20, color=AMBER, bold=True, align=PP_ALIGN.CENTER)
arrow(slide, 6.65, 3.45, w=0.65, h=0.4, color=AMBER)
# Questions right
for index, (heading, body, color) in enumerate(
    [("Hidden duplicates", "Same ingredient, different brands", RED),
     ("Hard to follow", "Before food? After food? Which time?", AMBER),
     ("No single view", "Safety and doses stay fragmented", PURPLE)]
):
    card(slide, 7.55, 2.0 + index * 1.35, 5.15, 1.05, heading, body, accent=color, heading_size=17, body_size=13)
chip(slide, 4.1, 5.75, 5.1, "Result: uncertainty and avoidable risk", fill=PALE_RED, color=RED, size=16)
notes(slide, "Polypharmacy patients, especially older adults, often receive prescriptions from several clinicians. Brand names hide shared ingredients. Timing instructions are easy to misread. The person or caregiver becomes the integration layer.")

# 3. Goals
slide = new_slide("Our goal", "Clarity, safety, and control — together")
for index, (heading, body, accent, fill) in enumerate(
    [("CLARITY", "One routine in the language the person understands", PRIMARY, PALE_BLUE),
     ("SAFETY", "Deterministic checks with a source and a severity", GREEN, PALE_TEAL),
     ("CONTROL", "Every extracted or suggested value is confirmed by the person", PURPLE, PALE_PURPLE)]
):
    x = 0.6 + index * 4.15
    card(slide, x, 2.0, 3.8, 2.35, heading, body, accent=accent, fill=fill, heading_size=23, body_size=16)
    shape(slide, MSO_SHAPE.OVAL, x + 1.45, 4.65, 0.9, 0.9, fill=accent)
    text(slide, x + 1.45, 4.79, 0.9, 0.45, str(index + 1), size=24, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
flow(slide, ["Fragmented prescriptions", "Structured medicine list", "Safety-checked routine", "Confirmed by the person"], y=5.95, h=0.78, size=13)
notes(slide, "The goal is not to replace a clinician. It is to make the regimen understandable, surface known issues with traceable sources, and keep the person in control of every value.")

# 4. User workflow
slide = new_slide("User workflow", "From paper to a tracked day", "Seven steps, with the person in control at every gate.")
steps = [("1", "Upload", PRIMARY), ("2", "Review", TEAL), ("3", "Enrich", PURPLE),
         ("4", "Accept", GREEN), ("5", "Safety", RED), ("6", "Schedule", AMBER), ("7", "Track", PRIMARY)]
for index, (number, label, color) in enumerate(steps):
    x = 0.55 + index * 1.8
    shape(slide, MSO_SHAPE.OVAL, x + 0.38, 2.0, 0.85, 0.85, fill=color)
    text(slide, x + 0.38, 2.16, 0.85, 0.4, number, size=24, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    text(slide, x, 2.98, 1.55, 0.45, label, size=17, color=DARK, bold=True, align=PP_ALIGN.CENTER)
    if index < len(steps) - 1:
        arrow(slide, x + 1.42, 2.22, w=0.36, h=0.35, color=MUTED)
card(slide, 0.8, 4.05, 3.75, 1.65, "Human gates", "Correct each field\nConfirm uncertain values\nSelect suggestions\nAccept schedule", accent=PURPLE, heading_size=19, body_size=15)
card(slide, 4.8, 4.05, 3.75, 1.65, "Deterministic gates", "Source grounding\nIngredient resolution\nRule-based findings\nConflict detection", accent=GREEN, heading_size=19, body_size=15)
card(slide, 8.8, 4.05, 3.75, 1.65, "Outputs", "One daily timeline\nOpen issues with sources\nDose history and 7-day chart", accent=PRIMARY, heading_size=19, body_size=15)
notes(slide, "Walk through the workflow. The important point is that the LLM never writes directly into a confirmed medicine. The person reviews, corrects, enriches, and accepts. Safety and scheduling then run deterministically.")

# 5. AI workflow
slide = new_slide("AI workflow", "AI reads and structures. It does not decide safety.")
flow(slide, ["Prescription / pack", "OCR text", "LLM JSON", "Schema + grounding", "Reviewable fields"], y=1.95, h=0.9, size=14)
# Grounding detail
card(slide, 0.65, 3.35, 4.0, 2.65, "Grounding check", "Value found in source?\nSnippet found?\nConfidence ≥ 0.6?\nNo → empty + uncertain", accent=AMBER, fill=PALE_AMBER, heading_size=20, body_size=16)
card(slide, 4.9, 3.35, 3.7, 2.65, "Product-detail sources", "Knowledge base\nPack photo\nTrusted web pages\nAlways show provenance", accent=PURPLE, fill=PALE_PURPLE, heading_size=19, body_size=16)
card(slide, 8.85, 3.35, 3.85, 2.65, "What AI never does", "No invented ingredients\nNo regimen from a pack/web page\nNo severity decisions\nNo automatic changes", accent=RED, fill=PALE_RED, heading_size=19, body_size=16)
chip(slide, 3.5, 6.35, 6.35, "Only OCR text / page text / instruction text is sent", fill=PALE_BLUE, color=PRIMARY, size=15)
notes(slide, "Extraction is grounded: every value must be found in the source text by approximate matching. Low confidence or a missing snippet marks the field uncertain. Product details may come from the KB, a pack, or trusted web pages, but dose, frequency, meal relation, and duration only come from the prescription or the user.")

# 6. Safety workflow
slide = new_slide("Safety workflow", "Deterministic checks with traceable rules")
flow(slide, ["Confirmed medicines", "Ingredient resolver", "Knowledge snapshot", "Pure checks", "Findings + coverage"], y=1.9, h=0.85, size=13)
checks = [
    ("Duplicate + exposure", "mg/day, unit aware", PRIMARY),
    ("Interactions", "rule severity + source", RED),
    ("Dose limits", "age bands", AMBER),
    ("Monitoring", "narrow window", PURPLE),
    ("Allergy / condition", "normalised match", TEAL),
    ("Missing / mismatch", "verification required", MUTED),
]
for index, (heading, body, color) in enumerate(checks):
    x = 0.6 + (index % 3) * 4.15
    y = 3.25 + (index // 3) * 1.45
    card(slide, x, y, 3.8, 1.2, heading, body, accent=color, heading_size=17, body_size=13)
chip(slide, 4.15, 6.3, 5.0, "Same input → same findings · no LLM · no network", fill=PALE_TEAL, color=TEAL, size=15)
notes(slide, "The safety core is pure Python. It sorts inputs, uses Decimal for exposure, and copies severity, explanation, and source from curated rules. Findings have stable fingerprints and input hashes so review state survives only when the relevant inputs are unchanged.")

# 7. Architecture
slide = new_slide("System architecture", "A layered backend behind one API", "React frontend · FastAPI · SQLite · private files · provider-neutral gateways")
# Frontend
card(slide, 0.55, 2.0, 2.35, 1.25, "Browser", "React 18 · Vite\nTailwind · React Query", accent=PRIMARY, heading_size=18, body_size=14)
arrow(slide, 2.98, 2.45, w=0.55, h=0.35)
# API
card(slide, 3.62, 2.0, 2.25, 1.25, "FastAPI", "REST /api/v1\nPydantic · OpenAPI", accent=TEAL, heading_size=18, body_size=14)
arrow(slide, 5.95, 2.45, w=0.55, h=0.35)
# Services
card(slide, 6.6, 2.0, 2.55, 1.25, "Services", "Transactions · orchestration\nOCR · extraction · lookup", accent=PURPLE, heading_size=18, body_size=14)
arrow(slide, 9.23, 2.45, w=0.55, h=0.35)
# Cores
card(slide, 9.87, 2.0, 2.9, 1.25, "Pure cores", "Safety · scheduler · resolver\nRegimen · reminders · phrases", accent=GREEN, heading_size=18, body_size=14)
# Lower boxes
card(slide, 0.55, 4.15, 2.35, 1.5, "Data", "SQLite · SQLAlchemy\nPrivate uploads\nVersioned KB files", accent=AMBER, heading_size=18, body_size=14)
card(slide, 3.62, 4.15, 2.25, 1.5, "OCR", "PyMuPDF text layer\nTesseract eng + hin\nConfidence per page", accent=PRIMARY, heading_size=18, body_size=14)
card(slide, 6.6, 4.15, 2.55, 1.5, "LLM Gateway", "OpenAI · Groq · Gemini\nOpenAI-compatible\nJSON modes · grounding", accent=PURPLE, heading_size=18, body_size=14)
card(slide, 9.87, 4.15, 2.9, 1.5, "Search Gateway", "Tavily adapter\nDomain allow-list\nConsent before web call", accent=TEAL, heading_size=18, body_size=14)
chip(slide, 3.65, 6.15, 6.0, "Import boundaries enforced · Secrets stay in environment", fill=LIGHT, color=MUTED, size=14)
notes(slide, "The API layer validates requests and maps errors. Services handle transactions and integrations. Pure cores contain the deterministic logic. SQLite and private uploads hold data; the LLM and Search gateways are the only modules that know vendors.")

# 8. Tech stack
slide = new_slide("Technology", "Chosen for a reliable one-day-build MVP")
stack = [
    ("Frontend", "React 18 · Vite · Tailwind\nReact Router · TanStack Query\nRecharts · Vitest", PRIMARY, PALE_BLUE),
    ("Backend", "Python 3.11+ · FastAPI\nPydantic v2 · SQLAlchemy 2\npytest · Hypothesis", TEAL, PALE_TEAL),
    ("AI & OCR", "Tesseract eng + hin · PyMuPDF\nProvider-neutral LLM Gateway\nTavily Search Gateway", PURPLE, PALE_PURPLE),
    ("Data", "SQLite · private upload volume\nVersioned JSON knowledge base\nPhrase files with review flags", AMBER, PALE_AMBER),
    ("Quality", "Deterministic pure cores\nProperty-test-ready functions\nIntegration tests with fake providers", GREEN, PALE_TEAL),
    ("DevOps", "Dockerfiles per service\nNginx API proxy · Compose\nMakefile · health checks", RED, PALE_RED),
]
for index, (heading, body, accent, fill) in enumerate(stack):
    x = 0.6 + (index % 3) * 4.15
    y = 2.0 + (index // 3) * 2.2
    card(slide, x, y, 3.8, 1.9, heading, body, accent=accent, fill=fill, heading_size=19, body_size=14)
notes(slide, "The stack keeps the MVP simple: one SQLite file, one FastAPI process, one React app. Provider registries mean the LLM or search vendor can change by configuration, not code. The same Docker images were built and smoke-tested.")

# 9. Features
slide = new_slide("Feature map", "Everything the person needs, in one place")
features = [
    ("01", "Multi-prescription intake", "JPG · PNG · PDF · manual entry", PRIMARY),
    ("02", "Review + provenance", "Every value editable and sourced", PURPLE),
    ("03", "Safety analysis", "Duplicates · interactions · limits", RED),
    ("04", "Daily schedule", "Seven slots · conflicts shown", AMBER),
    ("05", "Reminders + history", "Taken · Skipped · Missed", TEAL),
    ("06", "Accessible languages", "English · Hindi · Marwari", GREEN),
]
for index, (number, heading, body, color) in enumerate(features):
    x = 0.6 + (index % 3) * 4.15
    y = 2.0 + (index // 3) * 2.15
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, 3.8, 1.85, fill=WHITE, line=SLATE)
    number_badge(slide, x + 0.2, y + 0.2, number, fill=color)
    text(slide, x + 0.9, y + 0.22, 2.65, 0.45, heading, size=17, color=DARK, bold=True)
    text(slide, x + 0.25, y + 0.92, 3.3, 0.65, body, size=14, color=MUTED)
notes(slide, "These are the main screens and capabilities: upload and manual entry, review with provenance, safety analysis, schedule, reminders/history, and accessible multilingual interface.")

# 10. Trust and privacy
slide = new_slide("Trust & privacy", "Safety and data protection are design constraints")
trust = [
    ("Rules decide", "No LLM call in the safety core", GREEN, PALE_TEAL),
    ("Sources shown", "Every rule has citation + review status", PRIMARY, PALE_BLUE),
    ("Consent first", "Web notice + trusted domain allow-list", PURPLE, PALE_PURPLE),
    ("Data stays local", "SQLite · random file names · delete cascade", AMBER, PALE_AMBER),
]
for index, (heading, body, accent, fill) in enumerate(trust):
    x = 0.6 + (index % 2) * 6.25
    y = 2.0 + (index // 2) * 1.85
    card(slide, x, y, 5.95, 1.55, heading, body, accent=accent, fill=fill, heading_size=20, body_size=15)
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.6, 6.0, 12.1, 0.65, fill=DARK)
text(slide, 0.85, 6.14, 11.6, 0.35, "Web results supply product details only — never safety rules. Uploaded data is never sold or sent for advertising.", size=15, color=WHITE, align=PP_ALIGN.CENTER)
notes(slide, "No patient name or profile is sent to an LLM. Search sends only medicine name, manufacturer, and dosage form. Web pages supply product details only. The knowledge base is labelled demonstration data. Profiles and their files can be deleted completely.")

# 11. Scheduling and dose tracking
slide = new_slide("Scheduling & tracking", "A routine that respects meals, sleep, and real life")
# Timeline on left
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.6, 1.95, 7.2, 4.7, fill=LIGHT, line=SLATE)
slots = [("07:00", "Synthroid", "empty stomach"), ("08:30", "Panadol", "after food"),
         ("13:30", "Nuromol", "after lunch"), ("20:30", "Coumadin", "after dinner")]
for index, (time_text, name, note) in enumerate(slots):
    y = 2.25 + index * 1.02
    chip(slide, 0.95, y, 1.15, time_text, fill=PRIMARY, color=WHITE, size=15)
    text(slide, 2.35, y + 0.03, 2.2, 0.35, name, size=18, color=DARK, bold=True)
    text(slide, 4.75, y + 0.05, 2.65, 0.35, note, size=14, color=MUTED)
    if index < len(slots) - 1:
        shape(slide, MSO_SHAPE.RECTANGLE, 1.48, y + 0.47, 0.05, 0.48, fill=SLATE)
card(slide, 8.15, 1.95, 4.6, 1.4, "Conflict, not a silent fix", "Synthroid + Tums\nNeed ≥ 4 h, got 1 h", accent=RED, fill=PALE_RED, heading_size=18, body_size=15)
card(slide, 8.15, 3.6, 4.6, 1.25, "Dose state", "Pending → Taken / Skipped\nPending → Missed after grace", accent=TEAL, fill=PALE_TEAL, heading_size=18, body_size=14)
card(slide, 8.15, 5.1, 4.6, 1.55, "History", "Taken · Skipped · Missed · Pending\n7-day chart · filters by date and medicine", accent=PRIMARY, fill=PALE_BLUE, heading_size=18, body_size=14)
notes(slide, "The scheduler uses minutes relative to wake-up, meal offsets, and documented count-only mappings. Conflicts are reported, never silently fixed. Accepted schedules create dose events; missed status is set by sync after the grace window.")

# 12. Languages and accessibility
slide = new_slide("Inclusive by design", "The same information, in the person's language")
for index, (language, sample, note, color) in enumerate(
    [("English", "After food", "Default interface", PRIMARY),
     ("हिन्दी", "खाना खाने के बाद", "Full interface + instructions", TEAL),
     ("मारवाड़ी", "जीमण रै पछै", "Draft phrases, Hindi fallback", PURPLE)]
):
    x = 0.6 + index * 4.15
    card(slide, x, 2.0, 3.8, 2.1, language, f"{sample}\n\n{note}", accent=color, heading_size=22, body_size=16)
# Accessibility strip
access = [("18 px", "base text"), ("48 px", "controls"), ("4.5:1", "contrast"), ("A–Z", "keyboard + focus"), ("Icon + text", "never colour alone")]
for index, (big, small) in enumerate(access):
    x = 0.6 + index * 2.45
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, 4.75, 2.2, 1.25, fill=LIGHT, line=SLATE)
    text(slide, x, 4.97, 2.2, 0.38, big, size=21, color=PRIMARY, bold=True, align=PP_ALIGN.CENTER)
    text(slide, x + 0.1, 5.45, 2.0, 0.35, small, size=12, color=MUTED, align=PP_ALIGN.CENTER)
notes(slide, "English and Hindi have key parity. Marwari entries are drafts with reviewed:false and fall back to Hindi with a notice. The UI uses 18px root text, 48px controls, visible focus, icon+text indicators, and no raw translation keys.")

# 13. Demo scenario
slide = new_slide("Demonstration", "One patient. Two doctors. Six medicines.")
# Left scenario flow
card(slide, 0.55, 1.9, 4.2, 1.1, "Dr. Sharma", "Panadol · Coumadin · Synthroid", accent=PRIMARY, heading_size=18, body_size=14)
card(slide, 0.55, 3.2, 4.2, 1.1, "Dr. Verma", "Tylenol · Nuromol · Tums · Digene", accent=TEAL, heading_size=18, body_size=14)
arrow(slide, 4.9, 3.25, w=0.55, h=0.4)
card(slide, 5.6, 1.9, 3.0, 1.1, "Duplicate", "Panadol + Tylenol", accent=RED, heading_size=17, body_size=13)
card(slide, 5.6, 3.2, 3.0, 1.1, "Interaction", "Coumadin + Nuromol", accent=RED, heading_size=17, body_size=13)
card(slide, 5.6, 4.5, 3.0, 1.1, "Conflict", "Synthroid + Tums", accent=AMBER, heading_size=17, body_size=13)
slide.shapes.add_picture(str(DASHBOARD_MOCK), I(8.85), I(1.85), width=I(4.0), height=I(4.65))
notes(slide, "The demo is fully fictional. It covers duplicate ingredients, an interaction, monitoring, a condition caution, a separation conflict, an ambiguous item, and an item with only name/manufacturer/timing. The dashboard mock shows the resulting counts and today's doses.")

# 14. Benefits
slide = new_slide("Benefits & impact", "Value for every person around the medicine routine")
benefits = [
    ("Patient", "Understands what, when, and why — in their language", PRIMARY, PALE_BLUE),
    ("Caregiver", "One shared routine and a clear list of open issues", TEAL, PALE_TEAL),
    ("Doctor / pharmacist", "Structured review with sources instead of a pile of strips", PURPLE, PALE_PURPLE),
    ("Health system", "Fewer preventable errors, better-informed conversations", GREEN, PALE_TEAL),
]
for index, (heading, body, accent, fill) in enumerate(benefits):
    x = 0.6 + (index % 2) * 6.25
    y = 2.0 + (index // 2) * 1.85
    card(slide, x, y, 5.95, 1.55, heading, body, accent=accent, fill=fill, heading_size=21, body_size=15)
flow(slide, ["Less confusion", "Safer conversations", "Better adherence", "SDG 3"], y=6.0, h=0.7, size=14)
notes(slide, "The benefits are qualitative and tied to the workflow: clarity, better conversations, safer tracking, and support for SDG 3. We do not claim clinical outcome improvements without evidence.")

# 15. MVP and limitations
slide = new_slide("MVP today", "Working end-to-end — with clear boundaries")
card(slide, 0.6, 1.95, 5.95, 4.5, "Working in the MVP", "", accent=GREEN, fill=PALE_TEAL, heading_size=22)
bullets(slide, 0.95, 2.7, 5.2, 3.4, [
    "Upload, OCR, grounded extraction",
    "Review, enrichment, pack scans",
    "Safety + schedule + reminders",
    "English / Hindi / Marwari fallback",
    "Demo patient and Docker deployment",
], size=17)
card(slide, 6.8, 1.95, 5.95, 4.5, "Limitations", "", accent=AMBER, fill=PALE_AMBER, heading_size=22)
bullets(slide, 7.15, 2.7, 5.2, 3.5, [
    "Handwriting is harder than printed OCR",
    "Demonstration KB is incomplete",
    "Reminders only while the browser is open",
    "No login, cloud sync, or multi-user accounts",
    "SQLite, no migrations, not a medical device",
], size=17)
notes(slide, "Be explicit about what is and is not built. The MVP is an end-to-end demonstration, not a certified medical product. The safety data is incomplete and labelled. Handwriting, browser-only reminders, and single-machine storage are known limits.")

# 16. Roadmap / close
slide = new_slide("What comes next", "From a working MVP to a reviewed service")
roadmap = [
    ("1", "Validate", "Clinician review of rules and phrases", PRIMARY),
    ("2", "Expand", "More sourced medicines and languages", TEAL),
    ("3", "Harden", "Migrations, auth, backups, monitoring", PURPLE),
    ("4", "Integrate", "Caregiver sharing and clinical workflow", AMBER),
]
for index, (number, heading, body, color) in enumerate(roadmap):
    x = 0.6 + index * 3.1
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, 2.05, 2.8, 2.2, fill=WHITE, line=SLATE)
    number_badge(slide, x + 0.2, 2.25, number, fill=color)
    text(slide, x + 0.2, 3.0, 2.4, 0.4, heading, size=21, color=DARK, bold=True)
    text(slide, x + 0.2, 3.55, 2.4, 0.6, body, size=14, color=MUTED)
    if index < len(roadmap) - 1:
        arrow(slide, x + 2.83, 2.9, w=0.28, h=0.35, color=MUTED)
shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 1.4, 4.95, 10.55, 1.25, fill=DARK)
text(slide, 1.7, 5.2, 9.95, 0.4, "AI reads. Rules decide. People confirm.", size=28, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
text(slide, 1.7, 5.72, 9.95, 0.3, "MediSaathi — one clear routine for every medicine", size=16, color="B9CCE0", align=PP_ALIGN.CENTER)
notes(slide, "Close on the roadmap: clinical review, broader sourced content, production hardening, and integration. The core principle stays the same: AI reads, rules decide, people confirm.")

# Save
output = ROOT / "MediSaathi-Project.pptx"
prs.save(output)
print(f"Wrote {output} ({len(prs.slides)} slides)")