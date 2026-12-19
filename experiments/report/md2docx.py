"""Convert the consolidated report (a limited Markdown subset) to .docx with python-docx."""
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

src, out = sys.argv[1], sys.argv[2]
lines = open(src, encoding="utf-8").read().splitlines()

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
for side in ("left_margin", "right_margin"):
    setattr(sec, side, Cm(2.2))
sec.top_margin = sec.bottom_margin = Cm(2.2)
TEXT_W = sec.page_width - sec.left_margin - sec.right_margin

st = doc.styles
st["Normal"].font.name = "Calibri"
st["Normal"].font.size = Pt(11)
st["Normal"].paragraph_format.space_after = Pt(4)
for name, size in (("Title", 20), ("Heading 1", 15), ("Heading 2", 12.5), ("Heading 3", 11.5)):
    s = st[name]
    s.font.name = "Calibri"
    s.font.size = Pt(size)
    s.font.bold = True
    s.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    s.paragraph_format.space_before = Pt(12 if name != "Title" else 0)
    s.paragraph_format.space_after = Pt(6)
    s.paragraph_format.keep_with_next = True
    rpr = s.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(a), "Calibri")
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        fonts.attrib.pop(qn(a), None)

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def add_inline(par, text, size=None, bold=False):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            # bold may contain code spans
            for sub in re.split(r"(`[^`]+`)", part[2:-2]):
                if not sub:
                    continue
                r = par.add_run(sub[1:-1] if sub.startswith("`") else sub)
                r.bold = True
                if sub.startswith("`"):
                    r.font.name = "Consolas"
                if size:
                    r.font.size = size
        elif part.startswith("`") and part.endswith("`"):
            r = par.add_run(part[1:-1])
            r.font.name = "Consolas"
            r.font.size = size or Pt(10)
            r.bold = bold
        else:
            r = par.add_run(part)
            r.bold = bold
            if size:
                r.font.size = size


def shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def add_table(rows, indent_cm=0.0):
    header, body = rows[0], rows[2:]
    ncol = len(header)
    t = doc.add_table(rows=1 + len(body), cols=ncol)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    # column widths proportional to the longest text, with a floor
    lens = [max(len(r[i]) if i < len(r) else 0 for r in [header] + body) for i in range(ncol)]
    weights = [max(6, min(l, 60)) for l in lens]
    width = TEXT_W - Cm(indent_cm)
    widths = [int(width * w / sum(weights)) for w in weights]
    small = Pt(9) if ncol >= 6 else Pt(9.5)
    for ri, row in enumerate([header] + body):
        for ci in range(ncol):
            cell = t.rows[ri].cells[ci]
            cell.width = widths[ci]
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            add_inline(p, row[ci] if ci < len(row) else "", size=small, bold=(ri == 0))
            if ri == 0:
                shade(cell, "DCE6F0")
    # repeat header row on new pages
    trpr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trpr.append(th)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


i = 0
first_h1 = True
while i < len(lines):
    raw = lines[i]
    line = raw.rstrip()
    stripped = line.lstrip()
    indent = len(line) - len(stripped)
    if not stripped:
        i += 1
        continue
    if stripped.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            rows.append(split_row(lines[i]))
            i += 1
        add_table(rows, indent_cm=0.6 * (indent // 2) if indent else 0.0)
        continue
    m = re.match(r"(#{1,3}) (.*)", stripped)
    if m:
        level = len(m.group(1))
        if level == 1 and first_h1:
            doc.add_paragraph(m.group(2), style="Title")
            first_h1 = False
        else:
            doc.add_heading(m.group(2), level=level - (0 if first_h1 else 1) if level > 1 else 1)
        i += 1
        continue
    m = re.match(r"(- |\d+\. )(.*)", stripped)
    if m:
        numbered = m.group(1)[0].isdigit()
        depth = min(indent // 2, 2)
        if numbered:
            # literal numbers: Word's List Number style would continue one counter across the document
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.63 * (depth + 1))
            p.paragraph_format.first_line_indent = Cm(-0.63)
            p.add_run(m.group(1))
        else:
            style = "List Bullet" + ("" if depth == 0 else f" {depth + 1}")
            p = doc.add_paragraph(style=style)
        p.paragraph_format.space_after = Pt(2)
        text = m.group(2)
        # continuation lines of the same item
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"\s*(- |\d+\. |\||#)", lines[i]) \
                and (len(lines[i]) - len(lines[i].lstrip())) > indent:
            text += " " + lines[i].strip()
            i += 1
        add_inline(p, text)
        continue
    # plain paragraph: join following non-special lines
    text = stripped
    i += 1
    while i < len(lines) and lines[i].strip() and not re.match(r"\s*(- |\d+\. |\||#)", lines[i]):
        text += " " + lines[i].strip()
        i += 1
    add_inline(doc.add_paragraph(), text)

doc.save(out)
print("saved", out)
