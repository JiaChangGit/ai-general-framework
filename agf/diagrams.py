"""Mermaid or draw.io text from a short description that names its sources. mermaid-cli and draw.io make the picture."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from .common import AgfError, read_json, write_text


MERMAID_HEADER = '''---
config:
  look: neo
  theme: neutral
  fontFamily: 'Noto Sans CJK TC, Microsoft JhengHei, PingFang TC, sans-serif'
---'''


def _display_label(value: str) -> str:
    return re.sub(r"<br\s*/?>", "\n", value, flags=re.I).replace("\r\n", "\n").replace("\r", "\n")


def _model(data: dict) -> tuple[list, list, list]:
    if not isinstance(data, dict):
        raise AgfError("Diagram input must be a JSON object")
    nodes, edges, sources = data.get("nodes", []), data.get("edges", []), data.get("sources", [])
    if not isinstance(nodes, list) or not isinstance(edges, list) or not isinstance(sources, list):
        raise AgfError("nodes, edges and sources must be arrays")
    if not 1 <= len(nodes) <= 15:
        raise AgfError("A diagram needs 1 to 15 nodes; split larger diagrams")
    ids = set()
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("id"), str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", node["id"]):
            raise AgfError("Each node needs a portable identifier")
        if node["id"] in ids or node["id"] in {"end", "participant", "state", "note"}:
            raise AgfError("Duplicate or reserved node identifier")
        if not isinstance(node.get("label"), str):
            raise AgfError("Each node needs a string label")
        label = _display_label(node["label"])
        if not label.strip() or len(label.replace("\n", "")) > 12:
            raise AgfError("Node labels need 1 to 12 visible characters; use a short alias and explain it outside the diagram")
        if node.get("shape", "process") not in ("process", "decision"):
            raise AgfError("Node shape must be process or decision")
        ids.add(node["id"])
    for edge in edges:
        if (not isinstance(edge, dict) or not isinstance(edge.get("from"), str) or not isinstance(edge.get("to"), str)
                or edge["from"] not in ids or edge["to"] not in ids):
            raise AgfError("Edge references an unknown node")
        if not isinstance(edge.get("label", ""), str):
            raise AgfError("Edge label must be a string")
    decisions = {n["id"] for n in nodes if n.get("shape") == "decision"}
    if any(e["from"] in decisions and not _display_label(e.get("label", "")).strip() for e in edges):
        raise AgfError("Every outgoing decision branch needs an explicit condition label")
    return nodes, edges, sources


def _label(value: str) -> str:
    entities = {"&": "&amp;", '"': "&quot;", "<": "&lt;", ">": "&gt;", ";": "&#59;"}
    return "<br/>".join("".join(entities.get(char, char) for char in line) for line in _display_label(value).split("\n"))


def _sequence_label(value: str) -> str:
    # Sequence syntax uses Mermaid entity codes, not HTML ampersand entities:
    # semicolons otherwise become statement separators before label rendering.
    entities = {"#": "#35;", "&": "#38;", '"': "#quot;", "<": "#lt;", ">": "#gt;", ";": "#59;", "|": "#124;"}
    return "<br/>".join("".join(entities.get(char, char) for char in line) for line in _display_label(value).split("\n"))


def mermaid(data: dict) -> str:
    nodes, edges, sources = _model(data)
    kind = data.get("kind", "flowchart")
    if kind not in ("flowchart", "sequence", "state"):
        raise AgfError("Supported diagram kinds: flowchart, sequence, state")
    if kind != "flowchart" and any(n.get("shape") == "decision" for n in nodes):
        raise AgfError("Decision shapes require flowchart; use a native Mermaid template for other diagram syntax")
    lines = [MERMAID_HEADER, "%% Sources: " + json.dumps(sources, ensure_ascii=True)]
    if kind == "sequence":
        lines.append("sequenceDiagram")
        lines.extend(f'    participant {n["id"]} as {_sequence_label(n["label"])}' for n in nodes)
        lines.extend(f'    {e["from"]}->>{e["to"]}: {_sequence_label(e.get("label", ""))}' for e in edges)
    elif kind == "state":
        lines.append("stateDiagram-v2")
        lines.extend(f'    state "{_label(n["label"])}" as {n["id"]}' for n in nodes)
        lines.extend(f'    {e["from"]} --> {e["to"]}' + (": " + _label(e["label"]) if e.get("label") else "") for e in edges)
    else:
        lines.append("flowchart LR")
        for node in nodes:
            left, right = ('{"', '"}') if node.get("shape") == "decision" else ('["', '"]')
            lines.append(f'    {node["id"]}{left}{_label(node["label"])}{right}')
        for edge in edges:
            suffix = '|"' + _label(edge["label"]).replace("|", "&#124;") + '"|' if edge.get("label") else ""
            lines.append(f'    {edge["from"]} -->{suffix} {edge["to"]}')
    return "\n".join(lines) + "\n"


def drawio(data: dict) -> str:
    nodes, edges, sources = _model(data)
    document = ET.Element("mxfile", {"host": "app.diagrams.net", "agf_sources": json.dumps(sources, ensure_ascii=False)})
    diagram = ET.SubElement(document, "diagram", {"id": "agf", "name": "Evidence diagram"})
    graph = ET.SubElement(diagram, "mxGraphModel")
    root = ET.SubElement(graph, "root")
    ET.SubElement(root, "mxCell", {"id": "0"})
    ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})
    for index, node in enumerate(nodes):
        attributes = {"id": node["id"], "value": _display_label(node["label"]), "vertex": "1", "parent": "1",
                      "style": ("rhombus;" if node.get("shape") == "decision" else "rounded=1;") + "whiteSpace=wrap;html=0;"}
        if "source" in node:
            attributes["agf_source"] = json.dumps(node["source"], ensure_ascii=False)
        cell = ET.SubElement(root, "mxCell", attributes)
        ET.SubElement(cell, "mxGeometry", {"x": str(40 + (index % 4) * 220), "y": str(40 + (index // 4) * 130),
                                            "width": "180", "height": "70", "as": "geometry"})
    for index, edge in enumerate(edges):
        edge_id = f"agf_edge_{index}"
        while any(node["id"] == edge_id for node in nodes):
            edge_id += "_"
        cell = ET.SubElement(root, "mxCell", {"id": edge_id, "edge": "1", "parent": "1",
                                               "source": edge["from"], "target": edge["to"], "value": edge.get("label", ""),
                                               "style": "edgeStyle=orthogonalEdgeStyle;html=0;endArrow=block;"})
        ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
    return ET.tostring(document, encoding="unicode", xml_declaration=True) + "\n"


def validate_drawio(text: str) -> dict:
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise AgfError("DTD/entity declarations are not accepted")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise AgfError(f"Invalid draw.io XML: {exc}") from exc
    models = [root] if root.tag == "mxGraphModel" else root.findall("./diagram/mxGraphModel")
    if not models:
        raise AgfError("Only uncompressed draw.io mxGraphModel XML is supported")
    count = 0
    for model in models:
        cells = model.findall("./root/mxCell")
        ids = [cell.get("id") for cell in cells]
        if None in ids or len(ids) != len(set(ids)):
            raise AgfError("Duplicate or missing draw.io cell IDs")
        for cell in cells:
            if cell.get("edge") == "1" and (not cell.get("source") or not cell.get("target")):
                raise AgfError("draw.io edges require source and target references")
            for key in ("parent", "source", "target"):
                if cell.get(key) is not None and cell.get(key) not in ids:
                    raise AgfError(f"Unknown draw.io {key} reference")
        count += len(cells)
    return {"status": "STRUCTURE_VALID", "models": len(models), "cells": count,
            "limitation": "XML/reference checks only; native rendering verifies presentation separately."}


def _create(args):
    source = Path(args.input)
    data = read_json(source)
    result = mermaid(data) if args.format == "mermaid" else drawio(data)
    if args.format == "drawio":
        validate_drawio(result)
    output = str(write_text(args.output, result)) if args.output else None
    return {"status": "CREATED" if output else "PREVIEW", "format": args.format, "output": output,
            "content": None if output else result, "sources": data.get("sources", []),
            "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "limitation": "Relations come from the input model; source truth and layout are not automatically verified."}


def register(subparsers):
    parser = subparsers.add_parser("diagram", help="Write a Mermaid or draw.io diagram from a short description")
    commands = parser.add_subparsers(dest="diagram_operation", required=True)
    create = commands.add_parser("create")
    create.add_argument("input")
    create.add_argument("--format", choices=["mermaid", "drawio"], required=True)
    create.add_argument("--output")
    create.set_defaults(func=_create)
