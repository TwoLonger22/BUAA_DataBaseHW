"""旅拍订单统计的 PDF、Word 与内嵌图表。"""

from functools import lru_cache
from io import BytesIO
from pathlib import Path
import string
from threading import Lock
from uuid import uuid4

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement
from lxml import etree
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from fontTools import subset
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont as OpenTypeFont
from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


TITLE = "旅拍订单统计分析报告"
RULE = "营收按已派单及已完成订单的预算合计，订单量按拍摄开始日期统计。"
HEADERS = ["拍摄月份", "订单量（笔）", "预算营收（元）"]
EMPTY = "所选期间暂无订单"
MONTHLY = "月度统计"
GLYPHS = set(
    TITLE
    + RULE
    + "".join(HEADERS)
    + EMPTY
    + MONTHLY
    + "旅拍订单预算营收趋势万元价格区间分布起至全部日期共笔，。"
    + string.printable[:95]
)
FONT_STEMS = (
    "pingfang",
    "stheiti",
    "songti",
    "msyh",
    "simhei",
    "simsun",
    "notosanscjk",
    "notoserifcjk",
    "notosanssc",
    "wqy",
    "hiragino sans gb",
    "arial unicode",
)
RENDER_LOCK = Lock()


def quadratic_subset(font):
    """将 Noto CJK 等 CFF 字体中的报告用字转换为 ReportLab 可嵌入的 TrueType。"""
    mapping = {ord(ch): font.getBestCmap()[ord(ch)] for ch in GLYPHS}
    order = list(dict.fromkeys([".notdef", *mapping.values()]))
    source = font.getGlyphSet()
    glyphs = {}
    units = font["head"].unitsPerEm
    for name in order:
        pen = TTGlyphPen(None)
        source[name].draw(Cu2QuPen(pen, units / 1000, reverse_direction=True))
        glyphs[name] = pen.glyph()
    builder = FontBuilder(units, isTTF=True)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap(mapping)
    builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics({name: font["hmtx"][name] for name in order})
    builder.setupHorizontalHeader(ascent=font["hhea"].ascent, descent=font["hhea"].descent)
    builder.setupNameTable({"familyName": "Seichi Report", "styleName": "Regular"})
    builder.setupOS2(fsType=font["OS/2"].fsType)
    builder.setupPost()
    output = BytesIO()
    builder.save(output)
    output.seek(0)
    return output


@lru_cache(maxsize=1)
def report_font():
    candidates = []
    for path in font_manager.findSystemFonts():
        stem = Path(path).stem.lower()
        for priority, match in enumerate(FONT_STEMS):
            if match in stem:
                candidates.append((priority, path))
                break
    for _, path in sorted(candidates):
        with OpenTypeFont(path, fontNumber=0, lazy=True) as font:
            if not all(ord(ch) in font.getBestCmap() for ch in GLYPHS):
                continue
            if "glyf" in font:
                family = font["name"].getDebugName(1)
                sub = subset.Subsetter()
                sub.populate(text="".join(GLYPHS))
                sub.subset(font)
                source = BytesIO()
                font.save(source)
            else:
                family = "Seichi Report"
                source = quadratic_subset(font)
            pdfmetrics.registerFont(TTFont("SeichiReport", BytesIO(source.getvalue())))
            return family, font_manager.FontProperties(fname=path), source.getvalue()
    raise RuntimeError("缺少覆盖报告用字的中文字体，请安装 Noto Sans CJK、微软雅黑或文泉驿。")


def charts(months, bands, font):
    figure = Figure(figsize=(7.7, 2.7), dpi=150)
    canvas = FigureCanvasAgg(figure)
    left, right = figure.subplots(1, 2, gridspec_kw={"width_ratios": [1.45, 1]})
    figure.subplots_adjust(left=0.09, right=0.98, bottom=0.21, top=0.82, wspace=0.42)
    x = range(len(months))
    left.plot(
        x,
        [float(row["total_revenue"]) / 10000 for row in months],
        color="#14796c",
        marker="o",
        markersize=3,
    )
    ticks = list(range(0, len(months), max(1, (len(months) + 3) // 4)))
    left.set_xticks(ticks, [months[i]["month"] for i in ticks], fontsize=8)
    left.set_ylim(bottom=0)
    left.yaxis.set_major_locator(MaxNLocator(nbins=4))
    left.set_title("预算营收趋势（万元）", loc="left", fontproperties=font)
    if not months:
        left.text(0.5, 0.5, EMPTY, transform=left.transAxes, ha="center", fontproperties=font)
    right.barh(range(len(bands)), [r["order_count"] for r in bands], color="#41779a")
    right.set_yticks(range(len(bands)), [r["price_band"] for r in bands], fontsize=8)
    right.invert_yaxis()
    right.xaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
    right.set_title("价格区间分布（笔）", loc="left", fontproperties=font)
    for axis in (left, right):
        axis.spines[["top", "right"]].set_visible(False)
        axis.tick_params(labelsize=8, length=2, colors="#365265")
        axis.set_axisbelow(True)
    left.grid(axis="y", color="#dae1e3", linewidth=0.55)
    right.grid(axis="x", color="#dae1e3", linewidth=0.55)
    result = BytesIO()
    canvas.print_png(result)
    result.seek(0)
    return result


def pdf_report(lines, chart, rows):
    result = BytesIO()
    doc = SimpleDocTemplate(
        result, pagesize=A4, leftMargin=48, rightMargin=48, topMargin=44, bottomMargin=40, title=TITLE
    )
    body = ParagraphStyle("report", fontName="SeichiReport", fontSize=10, leading=16, wordWrap="CJK")
    heading = ParagraphStyle("heading", parent=body, fontSize=22, leading=28, spaceAfter=13)
    content = [
        Paragraph(TITLE, heading),
        *(Paragraph(line, body) for line in lines),
        Spacer(1, 15),
        Image(chart, width=doc.width, height=doc.width * 2.7 / 7.7),
        Spacer(1, 11),
        Paragraph(MONTHLY, body),
        Spacer(1, 5),
    ]
    table = Table(
        [HEADERS, *rows], repeatRows=1, colWidths=[doc.width * 0.33, doc.width * 0.30, doc.width * 0.37]
    )
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "SeichiReport"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#20594f")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eff5f4")]),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    doc.build([*content, table])
    return result.getvalue()


def embed_word_font(doc, family, font_data):
    """将报告用字嵌入 OOXML，供没有同款中文字体的阅读器使用。"""
    font_table = doc.part.part_related_by(RT.FONT_TABLE)
    root = etree.fromstring(font_table.blob)
    font_node = OxmlElement("w:font")
    font_node.set(qn("w:name"), family)
    root.append(font_node)
    key = uuid4()
    data = bytearray(font_data)
    for i in range(32):
        data[i] ^= key.bytes[15 - i % 16]
    part = Part(
        PackURI("/word/fonts/report.odttf"),
        "application/vnd.openxmlformats-officedocument.obfuscatedFont",
        bytes(data),
        doc.part.package,
    )
    element = OxmlElement("w:embedRegular")
    element.set(qn("r:id"), font_table.relate_to(part, RT.FONT))
    element.set(qn("w:fontKey"), "{" + str(key).upper() + "}")
    element.set(qn("w:subsetted"), "true")
    font_node.append(element)
    font_table._blob = etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def word_report(family, font_data, lines, chart, rows):
    doc = Document()
    embed_word_font(doc, family, font_data)
    doc.core_properties.title = TITLE
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2)
    section.top_margin = section.bottom_margin = Cm(1.8)
    for style_name, size in (("Normal", 10), ("Title", 22), ("Heading 2", 13)):
        style = doc.styles[style_name]
        style.font.name = family
        fonts = style.element.get_or_add_rPr().rFonts
        for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme"):
            fonts.attrib.pop(qn("w:" + attr), None)
        fonts.set(qn("w:eastAsia"), family)
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string("162D30")
    for style_name in ("Title", "Heading 2"):
        ppr = doc.styles[style_name].element.get_or_add_pPr()
        border = ppr.find(qn("w:pBdr"))
        if border is not None:
            ppr.remove(border)
    doc.add_paragraph(TITLE, style="Title")
    for line in lines:
        doc.add_paragraph(line)
    doc.add_picture(chart, width=Cm(17))
    doc.add_heading(MONTHLY, level=2)
    table = doc.add_table(rows=0, cols=3)
    table.style = "Light Shading Accent 1"
    for values in [HEADERS, *rows]:
        cells = table.add_row().cells
        for cell, value in zip(cells, values):
            cell.text = value
            cell.paragraphs[0].paragraph_format.space_after = Pt(2)
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    target = BytesIO()
    doc.save(target)
    return target.getvalue()


def make_report(fmt, start_date, end_date, months, price_bands, order_count, revenue):
    """以拍摄日期取数，同一统计结果输出为 PDF 或 Word。"""
    if start_date and end_date:
        period = f"{start_date} 至 {end_date}"
    elif start_date:
        period = f"{start_date} 起"
    elif end_date:
        period = f"至 {end_date}"
    else:
        period = "全部日期"
    lines = [period, f"共 {order_count:,} 笔订单，预算营收 {revenue:,.2f} 元。", RULE]
    rows = [[row["month"], f"{row['order_count']:,}", f"{row['total_revenue']:,.2f}"] for row in months]
    if not rows:
        rows = [[EMPTY, "0", "0.00"]]
    with RENDER_LOCK:
        family, font, font_data = report_font()
        chart = charts(months, price_bands, font)
        if fmt == "pdf":
            return pdf_report(lines, chart, rows)
        return word_report(family, font_data, lines, chart, rows)
