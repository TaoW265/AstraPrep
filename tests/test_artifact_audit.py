"""Inspect the actual public Word and PPT deliverables, plus negative cases."""

import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from astraprep_showcase.artifact_audit import OfficePackage, audit_file


ROOT = Path(__file__).resolve().parents[1]
IMAGE_SHA = "4975a59f450b5183256b0fcdf7c40990b90f4a397edcb40f4eef511b05bb7cc9"
SOURCE = "https://commons.wikimedia.org/wiki/File:Warrentrussbridge.jpg"


class ArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.word = audit_file(ROOT / "examples/lesson-design.docx")
        cls.deck = audit_file(ROOT / "examples/classroom-slides.pptx")

    def test_word_image_immediately_follows_correct_phase_heading(self):
        self.assertEqual(len(self.word["images"]), 1)
        image = self.word["images"][0]
        self.assertEqual(image["preceding_paragraph"], "环节1：情境导入与概念建构（10分钟）")
        self.assertIn("三角形桁架", image["alt"])

    def test_both_formats_embed_identical_original_photo_bytes(self):
        self.assertEqual(self.word["images"][0]["sha256"], IMAGE_SHA)
        self.assertEqual(self.deck["slides"][0]["images"][0]["sha256"], IMAGE_SHA)

    def test_ppt_image_is_on_first_slide_only(self):
        self.assertEqual(self.deck["slide_count"], 4)
        self.assertEqual([len(s["images"]) for s in self.deck["slides"]], [1, 0, 0, 0])

    def test_native_editable_text_and_observation_task_are_retained(self):
        self.assertIn("在桁架桥照片上圈出三角形，记录边角。", self.word["native_text"])
        self.assertIn("在桁架桥照片上独立圈出三角形结构", self.deck["slides"][0]["native_text"])
        self.assertTrue(all(slide["native_text"] for slide in self.deck["slides"]))

    def test_attribution_license_and_source_links_survive(self):
        for record, text in [(self.word, self.word["native_text"]),
                             (self.deck, self.deck["slides"][0]["native_text"])]:
            with self.subTest(format=record["format"]):
                self.assertIn("Bsstu", text)
                self.assertIn("Public domain", text)
                self.assertIn(SOURCE, record["source_urls"])
                self.assertTrue(record["internal_relationships_valid"])

    def test_pdfs_receive_hash_records_without_page_claims(self):
        for name in ["lesson-design.pdf", "classroom-slides.pdf"]:
            with self.subTest(name=name):
                record = audit_file(ROOT / "examples" / name)
                self.assertEqual(record["inspection"], "file_hash_only")
                self.assertEqual(len(record["sha256"]), 64)

    def test_missing_image_relationship_target_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "missing.docx"
            with zipfile.ZipFile(ROOT / "examples/lesson-design.docx") as source, zipfile.ZipFile(target, "w") as dest:
                for item in source.infolist():
                    if item.filename != "word/media/image1.jpg":
                        dest.writestr(item, source.read(item.filename))
            with self.assertRaisesRegex(ValueError, "Missing relationship target"):
                audit_file(target)

    def test_relationship_cannot_escape_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "escape.docx"
            with zipfile.ZipFile(target, "w") as dest:
                dest.writestr("word/_rels/document.xml.rels", '''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="image" Target="../../outside.png"/></Relationships>''')
            with self.assertRaisesRegex(ValueError, "escapes the package"):
                OfficePackage(target)

    def test_broken_xml_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "broken.docx"
            with zipfile.ZipFile(target, "w") as dest:
                dest.writestr("_rels/.rels", "<not-closed>")
            with self.assertRaises(ET.ParseError):
                audit_file(target)


if __name__ == "__main__":
    unittest.main()
