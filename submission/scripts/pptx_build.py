#!/usr/bin/env python3
"""Dependency-free PPTX writer.

Builds a valid Office Open XML presentation (.pptx) with standard-library
modules only, so the Skill runs in images that have Python but no
python-pptx.  Every element is a native editable shape: text boxes,
rectangles and paragraphs.  Nothing is rasterised.

Supported slide kinds
---------------------
title      : title + subtitle
section    : section divider (number + heading)
bullets    : heading + bullet list
evidence   : heading + bullets on the left, verbatim quote block on the right
closing    : heading + bullet list, accent styling

Every slide carries speaker notes (讲稿) written into a real notesSlide part.

Usage
-----
    from pptx_build import Deck

    deck = Deck(title="...", subtitle="...", lang="zh")
    deck.add_title_slide(subtitle="...")
    deck.add_bullets_slide(title="研究问题", bullets=["..."], footer="p.2 · §1")
    data = deck.to_bytes()          # write to a .pptx file
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

EMU_PER_INCH = 914400
EMU_PER_PT = 12700

SLIDE_CX = 12192000
SLIDE_CY = 6858000

MARGIN_X = int(0.62 * EMU_PER_INCH)
TITLE_TOP = int(0.42 * EMU_PER_INCH)
BODY_TOP = int(1.55 * EMU_PER_INCH)
CONTENT_W = SLIDE_CX - 2 * MARGIN_X
CONTENT_BOTTOM = SLIDE_CY - int(0.55 * EMU_PER_INCH)

NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"

XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

THEME = XML_DECL + f"""<a:theme xmlns:a="{NS_A}" name="PaperDeck">
  <a:themeElements>
    <a:clrScheme name="PaperDeck">
      <a:dk1><a:srgbClr val="1F2933"/></a:dk1>
      <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="2B3A55"/></a:dk2>
      <a:lt2><a:srgbClr val="F5F7FA"/></a:lt2>
      <a:accent1><a:srgbClr val="1F4E79"/></a:accent1>
      <a:accent2><a:srgbClr val="C0504D"/></a:accent2>
      <a:accent3><a:srgbClr val="4F81BD"/></a:accent3>
      <a:accent4><a:srgbClr val="9BBB59"/></a:accent4>
      <a:accent5><a:srgbClr val="8064A2"/></a:accent5>
      <a:accent6><a:srgbClr val="4BACC6"/></a:accent6>
      <a:hlink><a:srgbClr val="0563C1"/></a:hlink>
      <a:folHlink><a:srgbClr val="954F72"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="PaperDeck">
      <a:majorFont><a:latin typeface="Calibri"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:majorFont>
      <a:minorFont><a:latin typeface="Calibri"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:minorFont>
    </a:fontScheme>
    <a:fmtScheme name="PaperDeck">
      <a:fillStyleLst>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"><a:lumMod val="110000"/><a:satMod val="105000"/></a:schemeClr></a:gs><a:gs pos="100000"><a:schemeClr val="phClr"><a:lumMod val="90000"/></a:schemeClr></a:gs></a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>
        <a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"><a:satMod val="103000"/><a:lumMod val="102000"/></a:schemeClr></a:gs><a:gs pos="100000"><a:schemeClr val="phClr"><a:satMod val="109000"/><a:lumMod val="99000"/></a:schemeClr></a:gs></a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>
      </a:fillStyleLst>
      <a:lnStyleLst>
        <a:ln w="6350" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/><a:miter lim="800000"/></a:ln>
        <a:ln w="12700" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/><a:miter lim="800000"/></a:ln>
        <a:ln w="19050" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/><a:miter lim="800000"/></a:ln>
      </a:lnStyleLst>
      <a:effectStyleLst>
        <a:effectStyle><a:effectLst/></a:effectStyle>
        <a:effectStyle><a:effectLst/></a:effectStyle>
        <a:effectStyle><a:effectLst><a:outerShdw blurRad="57150" dist="19050" dir="5400000" algn="ctr" rotWithShape="0"><a:srgbClr val="000000"><a:alpha val="63000"/></a:srgbClr></a:outerShdw></a:effectLst></a:effectStyle>
      </a:effectStyleLst>
      <a:bgFillStyleLst>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"><a:tint val="95000"/><a:satMod val="170000"/></a:schemeClr></a:solidFill>
        <a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"><a:tint val="93000"/><a:satMod val="150000"/><a:shade val="98000"/><a:lumMod val="102000"/></a:schemeClr></a:gs><a:gs pos="100000"><a:schemeClr val="phClr"><a:tint val="98000"/><a:satMod val="130000"/><a:shade val="90000"/><a:lumMod val="103000"/></a:schemeClr></a:gs></a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>
      </a:bgFillStyleLst>
    </a:fmtScheme>
  </a:themeElements>
  <a:objectDefaults/>
  <a:extraClrSchemeLst/>
</a:theme>
"""

CLR_MAP = (
    '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
    'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
)

EMPTY_SPTREE = (
    "<p:spTree><p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>"
    "<p:grpSpPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"0\" cy=\"0\"/>"
    "<a:chOff x=\"0\" y=\"0\"/><a:chExt cx=\"0\" cy=\"0\"/></a:xfrm></p:grpSpPr></p:spTree>"
)

SLIDE_MASTER = (
    XML_DECL
    + f'<p:sldMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
    + '<p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>'
    + EMPTY_SPTREE
    + "</p:cSld>"
    + CLR_MAP
    + '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
    + "<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles>"
    + "</p:sldMaster>"
)

SLIDE_LAYOUT = (
    XML_DECL
    + f'<p:sldLayout xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}" type="blank" preserve="1">'
    + '<p:cSld name="Blank">'
    + EMPTY_SPTREE
    + "</p:cSld>"
    + "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"
)

NOTES_MASTER = (
    XML_DECL
    + f'<p:notesMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
    + "<p:cSld>"
    + EMPTY_SPTREE
    + "</p:cSld>"
    + CLR_MAP
    + '<p:notesStyle><a:lvl1pPr marL="0" algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1">'
    + '<a:defRPr sz="1200" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
    + '<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr></p:notesStyle>'
    + "</p:notesMaster>"
)

PRES_PROPS = (
    XML_DECL
    + f'<p:presentationPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"/>'
)

VIEW_PROPS = (
    XML_DECL
    + f'<p:viewPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"><p:normalViewPr horzBarState="maximized"/>'
    + '<p:slideViewPr><p:cSldViewPr><p:cViewPr varScale="1"><p:scale><a:sx n="100" d="100"/><a:sy n="100" d="100"/></p:scale>'
    + '<p:origin x="0" y="0"/></p:cViewPr><p:guideLst/></p:cSldViewPr></p:slideViewPr>'
    + "<p:notesTextViewPr><p:cViewPr><p:scale><a:sx n=\"100\" d=\"100\"/><a:sy n=\"100\" d=\"100\"/></p:scale><p:origin x=\"0\" y=\"0\"/></p:cViewPr></p:notesTextViewPr>"
    + "</p:viewPr>"
)

TABLE_STYLES = (
    XML_DECL
    + f'<a:tblStyleLst xmlns:a="{NS_A}" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>'
)

DEFAULT_TEXT_STYLE = (
    '<p:defaultTextStyle><a:defPPr><a:defRPr lang="en-US"/></a:defPPr>'
    '<a:lvl1pPr marL="0" algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1">'
    '<a:defRPr sz="1800" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
    '<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr>'
    "</p:defaultTextStyle>"
)


def _rpr(size_pt: float, bold: bool, color: str, latin: str, ea: str, italic: bool = False) -> str:
    return (
        f'<a:rPr lang="en-US" sz="{int(size_pt * 100)}" b="{1 if bold else 0}" i="{1 if italic else 0}" dirty="0">'
        f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
        f'<a:latin typeface="{escape(latin)}"/><a:ea typeface="{escape(ea)}"/><a:cs typeface="{escape(latin)}"/>'
        "</a:rPr>"
    )


def _paragraph(
    text: str,
    size_pt: float,
    color: str,
    *,
    bold: bool = False,
    italic: bool = False,
    bullet: bool = False,
    space_after_pt: float = 10,
    line_spacing: float = 118,
    level: int = 0,
    latin: str = "Calibri",
    ea: str = "Microsoft YaHei",
    align: str = "l",
) -> str:
    mar_l = 285750 * (level + 1) if bullet else 0
    indent = -285750 if bullet else 0
    ppr = (
        f'<a:pPr marL="{mar_l}" indent="{indent}" algn="{align}">'
        f'<a:lnSpc><a:spcPct val="{int(line_spacing * 1000)}"/></a:lnSpc>'
        f'<a:spcAft><a:spcPts val="{int(space_after_pt * 100)}"/></a:spcAft>'
    )
    if bullet:
        ppr += '<a:buFont typeface="Arial"/><a:buChar char="•"/>'
    else:
        ppr += "<a:buNone/>"
    ppr += "</a:pPr>"
    return (
        "<a:p>"
        + ppr
        + "<a:r>"
        + _rpr(size_pt, bold, color, latin, ea, italic)
        + f"<a:t>{escape(text)}</a:t></a:r></a:p>"
    )


def _shape(
    shape_id: int,
    name: str,
    x: int,
    y: int,
    cx: int,
    cy: int,
    *,
    fill: str | None = None,
    line: str | None = None,
    geometry: str = "rect",
    text_body: str = "",
    anchor: str = "t",
) -> str:
    sp_pr = "<p:spPr>"
    sp_pr += f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
    sp_pr += f'<a:prstGeom prst="{geometry}"><a:avLst/></a:prstGeom>'
    if fill:
        sp_pr += f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>'
    else:
        sp_pr += "<a:noFill/>"
    if line:
        sp_pr += f'<a:ln w="9525"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln>'
    else:
        sp_pr += "<a:ln><a:noFill/></a:ln>"
    sp_pr += "</p:spPr>"
    body = (
        f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="{anchor}"><a:normAutofit/></a:bodyPr>'
        f"<a:lstStyle/>{text_body}</p:txBody>"
        if text_body
        else '<p:txBody><a:bodyPr wrap="square"/><a:lstStyle/><a:p/></p:txBody>'
    )
    return (
        f'<p:sp><p:nvSpPr><p:cNvPr id="{shape_id}" name="{escape(name)}"/>'
        '<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
        + sp_pr
        + body
        + "</p:sp>"
    )


@dataclass
class Slide:
    kind: str
    title: str = ""
    subtitle: str = ""
    bullets: list[str] = field(default_factory=list)
    quote: str = ""
    quote_source: str = ""
    footer: str = ""
    notes: str = ""
    kicker: str = ""


class Deck:
    """Assembles a .pptx package."""

    def __init__(self, title: str, subtitle: str = "", lang: str = "zh", font_latin: str = "Calibri", font_ea: str = "Microsoft YaHei") -> None:
        self.title = title
        self.subtitle = subtitle
        self.lang = lang
        self.font_latin = font_latin
        self.font_ea = font_ea
        self.slides: list[Slide] = []
        self.notes: list[str] = []
        self._shape_counter = 1

    # -- slide builders -------------------------------------------------
    def add_title_slide(self, subtitle: str = "", notes: str = "", kicker: str = "") -> Slide:
        s = Slide(kind="title", title=self.title, subtitle=subtitle or self.subtitle, notes=notes, kicker=kicker)
        self.slides.append(s)
        return s

    def add_section_slide(self, title: str, kicker: str = "", notes: str = "") -> Slide:
        s = Slide(kind="section", title=title, kicker=kicker, notes=notes)
        self.slides.append(s)
        return s

    def add_bullets_slide(self, title: str, bullets: list[str], *, kicker: str = "", footer: str = "", notes: str = "") -> Slide:
        s = Slide(kind="bullets", title=title, bullets=bullets, kicker=kicker, footer=footer, notes=notes)
        self.slides.append(s)
        return s

    def add_evidence_slide(self, title: str, bullets: list[str], quote: str, quote_source: str, *, kicker: str = "", footer: str = "", notes: str = "") -> Slide:
        s = Slide(kind="evidence", title=title, bullets=bullets, quote=quote, quote_source=quote_source, kicker=kicker, footer=footer, notes=notes)
        self.slides.append(s)
        return s

    # -- rendering ------------------------------------------------------
    def _title_block(self, slide: Slide, idx: int) -> str:
        shapes = []
        sid = 2
        if slide.kicker:
            shapes.append(
                _shape(
                    sid,
                    "kicker",
                    MARGIN_X,
                    TITLE_TOP - int(0.16 * EMU_PER_INCH),
                    CONTENT_W,
                    int(0.3 * EMU_PER_INCH),
                    text_body=_paragraph(slide.kicker.upper(), 11, "1F4E79", bold=True, space_after_pt=0, line_spacing=100),
                )
            )
            sid += 1
        shapes.append(
            _shape(
                sid,
                "title",
                MARGIN_X,
                TITLE_TOP,
                CONTENT_W,
                int(0.9 * EMU_PER_INCH),
                text_body=_paragraph(slide.title, 28, "1F2933", bold=True, space_after_pt=0, line_spacing=100),
            )
        )
        sid += 1
        shapes.append(
            _shape(
                sid,
                "rule",
                MARGIN_X,
                BODY_TOP - int(0.18 * EMU_PER_INCH),
                int(1.6 * EMU_PER_INCH),
                int(0.05 * EMU_PER_INCH),
                fill="C0504D",
            )
        )
        return "".join(shapes)

    def _footer(self, slide: Slide, idx: int) -> str:
        left = slide.footer
        right = f"{idx}/{len(self.slides)}"
        y = SLIDE_CY - int(0.42 * EMU_PER_INCH)
        return _shape(
            90,
            "footer",
            MARGIN_X,
            y,
            CONTENT_W,
            int(0.25 * EMU_PER_INCH),
            text_body=_paragraph(f"{left}    {right}".strip(), 9, "7B8794", space_after_pt=0, line_spacing=100),
        )

    def _render_slide(self, slide: Slide, idx: int) -> str:
        shapes: list[str] = []
        if slide.kind == "title":
            shapes.append(
                _shape(2, "accent", 0, 0, int(0.28 * EMU_PER_INCH), SLIDE_CY, fill="1F4E79")
            )
            shapes.append(
                _shape(
                    3,
                    "title",
                    MARGIN_X,
                    int(2.15 * EMU_PER_INCH),
                    CONTENT_W,
                    int(1.9 * EMU_PER_INCH),
                    text_body=_paragraph(slide.title, 40, "1F2933", bold=True, space_after_pt=0, line_spacing=100),
                )
            )
            if slide.subtitle:
                shapes.append(
                    _shape(
                        4,
                        "subtitle",
                        MARGIN_X,
                        int(4.05 * EMU_PER_INCH),
                        CONTENT_W,
                        int(1.1 * EMU_PER_INCH),
                        text_body=_paragraph(slide.subtitle, 16, "52606D", space_after_pt=0, line_spacing=115),
                    )
                )
            if slide.kicker:
                shapes.append(
                    _shape(
                        5,
                        "kicker",
                        MARGIN_X,
                        int(5.35 * EMU_PER_INCH),
                        CONTENT_W,
                        int(0.4 * EMU_PER_INCH),
                        text_body=_paragraph(slide.kicker, 11, "C0504D", bold=True, space_after_pt=0, line_spacing=100),
                    )
                )
        elif slide.kind == "section":
            shapes.append(_shape(2, "band", 0, int(2.5 * EMU_PER_INCH), SLIDE_CX, int(0.06 * EMU_PER_INCH), fill="C0504D"))
            shapes.append(
                _shape(
                    3,
                    "title",
                    MARGIN_X,
                    int(2.75 * EMU_PER_INCH),
                    CONTENT_W,
                    int(1.1 * EMU_PER_INCH),
                    text_body=_paragraph(slide.title, 32, "1F2933", bold=True, space_after_pt=0, line_spacing=100),
                )
            )
            if slide.kicker:
                shapes.append(
                    _shape(
                        4,
                        "kicker",
                        MARGIN_X,
                        int(2.2 * EMU_PER_INCH),
                        CONTENT_W,
                        int(0.3 * EMU_PER_INCH),
                        text_body=_paragraph(slide.kicker.upper(), 11, "1F4E79", bold=True, space_after_pt=0, line_spacing=100),
                    )
                )
        elif slide.kind == "bullets":
            shapes.append(self._title_block(slide, idx))
            body = "".join(
                _paragraph(b, 17, "323F4B", bullet=True, space_after_pt=12, line_spacing=125)
                for b in slide.bullets
            )
            shapes.append(
                _shape(20, "body", MARGIN_X, BODY_TOP, CONTENT_W, CONTENT_BOTTOM - BODY_TOP, text_body=body)
            )
            shapes.append(self._footer(slide, idx))
        elif slide.kind == "evidence":
            shapes.append(self._title_block(slide, idx))
            col_gap = int(0.35 * EMU_PER_INCH)
            left_w = int((CONTENT_W - col_gap) * 0.55)
            right_w = CONTENT_W - col_gap - left_w
            body = "".join(
                _paragraph(b, 15, "323F4B", bullet=True, space_after_pt=10, line_spacing=122)
                for b in slide.bullets
            )
            shapes.append(
                _shape(20, "bullets", MARGIN_X, BODY_TOP, left_w, CONTENT_BOTTOM - BODY_TOP, text_body=body)
            )
            qx = MARGIN_X + left_w + col_gap
            qh = CONTENT_BOTTOM - BODY_TOP
            shapes.append(_shape(21, "quote-panel", qx, BODY_TOP, right_w, qh, fill="F5F7FA", line="D9E2EC"))
            shapes.append(
                _shape(22, "quote-bar", qx, BODY_TOP, int(0.06 * EMU_PER_INCH), qh, fill="C0504D")
            )
            qtext = _paragraph(slide.quote, 13, "1F2933", italic=True, space_after_pt=8, line_spacing=125)
            if slide.quote_source:
                qtext += _paragraph(slide.quote_source, 10, "52606D", space_after_pt=0, line_spacing=100)
            shapes.append(
                _shape(
                    23,
                    "quote",
                    qx + int(0.18 * EMU_PER_INCH),
                    BODY_TOP + int(0.18 * EMU_PER_INCH),
                    right_w - int(0.36 * EMU_PER_INCH),
                    qh - int(0.36 * EMU_PER_INCH),
                    text_body=qtext,
                )
            )
            shapes.append(self._footer(slide, idx))
        return (
            XML_DECL
            + f'<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
            + "<p:cSld><p:spTree>"
            + '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            + '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            + '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + "".join(shapes)
            + "</p:spTree></p:cSld>"
            + "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"
        )

    def _render_notes(self, slide: Slide) -> str:
        lines = [ln for ln in (slide.notes or "").splitlines()]
        paras = "".join(
            _paragraph(ln, 12, "1F2933", space_after_pt=6, line_spacing=118) if ln.strip() else "<a:p/>"
            for ln in lines
        )
        if not paras:
            paras = "<a:p/>"
        return (
            XML_DECL
            + f'<p:notes xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
            + "<p:cSld><p:spTree>"
            + '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            + '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            + '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            + '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>'
            + f"<p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp>"
            + "</p:spTree></p:cSld>"
            + "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>"
        )

    def to_bytes(self) -> bytes:
        n = len(self.slides)
        content_types = [
            XML_DECL,
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
            '<Default Extension="xml" ContentType="application/xml"/>',
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
            '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
            '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
            '<Override PartName="/ppt/presProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"/>',
            '<Override PartName="/ppt/viewProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"/>',
            '<Override PartName="/ppt/tableStyles.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"/>',
            '<Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>',
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
            '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
        ]
        for i in range(1, n + 1):
            content_types.append(
                f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            )
            content_types.append(
                f'<Override PartName="/ppt/notesSlides/notesSlide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>'
            )
        content_types.append("</Types>")

        root_rels = (
            XML_DECL
            + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + f'<Relationship Id="rId1" Type="{NS_R}/officeDocument" Target="ppt/presentation.xml"/>'
            + f'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            + f'<Relationship Id="rId3" Type="{NS_R}/extended-properties" Target="docProps/app.xml"/>'
            + "</Relationships>"
        )

        pres_rels = [XML_DECL, '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
        pres_rels.append(f'<Relationship Id="rId1" Type="{NS_R}/slideMaster" Target="slideMasters/slideMaster1.xml"/>')
        for i in range(1, n + 1):
            pres_rels.append(
                f'<Relationship Id="rId{i + 1}" Type="{NS_R}/slide" Target="slides/slide{i}.xml"/>'
            )
        theme_id = n + 2
        notes_master_id = n + 3
        pres_rels.append(f'<Relationship Id="rId{theme_id}" Type="{NS_R}/theme" Target="theme/theme1.xml"/>')
        pres_rels.append(f'<Relationship Id="rId{notes_master_id}" Type="{NS_R}/notesMaster" Target="notesMasters/notesMaster1.xml"/>')
        pres_rels.append(f'<Relationship Id="rId{notes_master_id + 1}" Type="{NS_R}/presProps" Target="presProps.xml"/>')
        pres_rels.append(f'<Relationship Id="rId{notes_master_id + 2}" Type="{NS_R}/viewProps" Target="viewProps.xml"/>')
        pres_rels.append(f'<Relationship Id="rId{notes_master_id + 3}" Type="{NS_R}/tableStyles" Target="tableStyles.xml"/>')
        pres_rels.append("</Relationships>")

        sld_ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, n + 1))
        presentation = (
            XML_DECL
            + f'<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}" saveSubsetFonts="1">'
            + '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            + f"<p:sldIdLst>{sld_ids}</p:sldIdLst>"
            + f'<p:sldSz cx="{SLIDE_CX}" cy="{SLIDE_CY}"/>'
            + '<p:notesSz cx="6858000" cy="9144000"/>'
            + DEFAULT_TEXT_STYLE
            + "</p:presentation>"
        )

        master_rels = (
            XML_DECL
            + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + f'<Relationship Id="rId1" Type="{NS_R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            + f'<Relationship Id="rId2" Type="{NS_R}/theme" Target="../theme/theme1.xml"/>'
            + "</Relationships>"
        )
        layout_rels = (
            XML_DECL
            + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + f'<Relationship Id="rId1" Type="{NS_R}/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
            + "</Relationships>"
        )
        notes_master_rels = (
            XML_DECL
            + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + f'<Relationship Id="rId1" Type="{NS_R}/theme" Target="../theme/theme1.xml"/>'
            + "</Relationships>"
        )

        core = (
            XML_DECL
            + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            + f"<dc:title>{escape(self.title)}</dc:title>"
            + "<dc:creator>paper-deck-skill</dc:creator>"
            + "<cp:lastModifiedBy>paper-deck-skill</cp:lastModifiedBy>"
            + '<dcterms:created xsi:type="dcterms:W3CDTF">2026-01-01T00:00:00Z</dcterms:created>'
            + '<dcterms:modified xsi:type="dcterms:W3CDTF">2026-01-01T00:00:00Z</dcterms:modified>'
            + "</cp:coreProperties>"
        )
        app = (
            XML_DECL
            + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
            'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            + "<Application>paper-deck-skill</Application>"
            + f"<Slides>{n}</Slides>"
            + "<PresentationFormat>On-screen Show (16:9)</PresentationFormat>"
            + "</Properties>"
        )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", "".join(content_types))
            zf.writestr("_rels/.rels", root_rels)
            zf.writestr("docProps/core.xml", core)
            zf.writestr("docProps/app.xml", app)
            zf.writestr("ppt/presentation.xml", presentation)
            zf.writestr("ppt/_rels/presentation.xml.rels", "".join(pres_rels))
            zf.writestr("ppt/presProps.xml", PRES_PROPS)
            zf.writestr("ppt/viewProps.xml", VIEW_PROPS)
            zf.writestr("ppt/tableStyles.xml", TABLE_STYLES)
            zf.writestr("ppt/theme/theme1.xml", THEME)
            zf.writestr("ppt/slideMasters/slideMaster1.xml", SLIDE_MASTER)
            zf.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", master_rels)
            zf.writestr("ppt/slideLayouts/slideLayout1.xml", SLIDE_LAYOUT)
            zf.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", layout_rels)
            zf.writestr("ppt/notesMasters/notesMaster1.xml", NOTES_MASTER)
            zf.writestr("ppt/notesMasters/_rels/notesMaster1.xml.rels", notes_master_rels)
            for i, slide in enumerate(self.slides, start=1):
                zf.writestr(f"ppt/slides/slide{i}.xml", self._render_slide(slide, i))
                zf.writestr(
                    f"ppt/slides/_rels/slide{i}.xml.rels",
                    XML_DECL
                    + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    + f'<Relationship Id="rId1" Type="{NS_R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                    + f'<Relationship Id="rId2" Type="{NS_R}/notesSlide" Target="../notesSlides/notesSlide{i}.xml"/>'
                    + "</Relationships>",
                )
                zf.writestr(f"ppt/notesSlides/notesSlide{i}.xml", self._render_notes(slide))
                zf.writestr(
                    f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels",
                    XML_DECL
                    + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    + f'<Relationship Id="rId1" Type="{NS_R}/slide" Target="../slides/slide{i}.xml"/>'
                    + f'<Relationship Id="rId2" Type="{NS_R}/notesMaster" Target="../notesMasters/notesMaster1.xml"/>'
                    + "</Relationships>",
                )
        return buf.getvalue()
