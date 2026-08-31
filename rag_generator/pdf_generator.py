"""
Pure-Python PDF & HTML Generator for RAG Context Documents.
Renders structured Markdown into standard, publication-quality PDF 1.4 documents
with zero external dependencies (no Chrome, no pip libraries required).
Also supports HTML companion output.
"""

import os
import re
import html
from typing import List, Dict, Any, Tuple, Optional


class PDFCanvas:
    """A lightweight, pure-Python PDF 1.4 page and document builder."""

    def __init__(self, page_width: float = 595.28, page_height: float = 841.89):  # A4 size in points (72 pt/inch)
        self.width = page_width
        self.height = page_height
        self.margin_x = 40.0
        self.margin_top = 45.0
        self.margin_bottom = 45.0
        self.content_width = self.width - 2 * self.margin_x

        self.pages: List[List[str]] = []
        self.current_page_ops: List[str] = []
        self.cursor_y = self.height - self.margin_top
        self.page_number = 1

    def new_page(self):
        """Finalize current page and start a new page."""
        if self.current_page_ops:
            # Add page number footer
            footer_text = f"Page {self.page_number}"
            self.current_page_ops.append(
                f"BT /F1 9 Tf 0.4 0.4 0.4 rg 1 0 0 1 {self.width - self.margin_x - 40} {self.margin_bottom - 20} Tm ({self._escape_text(footer_text)}) Tj ET"
            )
            # Add subtle footer line
            self.current_page_ops.append(
                f"0.85 0.85 0.85 RG 0.5 w {self.margin_x} {self.margin_bottom - 10} m {self.width - self.margin_x} {self.margin_bottom - 10} l S"
            )
            self.pages.append(self.current_page_ops)
            self.page_number += 1
            self.current_page_ops = []
        self.cursor_y = self.height - self.margin_top

    def ensure_space(self, height_needed: float):
        """Trigger page break if remaining height is insufficient."""
        if self.cursor_y - height_needed < self.margin_bottom:
            self.new_page()

    @staticmethod
    def _escape_text(text: str) -> str:
        """Escape text for PDF strings."""
        t = (
            text.replace("—", " - ")
            .replace("–", "-")
            .replace("“", '"')
            .replace("”", '"')
            .replace("‘", "'")
            .replace("’", "'")
            .replace("►", "->")
            .replace("◄", "<-")
            .replace("─", "-")
            .replace("│", "|")
            .replace("┌", "+")
            .replace("┐", "+")
            .replace("└", "+")
            .replace("┘", "+")
            .replace("├", "+")
            .replace("┤", "+")
            .replace("┬", "+")
            .replace("┴", "+")
            .replace("┼", "+")
            .replace("₹", "INR ")
            .replace("🔗", "")
            .replace("📐", "")
            .replace("💡", "")
            .replace("🔒", "")
            .replace("🧩", "")
            .replace("📊", "")
            .replace("🚫", "")
            .replace("✅", "[x]")
            .replace("❌", "[!]")
            .replace("⚠️", "[!]")
            .replace("🛠️", "")
            .replace("📦", "")
            .replace("🎉", "")
            .replace("🚀", "")
            .replace("📖", "")
            .replace("⏱️", "")
        )
        return (
            t.replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
            .encode("latin-1", "replace")
            .decode("latin-1")
        )

    def draw_text(self, text: str, font: str = "F1", size: float = 10.0, color: Tuple[float, float, float] = (0.15, 0.15, 0.15), x: Optional[float] = None, y: Optional[float] = None):
        """Draw a single line of text."""
        pos_x = x if x is not None else self.margin_x
        pos_y = y if y is not None else self.cursor_y
        esc = self._escape_text(text)
        r, g, b = color
        op = f"BT /{font} {size} Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {pos_x:.2f} {pos_y:.2f} Tm ({esc}) Tj ET"
        self.current_page_ops.append(op)

    def draw_rect(self, x: float, y: float, w: float, h: float, fill_color: Optional[Tuple[float, float, float]] = None, stroke_color: Optional[Tuple[float, float, float]] = None, line_width: float = 1.0):
        """Draw rectangle with optional fill and stroke."""
        ops = []
        if fill_color:
            r, g, b = fill_color
            ops.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
        if stroke_color:
            r, g, b = stroke_color
            ops.append(f"{r:.3f} {g:.3f} {b:.3f} RG {line_width:.2f} w")
        
        ops.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re")
        if fill_color and stroke_color:
            ops.append("B")
        elif fill_color:
            ops.append("f")
        elif stroke_color:
            ops.append("S")
        self.current_page_ops.append(" ".join(ops))

    def draw_line(self, x1: float, y1: float, x2: float, y2: float, stroke_color: Tuple[float, float, float] = (0.8, 0.8, 0.8), line_width: float = 1.0):
        """Draw a straight line."""
        r, g, b = stroke_color
        op = f"{r:.3f} {g:.3f} {b:.3f} RG {line_width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S"
        self.current_page_ops.append(op)

    def add_h1(self, text: str):
        """Add main document title."""
        self.ensure_space(50)
        self.cursor_y -= 10
        self.draw_text(text, font="F2", size=18.0, color=(0.1, 0.15, 0.2))
        self.cursor_y -= 8
        self.draw_line(self.margin_x, self.cursor_y, self.width - self.margin_x, self.cursor_y, stroke_color=(0.1, 0.4, 0.8), line_width=2.0)
        self.cursor_y -= 16

    def add_h2(self, text: str):
        """Add section heading."""
        self.ensure_space(40)
        self.cursor_y -= 14
        self.draw_text(text, font="F2", size=13.5, color=(0.1, 0.2, 0.35))
        self.cursor_y -= 5
        self.draw_line(self.margin_x, self.cursor_y, self.width - self.margin_x, self.cursor_y, stroke_color=(0.85, 0.88, 0.92), line_width=1.0)
        self.cursor_y -= 12

    def add_h3(self, text: str):
        """Add subsection heading."""
        self.ensure_space(28)
        self.cursor_y -= 10
        self.draw_text(text, font="F2", size=11.0, color=(0.15, 0.2, 0.3))
        self.cursor_y -= 8

    def add_purpose_box(self, text: str):
        """Add highlighted callout box for document purpose."""
        lines = self._wrap_text(text, font="F1", size=9.5, max_width=self.content_width - 24)
        box_h = len(lines) * 14 + 14
        self.ensure_space(box_h + 10)
        self.cursor_y -= box_h

        self.draw_rect(self.margin_x, self.cursor_y, self.content_width, box_h, fill_color=(0.95, 0.97, 1.0), stroke_color=(0.8, 0.87, 0.95), line_width=1.0)
        self.draw_rect(self.margin_x, self.cursor_y, 4, box_h, fill_color=(0.05, 0.45, 0.85))

        ty = self.cursor_y + box_h - 14
        for line in lines:
            self.draw_text(line, font="F1", size=9.5, color=(0.15, 0.2, 0.3), x=self.margin_x + 12, y=ty)
            ty -= 14

        self.cursor_y -= 12

    def add_paragraph(self, text: str):
        """Add regular prose paragraph."""
        lines = self._wrap_text(text, font="F1", size=9.5, max_width=self.content_width)
        self.ensure_space(len(lines) * 13 + 6)
        for line in lines:
            self.draw_text(line, font="F1", size=9.5, color=(0.2, 0.2, 0.2))
            self.cursor_y -= 13
        self.cursor_y -= 6

    def add_bullet(self, text: str):
        """Add a bullet point item."""
        lines = self._wrap_text(text, font="F1", size=9.5, max_width=self.content_width - 15)
        self.ensure_space(len(lines) * 13 + 4)
        self.draw_text("-", font="F2", size=10.0, color=(0.1, 0.45, 0.8), x=self.margin_x + 4, y=self.cursor_y)
        for line in lines:
            self.draw_text(line, font="F1", size=9.5, color=(0.2, 0.2, 0.2), x=self.margin_x + 15, y=self.cursor_y)
            self.cursor_y -= 13
        self.cursor_y -= 4

    def add_code_block(self, code: str, title: Optional[str] = None):
        """Add formatted syntax/code box."""
        raw_lines = code.strip().split("\n")
        line_h = 11.5
        box_h = len(raw_lines) * line_h + 16
        self.ensure_space(min(box_h + 10, 180))

        self.cursor_y -= 4
        for line in raw_lines:
            self.ensure_space(line_h + 8)
            self.draw_rect(self.margin_x, self.cursor_y - line_h, self.content_width, line_h + 2, fill_color=(0.965, 0.97, 0.98))
            disp_line = line[:85]
            self.draw_text(disp_line, font="F3", size=8.5, color=(0.1, 0.15, 0.25), x=self.margin_x + 8, y=self.cursor_y - line_h + 3)
            self.cursor_y -= line_h

        self.cursor_y -= 10

    def add_table(self, header: List[str], rows: List[List[str]]):
        """Add formatted data table."""
        num_cols = len(header)
        if num_cols == 0:
            return

        col_w = self.content_width / num_cols
        widths = [col_w] * num_cols

        if num_cols == 4 and header[0].lower() in ("column", "column name"):
            widths = [self.content_width * 0.30, self.content_width * 0.22, self.content_width * 0.13, self.content_width * 0.35]
        elif num_cols == 3:
            widths = [self.content_width * 0.30, self.content_width * 0.35, self.content_width * 0.35]
        elif num_cols == 2:
            widths = [self.content_width * 0.40, self.content_width * 0.60]

        row_h = 16.0
        self.ensure_space(row_h * 2 + 10)

        # Header
        self.draw_rect(self.margin_x, self.cursor_y - row_h, self.content_width, row_h, fill_color=(0.93, 0.95, 0.98), stroke_color=(0.8, 0.85, 0.9), line_width=0.8)
        cur_x = self.margin_x
        for i, h_text in enumerate(header):
            self.draw_text(h_text[:25], font="F2", size=8.5, color=(0.1, 0.15, 0.25), x=cur_x + 5, y=self.cursor_y - row_h + 4)
            cur_x += widths[i]
        self.cursor_y -= row_h

        # Rows
        alt = False
        for row in rows:
            self.ensure_space(row_h + 4)
            fill = (0.985, 0.99, 1.0) if alt else (1.0, 1.0, 1.0)
            alt = not alt
            self.draw_rect(self.margin_x, self.cursor_y - row_h, self.content_width, row_h, fill_color=fill, stroke_color=(0.88, 0.9, 0.92), line_width=0.5)
            
            cur_x = self.margin_x
            for i, cell in enumerate(row):
                if i < len(widths):
                    clean_cell = cell.replace("`", "").strip()
                    c_font = "F2" if "PK" in clean_cell or "FK" in clean_cell else "F1"
                    c_color = (0.8, 0.1, 0.1) if "PK" in clean_cell else ((0.05, 0.4, 0.8) if "FK" in clean_cell else (0.2, 0.2, 0.2))
                    self.draw_text(clean_cell[:35], font=c_font, size=8.0, color=c_color, x=cur_x + 5, y=self.cursor_y - row_h + 4)
                    cur_x += widths[i]
            self.cursor_y -= row_h

        self.cursor_y -= 10

    def _wrap_text(self, text: str, font: str, size: float, max_width: float) -> List[str]:
        words = text.replace("`", "").split()
        if not words:
            return []
        lines = []
        current_line = []
        char_width = size * 0.52

        for w in words:
            candidate = " ".join(current_line + [w])
            if len(candidate) * char_width <= max_width:
                current_line.append(w)
            else:
                if current_line:
                    lines.append(" ".join(current_line))
                current_line = [w]
        if current_line:
            lines.append(" ".join(current_line))
        return lines

    def build_pdf_bytes(self) -> bytes:
        self.new_page()

        objects: List[bytes] = []

        def add_obj(body_str: str) -> int:
            obj_idx = len(objects) + 1
            obj_bytes = f"{obj_idx} 0 obj\n{body_str}\nendobj\n".encode("latin-1")
            objects.append(obj_bytes)
            return obj_idx

        catalog_idx = add_obj("<< /Type /Catalog /Pages 2 0 R >>")
        pages_placeholder_idx = len(objects)
        objects.append(b"")

        f1_idx = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2_idx = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        f3_idx = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")
        f4_idx = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>")

        resources_str = f"<< /Font << /F1 {f1_idx} 0 R /F2 {f2_idx} 0 R /F3 {f3_idx} 0 R /F4 {f4_idx} 0 R >> >>"

        page_obj_ids = []
        for p_ops in self.pages:
            stream_body = "\n".join(p_ops)
            stream_bytes = stream_body.encode("latin-1")
            stream_len = len(stream_bytes)
            
            content_str = f"<< /Length {stream_len} >>\nstream\n{stream_body}\nendstream"
            content_idx = add_obj(content_str)

            page_str = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.width} {self.height}] "
                f"/Contents {content_idx} 0 R /Resources {resources_str} >>"
            )
            page_idx = add_obj(page_str)
            page_obj_ids.append(f"{page_idx} 0 R")

        kids_str = " ".join(page_obj_ids)
        pages_body = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(self.pages)} >>"
        objects[pages_placeholder_idx] = f"2 0 obj\n{pages_body}\nendobj\n".encode("latin-1")

        header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
        output = bytearray(header)
        offsets = [0]

        for obj_b in objects:
            offsets.append(len(output))
            output.extend(obj_b)

        xref_offset = len(output)
        total_objs = len(objects) + 1
        xref_lines = [f"xref\n0 {total_objs}\n0000000000 65535 f \n"]
        for off in offsets[1:]:
            xref_lines.append(f"{off:010d} 00000 n \n")

        trailer = (
            f"trailer\n<< /Size {total_objs} /Root {catalog_idx} 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        )

        output.extend("".join(xref_lines).encode("latin-1"))
        output.extend(trailer.encode("latin-1"))
        return bytes(output)


class PDFGenerator:
    """High-level Markdown to PDF and HTML generator."""

    CSS_STYLES = """
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 13px; line-height: 1.6; color: #24292f; margin: 30px auto; max-width: 850px; }
    h1 { font-size: 22px; border-bottom: 2px solid #0969da; padding-bottom: 6px; }
    h2 { font-size: 16px; border-bottom: 1px solid #eaeef2; padding-bottom: 4px; margin-top: 20px; }
    table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 12px; }
    th { background-color: #f6f8fa; padding: 8px; border: 1px solid #d0d7de; text-align: left; }
    td { padding: 7px 8px; border: 1px solid #d0d7de; }
    pre { background-color: #f6f8fa; border: 1px solid #d0d7de; border-radius: 6px; padding: 10px; font-family: monospace; font-size: 12px; overflow-x: auto; }
    code { font-family: monospace; background-color: #f0f2f5; padding: 2px 4px; border-radius: 4px; }
    .purpose { background: #f6f8fa; border-left: 4px solid #0969da; padding: 10px; margin-bottom: 15px; }
    """

    @classmethod
    def markdown_to_html(cls, md_text: str, title: str = "Database RAG Context") -> str:
        """Render standalone HTML."""
        lines = md_text.split("\n")
        html_lines = []
        in_code = False
        code_lines = []
        in_table = False
        table_lines = []

        def flush_t():
            nonlocal in_table, table_lines
            if not table_lines:
                in_table = False
                return ""
            res = ["<table>"]
            is_head = True
            for r in table_lines:
                cells = [c.strip() for c in r.strip("|").split("|")]
                if all(re.match(r"^:?-+:?$", c) for c in cells):
                    is_head = False
                    continue
                tag = "th" if is_head else "td"
                res.append("<tr>" + "".join(f"<{tag}>{html.escape(c)}</{tag}>" for c in cells) + "</tr>")
            res.append("</table>")
            in_table = False
            table_lines = []
            return "\n".join(res)

        for line in lines:
            if line.strip().startswith("```"):
                if in_code:
                    in_code = False
                    html_lines.append(f"<pre><code>{html.escape(chr(10).join(code_lines))}</code></pre>")
                    code_lines = []
                else:
                    if in_table:
                        html_lines.append(flush_t())
                    in_code = True
                continue

            if in_code:
                code_lines.append(line)
                continue

            if line.strip().startswith("|") and line.strip().endswith("|"):
                in_table = True
                table_lines.append(line.strip())
                continue
            elif in_table:
                html_lines.append(flush_t())

            if line.startswith("# "):
                html_lines.append(f"<h1>{html.escape(line[2:])}</h1>")
            elif line.startswith("## "):
                html_lines.append(f"<h2>{html.escape(line[3:])}</h2>")
            elif line.startswith("### "):
                html_lines.append(f"<h3>{html.escape(line[4:])}</h3>")
            elif line.startswith("Purpose:"):
                html_lines.append(f"<div class=\"purpose\"><strong>Purpose:</strong> {html.escape(line[8:])}</div>")
            elif line.strip().startswith("- "):
                html_lines.append(f"<li>{html.escape(line.strip()[2:])}</li>")
            elif line.strip():
                html_lines.append(f"<p>{html.escape(line)}</p>")

        if in_table:
            html_lines.append(flush_t())

        return f"<!DOCTYPE html><html><head><meta charset='UTF-8'><title>{html.escape(title)}</title><style>{cls.CSS_STYLES}</style></head><body>{''.join(html_lines)}</body></html>"

    @classmethod
    def render_markdown_to_pdf(cls, markdown_text: str, output_pdf_path: str, title: str = "Database RAG Context") -> str:
        """Parse markdown and render standard PDF 1.4 document."""
        canvas = PDFCanvas()
        lines = markdown_text.split("\n")

        in_code = False
        code_lines = []
        in_table = False
        table_headers = []
        table_rows = []

        def flush_tbl():
            nonlocal in_table, table_headers, table_rows
            if in_table and table_headers:
                canvas.add_table(table_headers, table_rows)
            in_table = False
            table_headers = []
            table_rows = []

        for line in lines:
            stripped = line.strip()

            if stripped.startswith("```"):
                if in_code:
                    in_code = False
                    canvas.add_code_block("\n".join(code_lines))
                    code_lines = []
                else:
                    flush_tbl()
                    in_code = True
                continue

            if in_code:
                code_lines.append(line)
                continue

            if stripped.startswith("|") and stripped.endswith("|"):
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                if all(re.match(r"^:?-+:?$", c) for c in cells):
                    continue
                if not in_table:
                    in_table = True
                    table_headers = cells
                    table_rows = []
                else:
                    table_rows.append(cells)
                continue
            elif in_table:
                flush_tbl()

            if line.startswith("# "):
                canvas.add_h1(line[2:].strip())
            elif line.startswith("## "):
                canvas.add_h2(line[3:].strip())
            elif line.startswith("### "):
                canvas.add_h3(line[4:].strip())
            elif line.startswith("Purpose:"):
                canvas.add_purpose_box(line[8:].strip())
            elif stripped.startswith("- ") or stripped.startswith("* "):
                canvas.add_bullet(stripped[2:].strip())
            elif re.match(r"^\d+\.\s+", stripped):
                m = re.match(r"^\d+\.\s+(.*)", stripped)
                canvas.add_bullet(m.group(1).strip())
            elif line.startswith("Q: "):
                canvas.ensure_space(20)
                canvas.draw_text(line, font="F2", size=10.0, color=(0.1, 0.45, 0.8))
                canvas.cursor_y -= 14
            elif stripped and stripped != "---":
                canvas.add_paragraph(stripped)

        if in_table:
            flush_tbl()
        if in_code and code_lines:
            canvas.add_code_block("\n".join(code_lines))

        pdf_bytes = canvas.build_pdf_bytes()
        os.makedirs(os.path.dirname(os.path.abspath(output_pdf_path)), exist_ok=True)
        with open(output_pdf_path, "wb") as f:
            f.write(pdf_bytes)

        return output_pdf_path

    @classmethod
    def generate_pdf(cls, markdown_text: str, output_pdf_path: str, title: str = "Database RAG Context") -> str:
        actual_pdf = cls.render_markdown_to_pdf(markdown_text, output_pdf_path, title=title)
        html_content = cls.markdown_to_html(markdown_text, title=title)
        html_path = output_pdf_path + ".html"
        try:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html_content)
        except Exception:
            pass

        return actual_pdf
