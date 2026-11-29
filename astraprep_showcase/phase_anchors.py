"""Locate approved lesson-plan phases in the Markdown used by Word export."""

import re
import unicodedata


_SECTION_NAMES = {"教学过程", "教学流程", "课堂教学过程", "课堂流程", "课堂环节", "教学环节", "教学活动"}
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})(.*)$")
_NUMBER = r"[0-9]+|[一二三四五六七八九十]+"
_PHASE_PREFIX = re.compile(rf"^环节\s*({_NUMBER})\s*[:、.\-]\s*")
_LIST_PREFIX = re.compile(rf"^(?:第\s*)?({_NUMBER})\s*[、.：:]\s*")
_DURATION = re.compile(r"(?:\(\s*|\s+)(\d+)\s*分钟\s*\)?$")
_CHINESE_NUMBERS = "一二三四五六七八九"


def _ordinal(token):
    if token.isdecimal():
        return int(token)
    if token in _CHINESE_NUMBERS and len(token) == 1:
        return _CHINESE_NUMBERS.index(token) + 1
    if token == "十":
        return 10
    if "十" in token:
        first, last = token.split("十", 1)
        if len(first) <= 1 and len(last) <= 1 and (not first or first in _CHINESE_NUMBERS) and (not last or last in _CHINESE_NUMBERS):
            return 10 * (_CHINESE_NUMBERS.index(first) + 1 if first else 1) + (
                _CHINESE_NUMBERS.index(last) + 1 if last else 0
            )
    return None


def _text(value):
    return unicodedata.normalize("NFKC", value).strip() if isinstance(value, str) else ""


def _name(value):
    return re.sub(r"\s+", "", _text(value)).casefold()


def lesson_plan_phase_anchors(markdown, flow):
    """Return phase ID -> zero-based Markdown heading line when placement is unambiguous."""
    if not isinstance(markdown, str) or not isinstance(flow, dict):
        return {}
    phases = flow.get("phases")
    if not isinstance(phases, list) or any(not isinstance(phase, dict) for phase in phases):
        return {}
    ids = [phase.get("phase_id") for phase in phases]
    if any(not isinstance(phase_id, str) or not phase_id for phase_id in ids) or len(set(ids)) != len(ids):
        return {}

    matches = {phase_id: [] for phase_id in ids}
    section = None
    fence = None
    for line_no, line in enumerate(markdown.splitlines()):
        marker = _FENCE.match(line)
        if marker:
            token, tail = marker.groups()
            if not fence:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence) and not tail.strip():
                fence = None
            continue
        if fence or not (heading := _HEADING.match(line)):
            continue
        hashes, label = heading.groups()
        depth, label = len(hashes), _text(label)
        if _name(_LIST_PREFIX.sub("", label)) in _SECTION_NAMES:
            section = depth
            continue
        if section is not None and depth <= section:
            section = None

        prefix = _PHASE_PREFIX.match(label)
        if not prefix:
            if section is None:
                continue
            prefix = _LIST_PREFIX.match(label)
        index = _ordinal(prefix[1]) if prefix else None
        if prefix:
            label = label[prefix.end():]
            if index is None:
                continue
        duration = _DURATION.search(label)
        if duration:
            label = label[:duration.start()]
        label = _name(label)
        if not label:
            continue
        candidates = [
            phase_id for position, (phase_id, phase) in enumerate(zip(ids, phases), 1)
            if (index is None or index == position) and label == _name(phase.get("name"))
            and (not duration or not isinstance(phase.get("minutes"), int)
                 or int(duration[1]) == phase["minutes"])
        ]
        if len(candidates) == 1:
            matches[candidates[0]].append(line_no)

    located = {phase_id: positions[0] for phase_id, positions in matches.items() if len(positions) == 1}
    lines = list(located.values())
    return located if lines == sorted(lines) else {}
