"""Inspect public Office deliverables without opening Office or fetching links.

This showcase tool packages the artifact assertions used in project acceptance.
It reads ZIP/XML in memory and never extracts files or follows external links.
"""

import argparse
import hashlib
import json
import posixpath
import re
import zipfile
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET


REL = "http://schemas.openxmlformats.org/package/2006/relationships"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
MAX_ENTRIES = 10000
MAX_UNCOMPRESSED_BYTES = 64 * 1024 * 1024


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def _owner(rels_name):
    if rels_name == "_rels/.rels":
        return ""
    folder, name = rels_name.rsplit("/_rels/", 1)
    return folder + "/" + name.removesuffix(".rels")


def _target(owner, target):
    target = unquote(target.split("#", 1)[0])
    resolved = posixpath.normpath(
        target.lstrip("/") if target.startswith("/")
        else posixpath.join(posixpath.dirname(owner), target)
    )
    if resolved == ".." or resolved.startswith("../") or "\\" in resolved:
        raise ValueError("Relationship escapes the package")
    return resolved


class OfficePackage:
    """Read-only OOXML package with checked internal relationships."""

    def __init__(self, path):
        self.path = Path(path)
        self.zip = zipfile.ZipFile(self.path)
        try:
            entries = self.zip.infolist()
            names = [item.filename for item in entries]
            if len(names) != len(set(names)):
                raise ValueError("Duplicate package entries")
            if len(entries) > MAX_ENTRIES or sum(i.file_size for i in entries) > MAX_UNCOMPRESSED_BYTES:
                raise ValueError("Package exceeds the showcase inspection limit")
            self.names = set(names)
            self.relations = {}
            self.external = []
            self.relationship_count = 0
            for name in sorted(self.names):
                if not name.endswith(".rels"):
                    continue
                owner = _owner(name)
                mapping = self.relations.setdefault(owner, {})
                for relation in self.xml(name).findall(f"{{{REL}}}Relationship"):
                    rid, target = relation.get("Id"), relation.get("Target")
                    if not rid or not target or rid in mapping:
                        raise ValueError("Invalid relationship identity")
                    self.relationship_count += 1
                    if relation.get("TargetMode") == "External":
                        self.external.append(target)
                        mapping[rid] = None
                        continue
                    resolved = _target(owner, target)
                    if resolved not in self.names:
                        raise ValueError(f"Missing relationship target: {resolved}")
                    mapping[rid] = resolved
        except Exception:
            self.zip.close()
            raise

    def xml(self, part):
        return ET.fromstring(self.zip.read(part))

    def close(self):
        self.zip.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def images(self, part, element):
        metadata = next((node for node in element.iter()
                         if node.tag.rsplit("}", 1)[-1] in {"docPr", "cNvPr"}
                         and node.get("descr")), None)
        result = []
        for blip in element.iter(f"{{{A}}}blip"):
            rid = blip.get(f"{{{R}}}embed")
            image_part = self.relations.get(part, {}).get(rid)
            if not image_part:
                raise ValueError("Picture has no internal embedded image relationship")
            data = self.zip.read(image_part)
            result.append({
                "part": image_part, "sha256": sha256(data), "bytes": len(data),
                "alt": metadata.get("descr", "") if metadata is not None else "",
            })
        return result


def _native_text(element, namespace):
    return "".join(node.text or "" for node in element.iter(f"{{{namespace}}}t"))


def _word(package):
    part = "word/document.xml"
    root = package.xml(part)
    paragraphs = root.findall(f".//{{{W}}}p")
    images, text, previous = [], [], ""
    for index, paragraph in enumerate(paragraphs):
        for drawing in paragraph.iter(f"{{{W}}}drawing"):
            for image in package.images(part, drawing):
                images.append({**image, "paragraph_index": index, "preceding_paragraph": previous})
        content = _native_text(paragraph, W)
        if content:
            text.append(content)
            previous = content
    return {"paragraph_count": len(paragraphs), "native_text": "\n".join(text), "images": images}


def _slides(package):
    main = "ppt/presentation.xml"
    ids = package.xml(main).findall(f".//{{{P}}}sldId")
    result = []
    for number, slide_id in enumerate(ids, 1):
        part = package.relations.get(main, {}).get(slide_id.get(f"{{{R}}}id"))
        if not part:
            raise ValueError("Slide is missing its presentation relationship")
        root = package.xml(part)
        images = []
        for picture in root.iter(f"{{{P}}}pic"):
            images.extend(package.images(part, picture))
        note_parts = [target for target in package.relations.get(part, {}).values()
                      if target and target.startswith("ppt/notesSlides/") and target.endswith(".xml")]
        notes = "\n".join(
            _native_text(paragraph, A) for note in note_parts
            for paragraph in package.xml(note).iter(f"{{{A}}}p")
        )
        result.append({"slide_number": number, "native_text": _native_text(root, A),
                       "notes_text": notes, "images": images})
    return {"slide_count": len(result), "slides": result}


def audit_file(path):
    """Return hashes, native text, image placements and relationship checks.

    PDF files receive a byte-level hash record only. This tool does not render
    pages or judge teaching quality. DOCX locations are paragraph indices, not
    physical page numbers.
    """
    path = Path(path)
    result = {"file": path.name, "bytes": path.stat().st_size, "sha256": sha256(path.read_bytes())}
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return {**result, "format": "pdf", "inspection": "file_hash_only"}
    if suffix not in {".docx", ".pptx"}:
        raise ValueError("Supported files: DOCX, PPTX, PDF")
    with OfficePackage(path) as package:
        details = _word(package) if suffix == ".docx" else _slides(package)
        text = details.get("native_text", "") + "\n" + "\n".join(
            slide["native_text"] + "\n" + slide["notes_text"] for slide in details.get("slides", [])
        )
        urls = re.findall(r'https?://[^\s<>"“”]+?(?=https?://|\s|$|[<>"“”])', text)
        return {
            **result, "format": suffix[1:], "internal_relationships_valid": True,
            "relationship_count": package.relationship_count,
            "external_links": sorted(set(package.external)), **details,
            "source_urls": sorted(set(urls + package.external)),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    content = json.dumps({"artifacts": [audit_file(path) for path in args.files]}, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(content, encoding="utf-8")
    else:
        print(content, end="")


if __name__ == "__main__":
    main()
