#!/usr/bin/env python3
"""
Generate design report (Word document) from Excel register documentation.
Supports both 8-bit and 16-bit register designs via command-line flags.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd
from docx import Document
from docx.shared import Pt, Inches
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH


# ---------------------------------------------------------------------------
# Directory layout
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).parent.resolve()
DOC_DIR = SCRIPT_DIR.parent
INPUTS_DIR = DOC_DIR / 'inputs'
OUTPUTS_DIR = DOC_DIR / 'outputs'

# ---------------------------------------------------------------------------
# Constants & Defaults
# ---------------------------------------------------------------------------
DEFAULT_SHEET_REGLIST = "IPREGLIST_rel1.0.0"
DEFAULT_SHEET_REGMAP = "IPREGMAP_rel1.0.0"
DEFAULT_TEMPLATE = str(INPUTS_DIR / "head.docx")
DEFAULT_OUTPUT = str(OUTPUTS_DIR / "output.docx")
DEFAULT_INPUT = str(INPUTS_DIR / "JWQ79803_registers.xlsx")

BORDER_NAMES = ['top', 'left', 'bottom', 'right', 'insideH', 'insideV']
BORDER_COLOR = '007088'
HEADER_FILL = 'E6F1F3'


# ---------------------------------------------------------------------------
# Low-level DOCX helpers
# ---------------------------------------------------------------------------
def add_bookmark(paragraph, name: str, bid: int = 0):
    """Add a bookmark to a paragraph."""
    run = paragraph.add_run()
    start = OxmlElement('w:bookmarkStart')
    start.set(qn('w:id'), str(bid))
    start.set(qn('w:name'), name)
    run._r.append(start)

    end = OxmlElement('w:bookmarkEnd')
    end.set(qn('w:id'), str(bid))
    run._r.append(end)


def create_hyperlink(paragraph, text: str, bookmark: str):
    """Create a styled hyperlink to a bookmark."""
    hyperlink = OxmlElement('w:hyperlink')
    hyperlink.set(qn('w:anchor'), bookmark)

    run = OxmlElement('w:r')
    rPr = OxmlElement('w:rPr')

    color = OxmlElement('w:color')
    color.set(qn('w:val'), '0000FF')
    rPr.append(color)

    u = OxmlElement('w:u')
    u.set(qn('w:val'), 'single')
    rPr.append(u)

    run.append(rPr)

    text_element = OxmlElement('w:t')
    text_element.text = text
    run.append(text_element)

    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def set_cell_border(cell, color: str = BORDER_COLOR, size: str = '10', val: str = 'single'):
    """Set uniform borders for a single cell."""
    tc = cell._element
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement('w:tcBorders')
    for border_name in BORDER_NAMES:
        border = OxmlElement(f'w:{border_name}')
        border.set(qn('w:val'), val)
        border.set(qn('w:sz'), size)
        border.set(qn('w:space'), '0')
        border.set(qn('w:color'), color)
        tcBorders.append(border)
    tcPr.append(tcBorders)


def set_cell_shading(cell, fill: str):
    """Set cell background fill color."""
    shading_elm = OxmlElement('w:shd')
    shading_elm.set(qn('w:fill'), fill)
    cell._element.get_or_add_tcPr().append(shading_elm)


def format_run(run, font_name: str = 'Arial', font_size: Pt = None):
    """Apply font formatting to a run."""
    if font_name:
        run.font.name = font_name
    if font_size is not None:
        run.font.size = font_size


def set_table_style(table, font_size: float = 10.5):
    """Apply uniform styling to a table (borders, fonts, alignment, header fill)."""
    # Set borders for every cell
    for row in table.rows:
        for cell in row.cells:
            set_cell_border(cell)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for run in paragraph.runs:
                    format_run(run, font_name='Arial', font_size=Pt(font_size))

    # Header row fill color
    if table.rows:
        for cell in table.rows[0].cells:
            set_cell_shading(cell, HEADER_FILL)


def set_table_col_widths(table, widths):
    """Set column widths for a table."""
    for i, width in enumerate(widths):
        if i < len(table.columns):
            table.columns[i].width = width


# ---------------------------------------------------------------------------
# Data processing helpers
# ---------------------------------------------------------------------------
def load_excel_data(input_file: str):
    """Load and preprocess register data from Excel."""
    xls = pd.ExcelFile(input_file)

    if DEFAULT_SHEET_REGLIST not in xls.sheet_names:
        raise ValueError(f"Sheet '{DEFAULT_SHEET_REGLIST}' not found in {input_file}")
    if DEFAULT_SHEET_REGMAP not in xls.sheet_names:
        raise ValueError(f"Sheet '{DEFAULT_SHEET_REGMAP}' not found in {input_file}")

    reg_list_df = pd.read_excel(xls, sheet_name=DEFAULT_SHEET_REGLIST)
    reg_map_df = pd.read_excel(xls, sheet_name=DEFAULT_SHEET_REGMAP)

    # Preprocess
    reg_map_df = reg_map_df.dropna(subset=['Bit Position', 'IP access Type', 'Bit field'])
    reg_map_df['Bit Position'] = reg_map_df['Bit Position'].astype(int)
    reg_map_df['Size'] = reg_map_df['Size'].fillna(1).astype(int)

    return reg_list_df, reg_map_df


def safe_str(value):
    """Convert a pandas cell value to a safe string."""
    if pd.isna(value):
        return ""
    return str(value)


def hex_to_bin_str(hex_val: str, bits: int = 8) -> str:
    """Convert a hex string to a zero-padded binary string."""
    try:
        return format(int(str(hex_val), 16), f'0{bits}b')
    except (ValueError, TypeError):
        return '0' * bits


# ---------------------------------------------------------------------------
# Document builders
# ---------------------------------------------------------------------------
def build_register_mapping(doc, reg_list_df):
    """Build the Register Mapping overview table with hyperlinks."""
    doc.add_heading("Register Mapping", level=2)
    table = doc.add_table(rows=1, cols=5)
    hdr_cells = table.rows[0].cells
    headers = ["Register Name", "Address", "Default Value", "Access Type", "Register Type"]
    for i, h in enumerate(headers):
        hdr_cells[i].text = h

    set_table_style(table)
    bookmarks = {}

    for _, row in reg_list_df.iterrows():
        reg_name = safe_str(row.get("Register Name", ""))
        if not reg_name:
            continue

        cells = table.add_row().cells
        p = cells[0].paragraphs[0]
        bookmark_name = f"REG_{reg_name}"
        add_bookmark(p, bookmark_name)
        create_hyperlink(p, reg_name, f"DESC_{reg_name}")

        cells[1].text = safe_str(row.get("Address", ""))
        cells[2].text = safe_str(row.get("Default Value", ""))
        cells[3].text = safe_str(row.get("IP access Type", ""))
        cells[4].text = safe_str(row.get("Register Type", ""))
        bookmarks[reg_name] = bookmark_name

    return bookmarks


def process_bit_mapping(table, reg_name: str, reg_map, access_type: str, data_width: int = 8):
    """Populate a bit-mapping row for a single register."""
    handled_bits = set()
    row_cells = table.add_row().cells
    row_cells[0].text = reg_name

    for bit_pos in sorted(reg_map['Bit Position'], reverse=True):
        if bit_pos in handled_bits:
            continue

        matches = reg_map[reg_map['Bit Position'] == bit_pos]
        if matches.empty:
            continue

        bit_data = matches.iloc[0]
        cell_access = safe_str(bit_data.get('IP access Type', ''))
        if access_type not in cell_access:
            continue

        size = int(bit_data['Size'])
        start_col = data_width - bit_pos
        end_col = start_col - (size - 1)

        if size > 1 and 0 <= end_col < len(row_cells):
            row_cells[start_col].merge(row_cells[end_col])

        row_cells[start_col].text = safe_str(bit_data.get('Bit field', ''))
        handled_bits.update(range(bit_pos, bit_pos - size, -1))


def build_access_table(doc, reg_list_df, reg_map_df, title: str, access_char: str, data_width: int = 8):
    """Build a Read or Write access mapping table."""
    doc.add_heading(title, level=2)
    cols = data_width + 1
    table = doc.add_table(rows=1, cols=cols)
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = "Reg Name"
    for i in range(data_width):
        hdr_cells[i + 1].text = f"bit{data_width - 1 - i}"

    set_table_style(table)

    for reg_name in reg_list_df['Register Name']:
        reg_map = reg_map_df[
            (reg_map_df['Register'] == reg_name) &
            (reg_map_df['IP access Type'].str.contains(access_char, na=False))
        ]
        if not reg_map.empty:
            process_bit_mapping(table, reg_name, reg_map, access_char, data_width)

    # Shrink font for mapping cells
    for row in table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    format_run(run, font_size=Pt(6.5))

    return table


def build_register_detail(doc, reg_row, reg_map_df, bookmarks: dict, data_width: int = 8):
    """Build the detailed description section for a single register."""
    reg_name = safe_str(reg_row.get('Register Name', ''))
    address = safe_str(reg_row.get('Address', ''))
    default_val = safe_str(reg_row.get('Default Value', '0x00'))
    reg_map = reg_map_df[reg_map_df['Register'] == reg_name]

    # Heading with bookmark
    heading = doc.add_heading(f'{reg_name} ({address})', level=3)
    add_bookmark(heading, f"DESC_{reg_name}")

    # Back-link
    p = doc.add_paragraph("Return to ")
    create_hyperlink(p, 'Register Map', bookmarks.get(reg_name, f"REG_{reg_name}"))

    # Reset value
    doc.add_paragraph(f"Reset Value: {default_val}")

    # Bit overview table (Write / Read / Reset)
    doc.add_paragraph()
    table = doc.add_table(rows=4, cols=data_width + 1)
    set_table_style(table)

    hdr = table.rows[0].cells
    hdr[0].text = "Bit"
    bits = range(data_width - 1, -1, -1)
    for i, bit in enumerate(bits):
        hdr[i + 1].text = str(bit)

    for row_idx, access_type in enumerate(["W", "R"]):
        cells = table.rows[row_idx + 1].cells
        cells[0].text = "Write" if access_type == "W" else "Read"
        handled = set()

        for bit in bits:
            if bit in handled:
                continue

            matches = reg_map[
                (reg_map['Bit Position'] == bit) &
                (reg_map['IP access Type'].str.contains(access_type, na=False))
            ]
            if matches.empty:
                continue

            bit_data = matches.iloc[0]
            size = int(bit_data['Size'])
            start_col = data_width - bit
            end_col = start_col - (size - 1)

            if size > 1 and 0 <= end_col < len(cells):
                cells[start_col].merge(cells[end_col])
            cells[start_col].text = safe_str(bit_data.get('Bit field', ''))
            handled.update(range(bit, bit - size, -1))

    reset_cells = table.rows[3].cells
    reset_cells[0].text = "Reset"
    bin_str = hex_to_bin_str(default_val, data_width)
    for i, bit in enumerate(bits):
        reset_cells[i + 1].text = bin_str[data_width - 1 - bit]

    doc.add_paragraph()

    # Description table
    desc_table = doc.add_table(rows=1, cols=3)
    set_table_style(desc_table)
    set_table_col_widths(desc_table, [Inches(1), Inches(2), Inches(7)])

    hdr = desc_table.rows[0].cells
    hdr[0].text = "Bit"
    hdr[1].text = "Symbol"
    hdr[2].text = "Description"

    for _, bit_row in reg_map.sort_values('Bit Position', ascending=False).iterrows():
        cells = desc_table.add_row().cells
        cells[0].text = safe_str(bit_row.get('Bit Position', ''))
        cells[1].text = safe_str(bit_row.get('Bit field', ''))
        cells[2].text = safe_str(bit_row.get('Description', ''))


def generate_document(input_file: str, template_file: str, output_file: str, data_width: int = 8):
    """Main document generation pipeline."""
    reg_list_df, reg_map_df = load_excel_data(input_file)

    doc = Document(template_file)

    # Main title
    doc.add_heading("寄存器列表", level=1)

    # Register mapping overview
    bookmarks = build_register_mapping(doc, reg_list_df)

    # Read / Write mapping tables
    build_access_table(doc, reg_list_df, reg_map_df, "Register Read Mapping", "R", data_width)
    build_access_table(doc, reg_list_df, reg_map_df, "Register Write Mapping", "W", data_width)

    # Detailed descriptions
    doc.add_heading("Detailed Register Description", level=2)
    for _, reg_row in reg_list_df.iterrows():
        build_register_detail(doc, reg_row, reg_map_df, bookmarks, data_width)

    # Placeholder sections
    doc.add_heading("子模块设计", level=1)
    doc.add_heading("测试、debug模式描述", level=1)
    doc.add_heading("其他注意事项", level=1)

    doc.save(output_file)
    print(f"Document saved to: {output_file}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Generate design report (Word) from Excel register documentation"
    )
    parser.add_argument("-i", "--input", default=DEFAULT_INPUT,
                        help=f"Input Excel file (default: {DEFAULT_INPUT})")
    parser.add_argument("-t", "--template", default=DEFAULT_TEMPLATE,
                        help=f"Word template file (default: {DEFAULT_TEMPLATE})")
    parser.add_argument("-o", "--output", default=DEFAULT_OUTPUT,
                        help=f"Output Word file (default: {DEFAULT_OUTPUT})")
    parser.add_argument("--16bit", dest="data_width", action="store_const", const=16, default=8,
                        help="Use 16-bit register width (default: 8-bit)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Print verbose information")
    args = parser.parse_args()

    input_path = Path(args.input)
    template_path = Path(args.template)

    if not input_path.exists():
        print(f"Error: Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)
    if not template_path.exists():
        print(f"Error: Template file not found: {args.template}", file=sys.stderr)
        sys.exit(1)

    try:
        generate_document(args.input, args.template, args.output, data_width=args.data_width)
    except Exception as e:
        print(f"Error generating document: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
