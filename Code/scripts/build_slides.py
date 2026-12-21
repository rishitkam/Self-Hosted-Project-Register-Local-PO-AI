"""Build docs/Presentation.pptx."""
import re
from datetime import datetime
from pathlib import Path

from build_report import numbers
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.dml import MSO_THEME_COLOR as C
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches as I
from pptx.util import Pt

DOCS = Path(__file__).resolve().parents[1] / "docs"
N = numbers()
Q = N["readers"]["ollama:qwen3:4b"]
prs = Presentation()
prs.slide_width, prs.slide_height = I(13.333), I(7.5)

# Theme: petrol and amber, as in the app
theme = next(r.target_part for r in prs.slide_master.part.rels.values() if r.reltype.endswith("/theme"))
xml = theme.blob.decode("utf-8")
for tag, color in {"dk1": "17262B", "lt1": "FFFFFF", "dk2": "17424D", "lt2": "EAF1F3", "accent1": "2F7486",
                   "accent2": "C8801E", "accent3": "A8321A", "accent4": "9DB0B6", "accent5": "1D6240",
                   "accent6": "53666D"}.items():
    xml = re.sub(rf"(<a:{tag}>).*?(</a:{tag}>)", rf'\1<a:srgbClr val="{color}"/>\2', xml, flags=re.S)
xml = re.sub(r'(<a:(?:major|minor)Font>\s*<a:latin typeface=")[^"]*', r"\1Arial", xml)
theme._blob = xml.encode("utf-8")

# One title position for all content slides, set once in the layout
layout = prs.slide_layouts[5]
t = layout.placeholders[0]
t.left, t.top, t.width, t.height = I(.7), I(.45), I(11.9), I(1.0)
for ph in list(layout.placeholders)[1:]:
    ph._element.getparent().remove(ph._element)
body = t.text_frame._txBody
body.find(qn("a:bodyPr")).set("anchor", "t"), body.find(qn("a:bodyPr")).set("lIns", "0")
style = prs.slide_master._element.find(qn("p:txStyles")).find(qn("p:titleStyle")).find(qn("a:lvl1pPr"))
style.set("algn", "l")
run = style.find(qn("a:defRPr"))
run.set("sz", "3200"), run.set("b", "1")
run.find(qn("a:solidFill")).find(qn("a:schemeClr")).set("val", "tx2")


def text(slide, x, y, w, h, lines, size=16, color=C.TEXT_1, bold=False, align=PP_ALIGN.LEFT, gap=6, anchor=MSO_ANCHOR.TOP):
    frame = slide.shapes.add_textbox(I(x), I(y), I(w), I(h)).text_frame
    fill_text(frame, lines, size, color, bold, align, gap, anchor)


def fill_text(frame, lines, size, color, bold=False, align=PP_ALIGN.LEFT, gap=6, anchor=MSO_ANCHOR.TOP):
    frame.word_wrap, frame.vertical_anchor = True, anchor
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    for i, line in enumerate([lines] if isinstance(lines, str) else lines):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.alignment, p.space_after = align, Pt(gap)
        for j, part in enumerate(line.split("**")):  # **bold**
            if part:
                r = p.add_run()
                r.text, r.font.size, r.font.bold, r.font.color.theme_color = part, Pt(size), bold or j % 2 == 1, color


def box(slide, x, y, w, h, title, sub="", fill=C.BACKGROUND_2, color=C.TEXT_1, size=16):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, I(x), I(y), I(w), I(h))
    s.adjustments[0] = .07
    s.fill.solid()
    s.fill.fore_color.theme_color = fill
    s.line.fill.background()
    s.shadow.inherit = False
    fill_text(s.text_frame, [f"**{title}**"] + ([sub] if sub else []), size, color, align=PP_ALIGN.CENTER, gap=2,
              anchor=MSO_ANCHOR.MIDDLE)
    s.text_frame.margin_left = s.text_frame.margin_right = I(.18)
    if sub:
        for r in s.text_frame.paragraphs[1].runs:
            r.font.size = Pt(size - 2)
    return s


def arrow(slide, x1, y1, x2, y2, both=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, I(x1), I(y1), I(x2), I(y2))
    c.line.color.theme_color, c.line.width = C.ACCENT_6, Pt(1.75)
    line = c.line._get_or_add_ln()
    for tag in (["a:headEnd"] if both else []) + ["a:tailEnd"]:
        line.append(line.makeelement(qn(tag), {"type": "triangle"}))


def picture(slide, name, x, y, w, alt, crop=(0, 0)):
    pic = slide.shapes.add_picture(str(DOCS / "images" / name), I(x), I(y))
    pic.crop_top, pic.crop_bottom = crop
    ratio = pic.height * (1 - sum(crop)) / pic.width
    pic.width = I(w)
    pic.height = int(pic.width * ratio)
    pic.line.color.theme_color, pic.line.width = C.ACCENT_4, Pt(.75)
    pic._element.nvPicPr.cNvPr.set("descr", alt)


def slide(title, notes):
    s = prs.slides.add_slide(layout)
    s.shapes.title.text = title
    s.notes_slide.notes_text_frame.text = notes
    return s


# 1 -----------------------------------------------------------------------------
s = slide("Project register with a local purchase-order reader",
          "Good morning. A consulting company keeps its projects in an old CRM and in Excel lists. This register replaces "
          "both. It runs on one computer in the office, and it can read purchase orders with a model that also runs there.")
s.background.fill.solid()
s.background.fill.fore_color.theme_color = C.TEXT_2
title = s.shapes.title
title.left, title.top, title.width, title.height = I(.7), I(2.1), I(4.9), I(2.4)
title.text_frame.paragraphs[0].runs[0].font.color.theme_color = C.BACKGROUND_1
text(s, .7, 4.75, 4.9, 1, ["Challenge III, GIZ 2027", "Rishit Kamboj, 21 December 2026"], 16, C.BACKGROUND_2)
picture(s, "dashboard.png", 6.0, 1.55, 6.7, "Overview page with overdue invoices and yearly budgets")

# 2 -----------------------------------------------------------------------------
s = slide("One place replaces the CRM and the Excel lists",
          "On the left are the problems that the register is meant to solve. On the right is what it does about each of them. "
          "You will see every one of these points in the live demo.")
rows = [("Project numbers given by hand", "YY.PP.NNN is assigned when a project is saved"),
        ("Budgets spread over several sheets", "One budget per year, checked against the contract"),
        ("Overdue invoices noticed late", "Overdue count on every page, with days late"),
        ("Purchase orders typed in", "A local model reads them, a person confirms"),
        ("Nobody knows who changed what", "Change log with old and new value")]
text(s, .7, 1.6, 4.6, .4, "Before", 16, C.ACCENT_6, True)
text(s, 6.3, 1.6, 6.3, .4, "Now", 16, C.TEXT_2, True)
for i, (old, new) in enumerate(rows):
    y = 2.1 + i * .95
    box(s, .7, y, 4.6, .78, old, size=15)
    arrow(s, 5.42, y + .39, 6.18, y + .39)
    box(s, 6.3, y, 6.3, .78, new, fill=C.TEXT_2, color=C.BACKGROUND_1, size=15)

# 3 -----------------------------------------------------------------------------
s = slide("Everything runs inside the company network",
          "The app is one Python process with one SQLite file. The model can run on the same computer. Public addresses and "
          "cloud models are refused. I chose SQLite and not PostgreSQL, because few people write at the same time. Reading an order takes about half a minute, so it runs in the background.")
frame = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, I(.7), I(1.6), I(11.9), I(3.75))
frame.adjustments[0] = .04
frame.fill.background()
frame.line.color.theme_color, frame.line.width, frame.shadow.inherit = C.ACCENT_4, Pt(1.25), False
box(s, 1.1, 2.8, 2.3, 1.3, "Browser", "Admin or PM")
hub = box(s, 4.9, 2.0, 3.7, 2.95, "Web app", "Python, FastAPI", C.TEXT_2, C.BACKGROUND_1, 20)
box(s, 10.0, 2.0, 2.3, 1.3, "Local model", "Ollama or similar")
box(s, 10.0, 3.65, 2.3, 1.3, "SQLite", "plus PDF folder")
arrow(s, 3.5, 3.45, 4.8, 3.45, True)
arrow(s, 8.7, 2.65, 9.9, 2.65, True)
arrow(s, 8.7, 4.3, 9.9, 4.3, True)
text(s, .7, 5.65, 11.9, 1.4, ["**No cloud:** public model addresses and cloud models are refused",
                              "**Two roles:** the server checks rights on every request; a PM sees only own projects",
                              "**SQLite, not PostgreSQL:** few people write at once, and there is no database server to maintain"], 16)

# 4 -----------------------------------------------------------------------------
s = slide("Unique numbers, exact amounts, logged changes",
          "Each number has three parts: year, practice area and a running number. The task did not define PP, so I use a "
          "practice area. Overdue is calculated from the dates, so the alert is always current. The change log can only grow.")
for x, part, label in ((.7, "27", "start year"), (3.0, "02", "practice area"), (5.3, "014", "running number")):
    box(s, x, 1.65, 2.1, 1.35, part, fill=C.TEXT_2, color=C.BACKGROUND_1, size=44)
    text(s, x, 3.1, 2.1, .4, label, 14, C.ACCENT_6, align=PP_ALIGN.CENTER)
text(s, 7.9, 1.75, 4.7, 1.8, ["**No number twice**", "In a test, 8 parallel writers created 40 projects and got 40 different numbers."], 16)
for x, head, sub in ((.7, "Money in cents", "Decimals are not exact in binary. Budgets are split over the years by months."),
                     (4.75, "No lost changes", "An old form cannot overwrite newer data. The second person gets a message."),
                     (8.8, "Change log", "Old and new value of every change. Entries cannot be edited in the app.")):
    b = box(s, x, 4.15, 3.8, 2.3, head, sub, size=18)

# 5 -----------------------------------------------------------------------------
s = slide("The model suggests, a person decides",
          "The order is on the left, the values are on the right. In this order, the client calculated the VAT wrongly, and the "
          "app points to it. Nothing is saved until a person has dealt with every warning.")
picture(s, "review.png", .7, 1.6, 7.1, "Confirmation screen with PDF and extracted fields", (.1, .16))
text(s, 8.2, 1.6, 4.4, 5.2, ["**1. Read**  Text that cannot be seen on the page is removed", "**2. Copy**  The model copies values as printed",
                            "**3. Convert**  Code turns them into amounts and dates",
                            "**4. Check**  Each value must be in the PDF, and the sums must match",
                            "**5. Confirm**  A person handles every warning, then saves"], 17, gap=16)

# 6 -----------------------------------------------------------------------------
names = {"ollama:qwen3:4b": "qwen3:4b", "ollama:granite3.3:2b": "granite3.3:2b", "rules": "Search rules"}
s = slide(f"qwen3:4b read {Q['exam']['correct']} of {Q['exam']['total']} fields right on new orders",
          f"The light bars show difficult orders that were also used to improve the checks, so they look better than they "
          f"should. The dark bars are the honest test: 15 orders that were kept apart until the reader was finished "
          f"and never used to change anything. {Q['silent']} of the wrong values had no warning. This is why a person always confirms.")
cd = CategoryChartData()
cd.categories = list(names.values())
for label, part in (("18 difficult orders, used to improve the checks", "hard"), ("15 exam orders, never seen before", "exam")):
    cd.add_series(label, [N["readers"][k][part]["correct"] / N["readers"][k][part]["total"] for k in names])
chart = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, I(.7), I(1.6), I(7.2), I(4.9), cd).chart
chart.has_title, chart.has_legend = True, True
chart.chart_title.text_frame.text = "Fields read exactly right"
f = chart.chart_title.text_frame.paragraphs[0].runs[0].font
f.size, f.bold = Pt(14), True
chart.legend.position, chart.legend.include_in_layout, chart.legend.font.size = XL_LEGEND_POSITION.BOTTOM, False, Pt(13)
chart.value_axis.visible, chart.value_axis.has_major_gridlines = False, False
chart.value_axis.minimum_scale, chart.value_axis.maximum_scale = 0, 1.1
chart.category_axis.tick_labels.font.size = Pt(14)
plot = chart.plots[0]
plot.gap_width, plot.overlap, plot.has_data_labels = 60, -5, True
plot.data_labels.number_format, plot.data_labels.number_format_is_linked = "0%", False
plot.data_labels.font.size, plot.data_labels.position = Pt(14), XL_LABEL_POSITION.OUTSIDE_END
for series, color in zip(plot.series, (C.ACCENT_4, C.ACCENT_1)):
    series.format.fill.solid()
    series.format.fill.fore_color.theme_color = color
box(s, 8.4, 1.75, 4.2, 2.2, f"{Q['exam']['wrong']} of {Q['exam']['total']} fields wrong, {Q['silent']} without a warning", "So a person always compares the values with the PDF before saving", C.TEXT_2, C.BACKGROUND_1, 17)
box(s, 8.4, 4.2, 4.2, 2.3, "Attack by hidden text", "White text in a PDF made the first version return 999.999 €. Invisible text is now removed and reported.", C.ACCENT_3, C.BACKGROUND_1, 17)
text(s, .7, 6.65, 11.9, .4, "Synthetic orders, written by AI, with nine fields each. The answers of the exam orders were fixed before the first run.", 12, C.ACCENT_6)

# 7 -----------------------------------------------------------------------------
s = slide("Next step: a pilot with real orders",
          "Before real use, three things are needed: a measurement with real orders, text recognition for scans, and HTTPS with a "
          "nightly backup. "
          "Now I will show you the running system.")
text(s, .7, 1.65, 5.6, .4, "Before real use", 18, C.TEXT_2, True)
for i, (head, sub) in enumerate((("Measure on 30 to 50 real orders", "All orders so far are synthetic"),
                                 ("Add text recognition for scans", "Scans are refused with an explanation"),
                                 ("Set up HTTPS and a nightly backup", "Steps are in the README"))):
    box(s, .7, 2.2 + i * 1.45, 5.6, 1.25, head, sub, size=17)
text(s, 7.0, 1.65, 5.6, .4, "Live demo, 10 minutes", 18, C.TEXT_2, True)
text(s, 7.0, 2.25, 5.6, 4.3, ["**1.** Overview and overdue invoices", "**2.** New project with automatic number",
                             "**3.** Purchase order, warning, confirmation", "**4.** Order with hidden text",
                             "**5.** Project manager view", "**6.** Excel import, undo and export", "**7.** Change log, German interface"], 18, gap=13)

p = prs.core_properties  # python-pptx starts from a template with the name of its author
p.title, p.author, p.last_modified_by = "Project register with a local purchase-order reader", "Rishit Kamboj", "Rishit Kamboj"
p.created = p.modified = datetime.now()
prs.save(DOCS / "Presentation.pptx")
print("docs/Presentation.pptx written")
