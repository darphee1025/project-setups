"""Restore the interface demo's native Excel views and column dimensions after export."""

from pathlib import Path
import sys
from zipfile import ZipFile

from lxml import etree


def restore_layout(template, generated):
    template_root = etree.fromstring(template)
    generated_root = etree.fromstring(generated)
    changed = False
    for tag in ("sheetViews", "cols"):
        source = template_root.find("{*}" + tag)
        target = generated_root.find("{*}" + tag)
        if source is None:
            continue
        if target is not None:
            generated_root.replace(target, source)
        else:
            # ECMA-376 worksheet order: views, default row/column dimensions,
            # column blocks, then cell data. Omit optional elements as needed.
            before = ["sheetFormatPr", "cols", "sheetData"] if tag == "sheetViews" else ["sheetData"]
            anchor = next(generated_root.find("{*}" + name) for name in before
                          if generated_root.find("{*}" + name) is not None)
            generated_root.insert(generated_root.index(anchor), source)
        changed = True
    return etree.tostring(generated_root, encoding="UTF-8", xml_declaration=True) if changed else generated


def main(template, generated):
    restored = generated.with_suffix(".layout.xlsx")
    # The fixed four-sheet template is imported and exported in its original order.
    with ZipFile(template) as demo, ZipFile(generated) as book, ZipFile(restored, "w") as out:
        for member in book.infolist():
            name = member.filename
            data = book.read(name)
            if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                data = restore_layout(demo.read(name), data)
            out.writestr(member, data)
    restored.replace(generated)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
