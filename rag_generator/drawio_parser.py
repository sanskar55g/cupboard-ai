"""
Draw.io / Diagrams.net ERD Parser.
Extracts entities, fields, keys, and table relationships (cardinality 1:1, 1:N, N:M)
from plain XML, deflated/compressed base64 XML, or mxGraph models.
"""

import re
import zlib
import base64
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Dict, List, Any, Optional, Tuple


class DrawioEntity:
    def __init__(self, id: str, name: str):
        self.id = id
        self.name = name
        self.fields: List[Dict[str, Any]] = []
        self.primary_keys: List[str] = []
        self.foreign_keys: List[str] = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "fields": self.fields,
            "primary_keys": self.primary_keys,
            "foreign_keys": self.foreign_keys
        }


class DrawioRelationship:
    def __init__(
        self,
        id: str,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None,
        source_table: str = "",
        target_table: str = "",
        cardinality: str = "1:N",
        source_col: str = "",
        target_col: str = "",
        label: str = ""
    ):
        self.id = id
        self.source_id = source_id
        self.target_id = target_id
        self.source_table = source_table
        self.target_table = target_table
        self.cardinality = cardinality
        self.source_col = source_col
        self.target_col = target_col
        self.label = label

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_table": self.source_table,
            "target_table": self.target_table,
            "cardinality": self.cardinality,
            "source_column": self.source_col,
            "target_column": self.target_col,
            "label": self.label
        }


class DrawioParser:
    """Parses Draw.io diagram files into structured entities and relationships."""

    @classmethod
    def _strip_html(cls, text: str) -> str:
        """Strip HTML tags and convert entities to plain text."""
        if not text:
            return ""
        t = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
        t = re.sub(r"</div>", "\n", t, flags=re.IGNORECASE)
        t = re.sub(r"<[^>]+>", "", t)
        t = urllib.parse.unquote(t)
        return t.strip()

    @classmethod
    def _decode_diagram_content(cls, raw_content: str) -> str:
        """
        Decompress draw.io compressed XML if needed.
        Draw.io compresses inner diagram XML using raw deflate + base64 + urlencoding.
        """
        content = raw_content.strip()
        if "<mxGraphModel" in content or "<root" in content or "<mxCell" in content:
            return content

        try:
            decoded_b64 = base64.b64decode(content)
            try:
                decompressed = zlib.decompress(decoded_b64, -15).decode("utf-8")
            except Exception:
                decompressed = zlib.decompress(decoded_b64).decode("utf-8")

            return urllib.parse.unquote(decompressed)
        except Exception:
            return content

    @classmethod
    def parse_xml_string(cls, xml_text: str) -> Tuple[Dict[str, DrawioEntity], List[DrawioRelationship]]:
        """
        Parse draw.io XML content and extract entities and relationships.
        """
        entities: Dict[str, DrawioEntity] = {}
        relationships: List[DrawioRelationship] = []

        try:
            root = ET.fromstring(xml_text)
        except Exception:
            decoded = cls._decode_diagram_content(xml_text)
            try:
                root = ET.fromstring(decoded)
            except Exception:
                return entities, relationships

        # Find all diagram elements
        diagram_nodes = root.findall(".//diagram")
        if diagram_nodes:
            for d in diagram_nodes:
                if list(d):
                    # Direct XML children inside <diagram> (e.g. <mxGraphModel>)
                    e_sub, r_sub = cls._parse_model_root(d)
                    entities.update(e_sub)
                    relationships.extend(r_sub)
                elif d.text and d.text.strip():
                    # Base64/deflate encoded diagram string
                    decomp = cls._decode_diagram_content(d.text.strip())
                    try:
                        sub_root = ET.fromstring(decomp)
                        e_sub, r_sub = cls._parse_model_root(sub_root)
                        entities.update(e_sub)
                        relationships.extend(r_sub)
                    except Exception:
                        pass
        else:
            e_sub, r_sub = cls._parse_model_root(root)
            entities.update(e_sub)
            relationships.extend(r_sub)

        return entities, relationships

    @classmethod
    def _parse_model_root(cls, root: ET.Element) -> Tuple[Dict[str, DrawioEntity], List[DrawioRelationship]]:
        entities: Dict[str, DrawioEntity] = {}
        relationships: List[DrawioRelationship] = []
        cells = root.findall(".//mxCell")

        cell_id_map: Dict[str, ET.Element] = {}
        for c in cells:
            cid = c.get("id")
            if cid:
                cell_id_map[cid] = c

        # Pass 1: Identify Tables / Entities
        for c in cells:
            cid = c.get("id")
            val = cls._strip_html(c.get("value", ""))
            style = c.get("style", "")
            is_vertex = c.get("vertex") == "1"
            parent = c.get("parent")

            if not is_vertex or not cid:
                continue

            is_table = (
                "shape=table" in style
                or "swimlane" in style
                or "shape=mxgraph.er.table" in style
                or "shape=mxgraph.er.entity" in style
                or "table;" in style
                or (parent in ("0", "1") and val and not c.get("edge"))
            )

            if is_table and val:
                lines = [l.strip() for l in val.split("\n") if l.strip()]
                table_name = lines[0] if lines else val
                table_name = re.sub(r"^([a-zA-Z0-9_]+).*", r"\1", table_name).strip()

                if table_name:
                    entity = DrawioEntity(id=cid, name=table_name)
                    for line in lines[1:]:
                        clean_line = line.strip("+-*# ")
                        is_pk = "PK" in line.upper() or line.startswith("#")
                        is_fk = "FK" in line.upper()
                        f_name = clean_line.split()[0] if clean_line else ""
                        if f_name:
                            entity.fields.append({
                                "name": f_name,
                                "raw": line,
                                "is_pk": is_pk,
                                "is_fk": is_fk
                            })
                            if is_pk and f_name:
                                entity.primary_keys.append(f_name)
                            if is_fk and f_name:
                                entity.foreign_keys.append(f_name)

                    entities[cid] = entity

        # Pass 2: Identify Table Child Rows (where columns are child mxCells with parent=table_id)
        for c in cells:
            parent = c.get("parent")
            if parent in entities:
                val = cls._strip_html(c.get("value", ""))
                if val:
                    entity = entities[parent]
                    is_pk = "PK" in val.upper() or "primary" in val.lower() or val.startswith("#")
                    is_fk = "FK" in val.upper() or "foreign" in val.lower()
                    field_name = re.sub(r"^[\s\+\-\*\#\s]*([a-zA-Z0-9_]+).*", r"\1", val).strip()
                    if field_name and field_name != entity.name:
                        entity.fields.append({
                            "name": field_name,
                            "raw": val,
                            "is_pk": is_pk,
                            "is_fk": is_fk
                        })
                        if is_pk and field_name not in entity.primary_keys:
                            entity.primary_keys.append(field_name)
                        if is_fk and field_name not in entity.foreign_keys:
                            entity.foreign_keys.append(field_name)

        # Pass 3: Identify Connectors / Relationships
        for c in cells:
            if c.get("edge") == "1":
                edge_id = c.get("id") or ""
                source_id = c.get("source")
                target_id = c.get("target")
                val = cls._strip_html(c.get("value", ""))
                style = c.get("style", "")

                src_entity = entities.get(source_id)
                tgt_entity = entities.get(target_id)

                if not src_entity and source_id in cell_id_map:
                    parent_id = cell_id_map[source_id].get("parent")
                    src_entity = entities.get(parent_id)

                if not tgt_entity and target_id in cell_id_map:
                    parent_id = cell_id_map[target_id].get("parent")
                    tgt_entity = entities.get(parent_id)

                src_name = src_entity.name if src_entity else ""
                tgt_name = tgt_entity.name if tgt_entity else ""

                cardinality = "1:N"
                if "1:1" in val or "1..1" in val:
                    cardinality = "1:1"
                elif "N:M" in val or "M:N" in val or "*..*" in val:
                    cardinality = "N:M"
                elif "1:N" in val or "1..*" in val or "1:M" in val:
                    cardinality = "1:N"
                elif "endArrow=ERmany" in style or "startArrow=ERmany" in style:
                    cardinality = "1:N"

                rel = DrawioRelationship(
                    id=edge_id,
                    source_id=source_id,
                    target_id=target_id,
                    source_table=src_name,
                    target_table=tgt_name,
                    cardinality=cardinality,
                    label=val
                )
                relationships.append(rel)

        return entities, relationships


def parse_drawio_file(filepath: str) -> Tuple[Dict[str, DrawioEntity], List[DrawioRelationship]]:
    """Helper to parse a Draw.io file directly."""
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    return DrawioParser.parse_xml_string(content)
