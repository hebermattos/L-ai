"""Markdown section chunks with intact paragraphs and ordinary code examples."""
from __future__ import annotations

import re

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 160
MAX_CHUNK_SIZE = 4000


def chunks(text: str) -> list[str]:
    result: list[str] = []
    headings: list[tuple[int, str]] = []
    blocks: list[str] = []
    paragraph: list[str] = []
    fence: str | None = None

    def prefix() -> str:
        return "\n".join(value for _, value in headings)

    def flush_section() -> None:
        if paragraph:
            blocks.append("\n".join(paragraph).strip())
            paragraph.clear()
        if not blocks:
            return
        header = prefix()
        current: list[str] = []

        def emit() -> None:
            if current:
                result.append("\n\n".join(part for part in [header, *current] if part))

        for block in blocks:
            # Long blocks split at line boundaries. A single oversized line is
            # the only case requiring a character split, always bounded.
            pieces = _split_large_block(block, max(256, MAX_CHUNK_SIZE - len(header) - 4))
            for piece in pieces:
                size = len(header) + sum(len(part) + 2 for part in current) + len(piece)
                if current and size > CHUNK_SIZE:
                    previous = current[-1]
                    emit()
                    # Whole short paragraphs supply overlap; never copy a
                    # partial code block or carry content between sections.
                    current = ([previous] if len(previous) <= CHUNK_OVERLAP
                               and len(header) + len(previous) + len(piece) + 4 <= MAX_CHUNK_SIZE else [])
                current.append(piece)
        emit()
        blocks.clear()

    for line in text.strip().splitlines():
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            if fence is None:
                if paragraph:
                    blocks.append("\n".join(paragraph).strip())
                    paragraph.clear()
                fence = marker.group(1)
                paragraph.append(line)
            else:
                paragraph.append(line)
                if (marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence)
                        and not line[marker.end():].strip()):
                    blocks.append("\n".join(paragraph))
                    paragraph.clear()
                    fence = None
            continue
        if fence is not None:
            paragraph.append(line)
            continue
        heading = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if heading:
            flush_section()
            level = len(heading.group(1))
            headings = [(depth, value) for depth, value in headings if depth < level]
            # Bound heading context even for malformed input.
            headings.append((level, line[:300]))
        elif not line.strip():
            if paragraph:
                blocks.append("\n".join(paragraph).strip())
                paragraph.clear()
        else:
            paragraph.append(line)
    flush_section()
    return result


def _split_large_block(block: str, maximum: int) -> list[str]:
    if len(block) <= maximum:
        return [block]
    lines = block.splitlines()
    opener = lines[0] if re.match(r"^\s{0,3}(`{3,}|~{3,})", lines[0]) else ""
    marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", opener)
    closer = marker.group(1)[0] * min(len(marker.group(1)), 8) if marker else ""
    if opener:
        original_closer = marker.group(1) if marker else ""
        opener = closer + (opener[marker.end():].strip()[:80] if marker else "")
        lines = lines[1:]
        if (lines and lines[-1].strip().startswith(original_closer)
                and set(lines[-1].strip()) == {original_closer[0]}):
            lines = lines[:-1]
    allowance = maximum - len(opener) - len(closer) - 2
    parts: list[str] = []
    current = ""
    for line in lines:
        while len(line) > allowance:
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:allowance])
            line = line[allowance:]
        if current and len(current) + len(line) + 1 > allowance:
            parts.append(current)
            current = ""
        current = current + "\n" + line if current else line
    if current:
        parts.append(current)
    return [f"{opener}\n{part}\n{closer}" if opener else part for part in parts]
