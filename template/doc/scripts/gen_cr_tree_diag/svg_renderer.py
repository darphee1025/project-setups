"""
SVG renderer for CRG clock/reset trees.

The SVG output is intended for direct review in documents and browsers while
keeping the same graph semantics and node styling as the editable outputs.
"""
import xml.etree.ElementTree as ET
from typing import Dict, List, Tuple

from graph import Graph, Node
from styles import get_node_style, get_edge_color


SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)


def _svg(tag: str, attrs: dict = None) -> ET.Element:
    return ET.Element(f"{{{SVG_NS}}}{tag}", attrs or {})


def _sub(parent: ET.Element, tag: str, attrs: dict = None) -> ET.Element:
    return ET.SubElement(parent, f"{{{SVG_NS}}}{tag}", attrs or {})


class SvgRenderer:
    def render(self, graph: Graph, output_path: str, title: str = "CRG Clock Tree"):
        min_x, min_y, max_x, max_y = self._bounds(graph)
        pad_left = 70
        pad_top = 35
        pad_right = 90
        pad_bottom = 70
        width = int(max_x - min_x + pad_left + pad_right)
        height = int(max_y - min_y + pad_top + pad_bottom)
        offset_x = pad_left - min_x
        offset_y = pad_top - min_y

        root = _svg("svg", {
            "width": str(width),
            "height": str(height),
            "viewBox": f"0 0 {width} {height}",
            "role": "img",
            "aria-label": title,
        })
        _sub(root, "rect", {
            "x": "0",
            "y": "0",
            "width": str(width),
            "height": str(height),
            "fill": "#ffffff",
        })
        self._add_defs(root)
        self._add_title(root, title, graph, offset_x, offset_y)

        source_names = sorted({
            name for name, node in graph.nodes.items()
            if node.node_type.startswith("source")
        })
        source_index_map = {name: i for i, name in enumerate(source_names)}
        gate_entry_map = self._gate_entry_map(graph)

        edge_group = _sub(root, "g", {"fill": "none", "stroke-linecap": "round", "stroke-linejoin": "round"})
        self._add_edges(edge_group, graph, source_index_map, gate_entry_map, offset_x, offset_y)

        node_group = _sub(root, "g", {"font-family": "Arial, Helvetica, sans-serif"})
        for node in graph.nodes.values():
            self._add_node(node_group, node, offset_x, offset_y)

        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ")
        tree.write(output_path, encoding="utf-8", xml_declaration=True)
        print(f"Saved: {output_path}")

    def _bounds(self, graph: Graph) -> Tuple[float, float, float, float]:
        min_x = min((n.x for n in graph.nodes.values()), default=0)
        min_y = min((n.y for n in graph.nodes.values()), default=0)
        max_x = 0
        max_y = 0
        for node in graph.nodes.values():
            style = get_node_style(node.node_type, node.attr)
            max_x = max(max_x, node.x + float(style.get("width", 220)))
            max_y = max(max_y, node.y + float(style.get("height", 40)))
        return min_x, min_y, max_x, max_y

    def _add_defs(self, root: ET.Element):
        defs = _sub(root, "defs")
        marker = _sub(defs, "marker", {
            "id": "arrow",
            "markerWidth": "10",
            "markerHeight": "10",
            "refX": "8",
            "refY": "3",
            "orient": "auto",
            "markerUnits": "strokeWidth",
        })
        _sub(marker, "path", {
            "d": "M0,0 L0,6 L9,3 z",
            "fill": "context-stroke",
        })

    def _add_title(self, root: ET.Element, title: str, graph: Graph, offset_x: float, offset_y: float):
        sources = sum(1 for n in graph.nodes.values() if n.node_type.startswith("source"))
        outputs = sum(1 for n in graph.nodes.values() if n.node_type == "output")
        divs = sum(1 for n in graph.nodes.values() if n.node_type == "div")
        icgs = sum(1 for n in graph.nodes.values() if n.node_type in ("icg", "icg_off"))
        occs = sum(1 for n in graph.nodes.values() if n.node_type == "occ")
        text = _sub(root, "text", {
            "x": str(80 + offset_x),
            "y": str(25 + offset_y),
            "fill": "#2c3e50",
            "font-family": "Arial, Helvetica, sans-serif",
            "font-size": "18",
            "font-weight": "700",
        })
        _sub(text, "tspan", {"x": str(80 + offset_x), "dy": "0"}).text = title
        summary = f"{sources} sources  |  {outputs} outputs  |  {divs} DIV  |  {icgs} ICG  |  {occs} OCC"
        _sub(text, "tspan", {"x": str(80 + offset_x), "dy": "22"}).text = summary

    def _gate_entry_map(self, graph: Graph) -> dict:
        gate_entry_map = {}
        for dst_name, node in graph.nodes.items():
            if node.node_type not in ("mux", "rst_and"):
                continue
            inputs = [src for src, d in graph.edges if d == dst_name]
            for i, src in enumerate(inputs):
                if node.node_type == "mux":
                    gate_entry_map[(src, dst_name)] = 10 if i == 0 else 30
                else:
                    gate_entry_map[(src, dst_name)] = 15 if i == 0 else 45
        return gate_entry_map

    def _add_edges(self, group: ET.Element, graph: Graph, source_index_map: Dict[str, int], gate_entry_map: dict, offset_x: float, offset_y: float):
        source_edges = {}
        for src, dst in graph.edges:
            if graph.nodes[src].node_type.startswith("source"):
                source_edges.setdefault(src, []).append((src, dst))

        for src_name, edges in source_edges.items():
            src_node = graph.nodes[src_name]
            src_w, src_h = self._node_size(src_node)
            start_x = src_node.x + src_w
            start_y = src_node.y + src_h / 2
            bus_x = start_x + 5 + source_index_map.get(src_name, 0) * 10
            color = get_edge_color(src_name, source_index_map)
            for src, dst in edges:
                if dst not in graph.nodes:
                    continue
                dst_node = graph.nodes[dst]
                _, dst_h = self._node_size(dst_node)
                end_y = dst_node.y + gate_entry_map.get((src, dst), dst_h / 2)
                points = [(start_x, start_y), (bus_x, start_y), (bus_x, end_y), (dst_node.x, end_y)]
                self._polyline(group, points, color, offset_x, offset_y)

        for src, dst in graph.edges:
            if graph.nodes[src].node_type.startswith("source"):
                continue
            src_node = graph.nodes[src]
            dst_node = graph.nodes[dst]
            src_w, src_h = self._node_size(src_node)
            _, dst_h = self._node_size(dst_node)
            start_x = src_node.x + src_w
            start_y = src_node.y + src_h / 2
            end_y = dst_node.y + gate_entry_map.get((src, dst), dst_h / 2)
            mid_x = start_x + 30
            color = get_edge_color(self._get_root_source(graph, src), source_index_map)
            points = [(start_x, start_y), (mid_x, start_y), (mid_x, end_y), (dst_node.x, end_y)]
            self._polyline(group, points, color, offset_x, offset_y)

    def _polyline(self, group: ET.Element, points: List[Tuple[float, float]], color: str, offset_x: float, offset_y: float):
        point_text = " ".join(f"{int(x + offset_x)},{int(y + offset_y)}" for x, y in points)
        _sub(group, "polyline", {
            "points": point_text,
            "stroke": color,
            "stroke-width": "2",
            "marker-end": "url(#arrow)",
        })

    def _add_node(self, group: ET.Element, node: Node, offset_x: float, offset_y: float):
        style = get_node_style(node.node_type, node.attr)
        x = node.x + offset_x
        y = node.y + offset_y
        w = float(style.get("width", 220))
        h = float(style.get("height", 40))
        fill = style.get("fillColor", "#ffffff")
        stroke = style.get("strokeColor", "#666666")
        font_color = style.get("fontColor", "#333333")

        if node.node_type == "mux":
            points = [
                (x + 14, y), (x + w, y), (x + w - 14, y + h), (x, y + h),
            ]
            _sub(group, "polygon", {
                "points": " ".join(f"{int(px)},{int(py)}" for px, py in points),
                "fill": fill,
                "stroke": stroke,
                "stroke-width": "2",
            })
        elif node.node_type == "inv":
            points = [(x, y), (x, y + h), (x + w - 8, y + h / 2)]
            _sub(group, "polygon", {
                "points": " ".join(f"{int(px)},{int(py)}" for px, py in points),
                "fill": fill,
                "stroke": stroke,
                "stroke-width": "2",
            })
            _sub(group, "circle", {
                "cx": str(int(x + w - 4)),
                "cy": str(int(y + h / 2)),
                "r": "4",
                "fill": "#ffffff",
                "stroke": stroke,
                "stroke-width": "2",
            })
        else:
            _sub(group, "rect", {
                "x": str(int(x)),
                "y": str(int(y)),
                "width": str(int(w)),
                "height": str(int(h)),
                "rx": "6",
                "ry": "6",
                "fill": "none" if fill == "none" else fill,
                "stroke": "none" if stroke == "none" else stroke,
                "stroke-width": "2",
            })

        self._add_label(group, node, x, y, w, h, font_color, int(style.get("fontSize", 12)))

    def _add_label(self, group: ET.Element, node: Node, x: float, y: float, w: float, h: float, color: str, font_size: int):
        lines = self._get_display_text(node).splitlines() or [""]
        text = _sub(group, "text", {
            "x": str(int(x + w / 2)),
            "y": str(int(y + h / 2 - (len(lines) - 1) * font_size * 0.6)),
            "fill": color,
            "font-size": str(font_size),
            "font-weight": "700",
            "text-anchor": "middle",
            "dominant-baseline": "middle",
        })
        for idx, line in enumerate(lines):
            attrs = {"x": str(int(x + w / 2))}
            attrs["dy"] = "0" if idx == 0 else str(int(font_size * 1.2))
            _sub(text, "tspan", attrs).text = line

    def _node_size(self, node: Node) -> Tuple[float, float]:
        style = get_node_style(node.node_type, node.attr)
        return float(style.get("width", 220)), float(style.get("height", 40))

    def _get_display_text(self, node: Node) -> str:
        if node.node_type == "mux":
            text = node.attr if node.attr else "MUX"
        elif node.node_type == "rst_and":
            text = node.attr if node.attr else "&"
        elif node.node_type == "div":
            text = node.attr if node.attr else "DIV"
        elif node.node_type in ("icg", "icg_off"):
            text = node.attr if node.attr else "ICG"
        elif node.node_type == "occ":
            text = node.attr if node.attr else "OCC"
        elif node.node_type == "reg":
            text = node.attr if node.attr else "REG"
        elif node.node_type == "soft":
            text = "SOFT"
        elif node.node_type == "and":
            text = node.attr if node.attr else "&"
        elif node.node_type == "ctrl":
            text = node.attr if node.attr else ""
        elif node.node_type == "inv":
            text = ""
        else:
            text = node.name
        if node.note and text:
            text = f"{text}\n{node.note}"
        return text

    def _get_root_source(self, graph: Graph, node_name: str) -> str:
        visited = set()
        current = node_name
        while current in graph.nodes:
            if current in visited:
                break
            visited.add(current)
            node = graph.nodes[current]
            if node.node_type.startswith("source"):
                return current
            prev = [src for src, dst in graph.edges if dst == current]
            if not prev:
                break
            current = prev[0]
        return current
