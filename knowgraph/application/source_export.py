"""Export an analyzed call graph as Markdown, plain text, Word or JSON.

The exported document mirrors the detail-page call graph: an indented tree
from the entry function, cross-module calls, and function notes sorted a-z.
Word documents embed a rendered PNG of the graph when Pillow is installed.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from knowgraph.analysis.call_graph import CallGraphView, build_call_graph
from knowgraph.domain.models import SourceCommandAnalysis

FORMATS = ("markdown", "txt", "docx", "json")

BRANCH_COLORS: List[Tuple[str, str]] = [
    ("#FF6B6B", "#FDE8E8"),
    ("#FFA366", "#FDF0E6"),
    ("#7CC69B", "#EAF6EF"),
    ("#68D8C8", "#E6F9F6"),
    ("#70C8FF", "#E8F5FF"),
    ("#CB7EF0", "#F6EAFD"),
]
NEUTRAL_ACCENT = "#98A0AE"


@dataclass
class ExportResult:
    content: bytes
    media_type: str
    filename: str


_EXPORT_EXTENSIONS = {
    "markdown": ".md",
    "txt": ".txt",
    "docx": ".docx",
    "json": ".json",
}
_KNOWN_EXPORT_EXTENSIONS = (".md", ".markdown", ".txt", ".docx", ".json")
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]+')


def _export_stem(value: str) -> str:
    return _INVALID_FILENAME_CHARS.sub("_", value.strip()).strip(" ._-")[:120]


def normalize_export_filename(filename: str, fmt: str) -> str:
    extension = _EXPORT_EXTENSIONS[fmt]
    name = _export_stem(filename)
    for known in sorted(_KNOWN_EXPORT_EXTENSIONS, key=len, reverse=True):
        if name.lower().endswith(known):
            name = name[: -len(known)].rstrip(" ._-")
            break
    if not name:
        return ""
    return f"{name}{extension}"


def _zh(lang: str) -> bool:
    return lang != "en"


def _localized(lang: str, zh: str, en: str) -> str:
    return zh if _zh(lang) else en


def _purpose(function, lang: str) -> str:
    if _zh(lang) and getattr(function, "purpose_zh", ""):
        return function.purpose_zh
    return function.purpose


def _short_label(name: str, limit: int = 28) -> str:
    return f"{name[: limit - 1]}…" if len(name) > limit else name


def _stats(analysis: SourceCommandAnalysis, graph: CallGraphView, lang: str) -> List[Tuple[str, str]]:
    return [
        (_localized(lang, "命令", "Command"), analysis.command_name or "source"),
        (_localized(lang, "源文件", "Source files"), ", ".join(graph.files) or analysis.file_path),
        (_localized(lang, "函数数量", "Functions"), str(len(graph.functions))),
        (_localized(lang, "调用边", "Call edges"), str(len(graph.tree_edges) + len(graph.cross_edges))),
        (_localized(lang, "跨模块调用", "Cross-module calls"), str(len(graph.cross_edges))),
    ]


def _function_callees(analysis: SourceCommandAnalysis, name: str) -> List[str]:
    return list(analysis.call_chain.get(name, []))


# -- Markdown ---------------------------------------------------------------


def _mermaid(graph: CallGraphView) -> str:
    ids = {node_id: f"n{index}" for index, node_id in enumerate(graph.order)}
    lines = ["```mermaid", "flowchart LR"]
    for node_id in graph.order:
        node = graph.nodes[node_id]
        lines.append(f'    {ids[node_id]}["{node.label.replace(chr(34), chr(39))}"]')
    for parent, child in graph.tree_edges:
        lines.append(f"    {ids[parent]} --> {ids[child]}")
    for source, target in graph.cross_edges:
        lines.append(f"    {ids[source]} -.-> {ids[target]}")
    lines.append("    classDef root fill:none,stroke:none,color:#000000;")
    for index, (accent, _tint) in enumerate(BRANCH_COLORS):
        lines.append(f"    classDef b{index} fill:{accent},stroke:{accent},color:#1a1a1a;")
    for node_id in graph.order:
        node = graph.nodes[node_id]
        if node.depth == 0:
            lines.append(f"    class {ids[node_id]} root;")
        else:
            lines.append(f"    class {ids[node_id]} b{node.branch % len(BRANCH_COLORS)};")
    lines.append("```")
    return "\n".join(lines)


def render_markdown(analysis: SourceCommandAnalysis, graph: CallGraphView, lang: str) -> str:
    title = _localized(lang, f"{analysis.command_name} 调用关系", f"{analysis.command_name} call graph")
    lines = [f"# {title}", ""]
    for label, value in _stats(analysis, graph, lang):
        lines.append(f"- {label}: {value}")
    lines.extend(["", _localized(lang, "## 调用关系图", "## Call graph"), "", _mermaid(graph), ""])
    lines.extend(
        [
            _localized(lang, "## 函数说明（a-z）", "## Function notes (a-z)"),
            "",
        ]
    )
    for function in graph.functions:
        lines.append(f"### `{function.name}()`")
        lines.append(f"- {_localized(lang, '文件', 'File')}: `{function.file_path}:{function.line_number}`")
        purpose = _purpose(function, lang)
        if purpose:
            lines.append(f"- {_localized(lang, '作用', 'Purpose')}: {purpose}")
        callees = _function_callees(analysis, function.name)
        if callees:
            lines.append(
                f"- {_localized(lang, '调用', 'Calls')}: "
                + ", ".join(f"`{callee}`" for callee in callees)
            )
        lines.append("")
    lines.append(_localized(lang, "## 调用明细", "## Call details"))
    lines.append("")
    for parent, child in graph.tree_edges:
        parent_label = graph.nodes[parent].label
        child_label = graph.nodes[child].label
        lines.append(
            f"- `{parent_label}` → `{child_label}`"
            f"（{_localized(lang, '子级展开', 'tree edge')}）"
        )
    for source, target in graph.cross_edges:
        source_label = graph.nodes[source].label
        target_label = graph.nodes[target].label
        lines.append(
            f"- `{source_label}` → `{target_label}`"
            f"（{_localized(lang, '跨模块调用', 'cross-module call')}）"
        )
    return "\n".join(lines) + "\n"


# -- Plain text -------------------------------------------------------------


def _tree_lines(graph: CallGraphView, node_id: str, prefix: str, is_last: bool) -> List[str]:
    node = graph.nodes[node_id]
    branch = "" if node.depth == 0 else ("├── " if not is_last else "└── ")
    lines = [f"{prefix}{branch}{node.label}" if node.depth > 0 else node.label]
    children = node.children
    child_prefix = prefix + ("│   " if not is_last else "    ") if node.depth > 0 else ""
    for index, child in enumerate(children):
        lines.extend(_tree_lines(graph, child, child_prefix, index == len(children) - 1))
    return lines


def render_text(analysis: SourceCommandAnalysis, graph: CallGraphView, lang: str) -> str:
    title = _localized(lang, f"{analysis.command_name} 调用关系", f"{analysis.command_name} call graph")
    lines = [title, "=" * len(title), ""]
    for label, value in _stats(analysis, graph, lang):
        lines.append(f"{label}: {value}")
    lines.extend(["", _localized(lang, "调用树", "Call tree"), ""])
    lines.extend(_tree_lines(graph, graph.root, "", True))
    if graph.cross_edges:
        lines.extend(["", _localized(lang, "跨模块调用", "Cross-module calls"), ""])
        for source, target in graph.cross_edges:
            lines.append(f"- {graph.nodes[source].label} -> {graph.nodes[target].label}")
    lines.extend(["", _localized(lang, "函数说明（a-z）", "Function notes (a-z)"), ""])
    for function in graph.functions:
        lines.append(f"- {function.name}()  [{function.file_path}:{function.line_number}]")
        purpose = _purpose(function, lang)
        if purpose:
            lines.append(f"  {purpose}")
        callees = _function_callees(analysis, function.name)
        if callees:
            lines.append(f"  {_localized(lang, '调用', 'calls')}: {', '.join(callees)}")
    return "\n".join(lines) + "\n"


# -- Word -------------------------------------------------------------------


def _docx_run(text: str, bold: bool = False, size: Optional[int] = None, mono: bool = False) -> str:
    props = []
    if bold:
        props.append("<w:b/>")
    if size:
        props.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    font = "Consolas" if mono else "Calibri"
    props.append(
        f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" '
        f'w:eastAsia="Microsoft YaHei" w:cs="{font}"/>'
    )
    return (
        f"<w:r><w:rPr>{''.join(props)}</w:rPr>"
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
    )


def _docx_paragraph(
    runs: str,
    before: int = 0,
    after: int = 80,
    keep_next: bool = False,
) -> str:
    props = [f'<w:spacing w:before="{before}" w:after="{after}"/>']
    if keep_next:
        props.append("<w:keepNext/>")
    return f"<w:p><w:pPr>{''.join(props)}</w:pPr>{runs}</w:p>"


def _docx_image(png: bytes, width: int, height: int) -> str:
    max_width = 6.5 * 914400
    max_height = 8.3 * 914400
    emu_per_px = 9525
    scale = min(max_width / (width * emu_per_px), max_height / (height * emu_per_px), 1.0)
    cx = int(width * emu_per_px * scale)
    cy = int(height * emu_per_px * scale)
    return (
        "<w:p><w:pPr><w:spacing w:after=\"120\"/></w:pPr><w:r><w:drawing>"
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="1" name="Call graph"/>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="1" name="call-graph.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="rId1"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
    )


def _render_docx(analysis: SourceCommandAnalysis, graph: CallGraphView, lang: str) -> bytes:
    title = _localized(lang, f"{analysis.command_name} 调用关系", f"{analysis.command_name} call graph")
    body: List[str] = [_docx_paragraph(_docx_run(title, bold=True, size=40), after=160)]
    for label, value in _stats(analysis, graph, lang):
        body.append(
            _docx_paragraph(
                _docx_run(f"{label}: ", bold=True) + _docx_run(value),
                after=60,
            )
        )

    image = _render_call_graph_png(graph, lang)
    body.append(
        _docx_paragraph(
            _docx_run(_localized(lang, "调用关系图", "Call graph"), bold=True, size=28),
            before=200,
            keep_next=True,
        )
    )
    if image is not None:
        png, width, height = image
        body.append(_docx_image(png, width, height))
    else:
        body.append(
            _docx_paragraph(
                _docx_run(
                    _localized(
                        lang,
                        "（安装 Pillow 后可在此处嵌入调用关系图图片）",
                        "(install Pillow to embed the rendered call graph image here)",
                    )
                )
            )
        )

    body.append(
        _docx_paragraph(
            _docx_run(_localized(lang, "函数说明（a-z）", "Function notes (a-z)"), bold=True, size=28),
            before=200,
            keep_next=True,
        )
    )
    for function in graph.functions:
        body.append(
            _docx_paragraph(
                _docx_run(f"{function.name}()", bold=True)
                + _docx_run(f"  {function.file_path}:{function.line_number}", size=18),
                after=40,
                keep_next=True,
            )
        )
        purpose = _purpose(function, lang)
        if purpose:
            body.append(_docx_paragraph(_docx_run(purpose), after=40))
        callees = _function_callees(analysis, function.name)
        if callees:
            body.append(
                _docx_paragraph(
                    _docx_run(f"{_localized(lang, '调用', 'calls')}: ", bold=True)
                    + _docx_run(", ".join(callees), mono=True),
                    after=100,
                )
            )

    body.append(
        _docx_paragraph(
            _docx_run(_localized(lang, "调用明细", "Call details"), bold=True, size=28),
            before=200,
            keep_next=True,
        )
    )
    for parent, child in graph.tree_edges:
        body.append(
            _docx_paragraph(
                _docx_run(f"{graph.nodes[parent].label} → {graph.nodes[child].label}  ")
                + _docx_run(_localized(lang, "子级展开", "tree edge"), size=18),
                after=40,
            )
        )
    for source, target in graph.cross_edges:
        body.append(
            _docx_paragraph(
                _docx_run(f"{graph.nodes[source].label} → {graph.nodes[target].label}  ")
                + _docx_run(_localized(lang, "跨模块调用", "cross-module call"), size=18),
                after=40,
            )
        )

    sect = (
        "<w:sectPr><w:pgSz w:w=\"12240\" w:h=\"15840\"/>"
        "<w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\"/>"
        "</w:sectPr>"
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f"<w:body>{''.join(body)}{sect}</w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    document_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
        'Target="media/call-graph.png"/>'
        "</Relationships>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)
        if image is not None:
            archive.writestr("word/_rels/document.xml.rels", document_rels)
            archive.writestr("word/media/call-graph.png", image[0])
    return buffer.getvalue()


# -- PNG rendering ----------------------------------------------------------

_FONT_CANDIDATES = (
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/arial.ttf",
)


def _load_font(size: int):
    from PIL import ImageFont

    for path in _FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # pragma: no cover - old Pillow
        return ImageFont.load_default()


def _render_call_graph_png(graph: CallGraphView, lang: str) -> Optional[Tuple[bytes, int, int]]:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None

    scale = 2
    root_size, l1_size, l2_size = 22 * scale, 13 * scale, 12 * scale

    def shorten(name: str) -> str:
        return _short_label(name)

    fonts = {
        0: _load_font(root_size),
        1: _load_font(l1_size),
        2: _load_font(l2_size),
        3: _load_font(l2_size),
    }

    probe = Image.new("RGB", (1, 1))
    measure_draw = ImageDraw.Draw(probe)

    def measure(text: str, depth: int) -> float:
        return measure_draw.textlength(text, font=fonts[min(depth, 3)])

    sizes: Dict[str, Tuple[int, int]] = {}
    for node_id, node in graph.nodes.items():
        text = shorten(node.label)
        if node.depth == 0:
            sizes[node_id] = (int(measure(text, 0)) + 24 * scale, 40 * scale)
        elif node.depth == 1:
            sizes[node_id] = (max(72 * scale, int(measure(text, 1)) + 36 * scale), 32 * scale)
        elif node.depth == 2:
            sizes[node_id] = (max(60 * scale, int(measure(text, 2)) + 32 * scale), 28 * scale)
        else:
            sizes[node_id] = (int(measure(text, 3)) + 10 * scale, 22 * scale)

    column_gap = 150 * scale
    row_gap = 14 * scale
    l1_min_band = 58 * scale

    widths_by_depth: Dict[int, int] = {}
    for node_id, node in graph.nodes.items():
        width = sizes[node_id][0]
        widths_by_depth[node.depth] = max(widths_by_depth.get(node.depth, 0), width)
    max_depth = max(widths_by_depth) if widths_by_depth else 0
    col_left: Dict[int, int] = {}
    left = 0
    for depth in range(max_depth + 1):
        col_left[depth] = left
        left += widths_by_depth.get(depth, 0) + column_gap

    heights: Dict[str, int] = {}

    def measure_height(node_id: str) -> int:
        node = graph.nodes[node_id]
        children = node.children
        if not children:
            height = sizes[node_id][1] + row_gap
        else:
            total = sum(measure_height(child) for child in children)
            height = max(sizes[node_id][1] + row_gap, total)
        heights[node_id] = height
        return height

    measure_height(graph.root)

    positions: Dict[str, Tuple[int, int]] = {}

    def place(node_id: str, top: int) -> None:
        node = graph.nodes[node_id]
        x = col_left.get(node.depth, 0) + sizes[node_id][0] // 2
        height = heights.get(node_id, sizes[node_id][1] + row_gap)
        children = node.children
        if not children:
            positions[node_id] = (x, top + (height - row_gap) // 2)
            return
        children_height = sum(heights.get(child, 0) for child in children)
        cursor = top + (height - children_height) // 2
        for child in children:
            place(child, cursor)
            cursor += heights.get(child, 0)
        middle = (positions[children[0]][1] + positions[children[-1]][1]) // 2
        half = sizes[node_id][1] // 2
        positions[node_id] = (x, min(top + height - half, max(top + half, middle)))

    root_children = graph.nodes[graph.root].children
    band_cursor = 0
    for child in root_children:
        own = heights.get(child, sizes[child][1] + row_gap)
        band = max(own, l1_min_band)
        place(child, band_cursor + (band - own) // 2)
        band_cursor += band
    root_x = col_left.get(0, 0) + sizes[graph.root][0] // 2
    if root_children:
        root_y = (positions[root_children[0]][1] + positions[root_children[-1]][1]) // 2
    else:
        root_y = 0
    positions[graph.root] = (root_x, root_y)

    margin = 40 * scale
    min_x = min(x - sizes[node_id][0] // 2 for node_id, (x, _y) in positions.items())
    max_x = max(x + sizes[node_id][0] // 2 for node_id, (x, _y) in positions.items())
    min_y = min(y - sizes[node_id][1] // 2 for node_id, (_x, y) in positions.items())
    max_y = max(y + sizes[node_id][1] // 2 for node_id, (_x, y) in positions.items())

    # Cross-edge lanes: overlapping vertical spans get separate bulges.
    cross_pairs: List[Tuple[str, str]] = list(graph.cross_edges)
    cross_info = []
    for source, target in cross_pairs:
        sy, ty = positions[source][1], positions[target][1]
        cross_info.append({"source": source, "target": target, "start": min(sy, ty), "end": max(sy, ty), "lane": 0})

    lane_counts: Dict[Tuple[str, int], int] = {}
    for info in cross_info:
        source_node = graph.nodes[info["source"]]
        target_node = graph.nodes[info["target"]]
        if source_node.depth == target_node.depth:
            key = ("loop", source_node.depth)
        else:
            key = ("gap", min(source_node.depth, target_node.depth))
        info["key"] = key
    groups: Dict[Tuple[str, int], List[dict]] = {}
    for info in cross_info:
        groups.setdefault(info["key"], []).append(info)
    for items in groups.values():
        lane_ends: List[int] = []
        for info in sorted(items, key=lambda item: item["start"]):
            lane = next((index for index, end in enumerate(lane_ends) if end < info["start"] - 4 * scale), None)
            if lane is None:
                lane = len(lane_ends)
                lane_ends.append(info["end"])
            else:
                lane_ends[lane] = info["end"]
            info["lane"] = lane
        for info in items:
            lane_counts[info["key"]] = len(lane_ends)

    top_base = min_y - 30 * scale
    bottom_base = max_y + 30 * scale

    def bezier(p0, p1, p2, p3, steps: int = 28):
        points = []
        for step in range(steps + 1):
            t = step / steps
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
            points.append((x, y))
        return points

    def draw_dashed(draw, points, fill, width: int, dash: int, gap: int) -> None:
        distance = 0.0
        drawing = True
        run: List[Tuple[float, float]] = [points[0]]
        for start, end in zip(points, points[1:]):
            segment = ((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2) ** 0.5
            if segment == 0:
                continue
            travelled = 0.0
            while travelled < segment:
                step = min(segment - travelled, (dash if drawing else gap) - distance)
                travelled += step
                distance += step
                ratio = travelled / segment
                point = (start[0] + (end[0] - start[0]) * ratio, start[1] + (end[1] - start[1]) * ratio)
                run.append(point)
                if distance >= (dash if drawing else gap) - 0.01:
                    if drawing:
                        draw.line(run, fill=fill, width=width, joint="curve")
                    run = [point]
                    drawing = not drawing
                    distance = 0.0
        if drawing and len(run) > 1:
            draw.line(run, fill=fill, width=width, joint="curve")

    def draw_arrow(draw, tip: Tuple[float, float], direction: Tuple[float, float], fill: str) -> None:
        length = 9 * scale
        half = 4.5 * scale
        dx, dy = direction
        norm = (dx * dx + dy * dy) ** 0.5 or 1
        dx, dy = dx / norm, dy / norm
        base = (tip[0] - dx * length, tip[1] - dy * length)
        perp = (-dy, dx)
        draw.polygon(
            [
                tip,
                (base[0] + perp[0] * half, base[1] + perp[1] * half),
                (base[0] - perp[0] * half, base[1] - perp[1] * half),
            ],
            fill=fill,
        )

    def edge_points(source_id: str, target_id: str):
        source = graph.nodes[source_id]
        target = graph.nodes[target_id]
        sx, sy = positions[source_id]
        tx, ty = positions[target_id]
        s_half = sizes[source_id][0] / 2
        t_half = sizes[target_id][0] / 2
        if source.depth == target.depth:
            base_right = max(sx + s_half, tx + t_half)
            info = next(item for item in cross_info if item["source"] == source_id and item["target"] == target_id)
            lanes = lane_counts.get(info["key"], 1)
            step = min(14 * scale, (134 * scale - 34 * scale) / (lanes - 1)) if lanes > 1 else 0
            bulge = min(134 * scale, 34 * scale + info["lane"] * step)
            return (
                bezier(
                    (sx + s_half, sy),
                    (base_right + bulge, sy),
                    (base_right + bulge, ty),
                    (tx + t_half, ty),
                ),
                (tx + t_half, ty),
                (-1, 0),
            )
        if abs(source.depth - target.depth) == 1:
            forward = target.depth > source.depth
            start = (sx + s_half, sy) if forward else (sx - s_half, sy)
            end = (tx - t_half, ty) if forward else (tx + t_half, ty)
            mid = (start[0] + end[0]) / 2
            points = bezier(start, (mid, sy), (mid, ty), end)
            return points, end, (1, 0) if forward else (-1, 0)
        info = next(item for item in cross_info if item["source"] == source_id and item["target"] == target_id)
        lane = info["lane"]
        source_lane = (
            col_left.get(source.depth, 0)
            + widths_by_depth.get(source.depth, 0)
            + 24 * scale
            + lane * 8 * scale
        )
        target_lane = (
            col_left.get(target.depth, 0)
            + widths_by_depth.get(target.depth, 0)
            + 24 * scale
            + lane * 8 * scale
        )
        use_top = sy + ty <= min_y + max_y
        corridor_y = top_base - lane * 8 * scale if use_top else bottom_base + lane * 8 * scale
        points = [
            (sx + s_half, sy),
            (source_lane, sy),
            (source_lane, corridor_y),
            (target_lane, corridor_y),
            (target_lane, ty),
            (tx + t_half, ty),
        ]
        return points, (tx + t_half, ty), (-1, 0)

    canvas_width = int(max_x - min_x + margin * 2)
    canvas_height = int(max_y - min_y + margin * 2)
    image = Image.new("RGB", (max(1, canvas_width), max(1, canvas_height)), "white")
    draw = ImageDraw.Draw(image)
    offset_x = margin - min_x
    offset_y = margin - min_y

    def shift(points):
        return [(x + offset_x, y + offset_y) for x, y in points]

    for parent, child in graph.tree_edges:
        child_node = graph.nodes[child]
        accent, _tint = BRANCH_COLORS[child_node.branch % len(BRANCH_COLORS)]
        sx, sy = positions[parent]
        tx, ty = positions[child]
        start = (sx + sizes[parent][0] / 2, sy)
        end = (tx - sizes[child][0] / 2, ty)
        mid = (start[0] + end[0]) / 2
        points = shift(bezier(start, (mid, sy), (mid, ty), end))
        draw.line(points, fill=accent, width=2 * scale, joint="curve")
        draw_arrow(draw, (end[0] + offset_x, end[1] + offset_y), (1, 0), accent)

    for info in cross_info:
        source_node = graph.nodes[info["source"]]
        if source_node.branch >= 0:
            accent = BRANCH_COLORS[source_node.branch % len(BRANCH_COLORS)][0]
        else:
            accent = NEUTRAL_ACCENT
        points, end, direction = edge_points(info["source"], info["target"])
        draw_dashed(draw, shift(points), accent, max(1, int(1.2 * scale)), 5 * scale, 4 * scale)
        draw_arrow(draw, (end[0] + offset_x, end[1] + offset_y), direction, accent)

    for node_id in graph.order:
        node = graph.nodes[node_id]
        x, y = positions[node_id]
        x += offset_x
        y += offset_y
        width, height = sizes[node_id]
        text = shorten(node.label)
        if node.depth == 0:
            draw.text((x, y), text, font=fonts[0], fill="#000000", anchor="mm")
        elif node.depth == 1:
            accent, _tint = BRANCH_COLORS[node.branch % len(BRANCH_COLORS)]
            draw.rounded_rectangle(
                (x - width / 2, y - height / 2, x + width / 2, y + height / 2),
                radius=8 * scale,
                fill=accent,
            )
            draw.text((x, y), text, font=fonts[1], fill="#1a1a1a", anchor="mm")
        elif node.depth == 2:
            _accent, tint = BRANCH_COLORS[node.branch % len(BRANCH_COLORS)]
            draw.rounded_rectangle(
                (x - width / 2, y - height / 2, x + width / 2, y + height / 2),
                radius=8 * scale,
                fill=tint,
            )
            draw.text((x, y), text, font=fonts[2], fill="#2b2b2b", anchor="mm")
        else:
            draw.text((x, y), text, font=fonts[3], fill="#333333", anchor="mm")

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue(), image.width, image.height


# -- entry point ------------------------------------------------------------


def export_source_analysis(
    analysis: SourceCommandAnalysis,
    fmt: str,
    lang: str = "zh",
    filename: str = "",
) -> ExportResult:
    graph = build_call_graph(analysis)
    name = _export_stem(analysis.command_name) or "source"
    custom_filename = normalize_export_filename(filename, fmt) if filename.strip() else ""
    if fmt == "markdown":
        return ExportResult(
            content=render_markdown(analysis, graph, lang).encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            filename=custom_filename or f"{name}-call-graph.md",
        )
    if fmt == "txt":
        return ExportResult(
            content=render_text(analysis, graph, lang).encode("utf-8"),
            media_type="text/plain; charset=utf-8",
            filename=custom_filename or f"{name}-call-graph.txt",
        )
    if fmt == "docx":
        return ExportResult(
            content=_render_docx(analysis, graph, lang),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=custom_filename or f"{name}-call-graph.docx",
        )
    if fmt == "json":
        return ExportResult(
            content=json.dumps(analysis.model_dump(mode="json"), ensure_ascii=False, indent=2).encode("utf-8"),
            media_type="application/json; charset=utf-8",
            filename=custom_filename or f"{name}-source-analysis.json",
        )
    raise ValueError(f"unsupported export format: {fmt}")
