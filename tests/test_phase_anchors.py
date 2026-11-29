"""Public regression cases for the extracted production placement helper."""

import unittest

from astraprep_showcase.phase_anchors import lesson_plan_phase_anchors


class PhaseAnchorTests(unittest.TestCase):
    def setUp(self):
        self.flow = {"phases": [
            {"phase_id": "p1", "name": "情境导入", "minutes": 5},
            {"phase_id": "p2", "name": "翻折找对应", "minutes": 15},
            {"phase_id": "p3", "name": "交流", "minutes": 10},
        ]}

    def test_canonical_and_legacy_heading_formats(self):
        markdown = "\n".join([
            "# 教案", "## 四、教学过程", "### 情境导入（5分钟）", "普通文字",
            "~~~markdown", "### 环节二：翻折找对应（15分钟）", "~~~",
            "### 环节2：翻折找对应（15分钟）", "### 三、交流 10 分钟",
            "## 作业", "### 情境导入",
        ])
        self.assertEqual(lesson_plan_phase_anchors(markdown, self.flow), {"p1": 2, "p2": 7, "p3": 8})

    def test_backtick_fence_does_not_create_anchor(self):
        markdown = "```markdown\n### 环节1：情境导入\n```\n### 环节1：情境导入"
        self.assertEqual(lesson_plan_phase_anchors(markdown, self.flow), {"p1": 3})

    def test_plain_text_is_not_a_heading(self):
        self.assertEqual(lesson_plan_phase_anchors("环节1：情境导入", self.flow), {})

    def test_unscoped_generic_heading_does_not_match(self):
        self.assertEqual(lesson_plan_phase_anchors("### 情境导入", self.flow), {})

    def test_wrong_duration_is_rejected(self):
        self.assertEqual(lesson_plan_phase_anchors("### 环节1：情境导入（8分钟）", self.flow), {})

    def test_unknown_name_is_rejected(self):
        self.assertEqual(lesson_plan_phase_anchors("### 环节1：其他内容", self.flow), {})

    def test_duplicate_heading_is_ambiguous(self):
        self.assertEqual(lesson_plan_phase_anchors("### 环节1：情境导入\n### 环节1：情境导入", self.flow), {})

    def test_out_of_order_phases_are_rejected(self):
        self.assertEqual(lesson_plan_phase_anchors("### 环节2：翻折找对应\n### 环节1：情境导入", self.flow), {})

    def test_same_name_requires_phase_disambiguation(self):
        flow = {"phases": [{"phase_id": "p1", "name": "核对"}, {"phase_id": "p2", "name": "核对"}]}
        self.assertEqual(lesson_plan_phase_anchors("## 教学过程\n### 核对\n### 环节2：核对", flow), {"p2": 2})

    def test_duplicate_ids_are_rejected(self):
        flow = {"phases": [{"phase_id": "p1", "name": "导入"}, {"phase_id": "p1", "name": "核对"}]}
        self.assertEqual(lesson_plan_phase_anchors("### 环节1：导入", flow), {})

    def test_invalid_input_is_empty(self):
        for markdown, flow in [(None, self.flow), ("", None), ("", {"phases": [None]})]:
            with self.subTest(markdown=markdown, flow=flow):
                self.assertEqual(lesson_plan_phase_anchors(markdown, flow), {})


if __name__ == "__main__":
    unittest.main()
