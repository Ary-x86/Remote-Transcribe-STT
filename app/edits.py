"""Carry a hand edit of the transcript text back onto its timed segments.

The Text view shows the segments joined together (with "Name:" prefixes when
speakers are labelled). When someone corrects that text, the timestamps,
subtitles and speaker turns should show the correction too, so each edited
word is mapped back to the segment the original word came from.
"""

from __future__ import annotations

from difflib import SequenceMatcher

from .engines.base import Segment

# Label tokens ("Speaker", "1:") belong to no segment.
_LABEL = -1


def _tokens(segments: list[Segment]) -> tuple[list[str], list[int]]:
    """The words of formats.to_text(segments), each with the index of the
    segment it came from, or _LABEL for a speaker prefix."""
    words: list[str] = []
    owners: list[int] = []
    labelled = any(s.speaker for s in segments)
    current: object = object()
    for index, segment in enumerate(segments):
        if labelled and segment.speaker != current:
            current = segment.speaker
            label = f"{segment.speaker or 'Unknown'}:".split()
            words += label
            owners += [_LABEL] * len(label)
        for word in segment.text.split():
            words.append(word)
            owners.append(index)
    return words, owners


def _nearest_owner(owners: list[int], position: int) -> int | None:
    """Segment of the closest real word before position, else after it."""
    for i in range(min(position, len(owners)) - 1, -1, -1):
        if owners[i] != _LABEL:
            return owners[i]
    for i in range(position, len(owners)):
        if owners[i] != _LABEL:
            return owners[i]
    return None


def realign(segments: list[Segment], edited: str) -> list[Segment]:
    """Segments carrying the edited words, timings unchanged.

    Unchanged words stay in their segment; replaced words take the place of
    the ones they replace; inserted words join the segment before them.
    A segment whose words were all deleted is dropped, and word-level
    timings are cleared wherever the text changed, since they no longer
    line up.
    """
    old_words, owners = _tokens(segments)
    new_words = edited.split()
    if not old_words:
        return segments

    assigned: list[list[str]] = [[] for _ in segments]
    matcher = SequenceMatcher(None, old_words, new_words, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "delete":
            continue
        if op == "equal":
            for k in range(i2 - i1):
                if owners[i1 + k] != _LABEL:
                    assigned[owners[i1 + k]].append(new_words[j1 + k])
            continue
        replaced = [owners[i] for i in range(i1, i2) if owners[i] != _LABEL]
        if op == "replace" and not replaced:
            continue  # only a speaker label was retyped; segments have no label text
        count = j2 - j1
        for k in range(count):
            if replaced:
                # Spread the new words over the old words they replace.
                owner = replaced[min(len(replaced) - 1, k * len(replaced) // count)]
            else:
                owner = _nearest_owner(owners, i1)
            if owner is not None:
                assigned[owner].append(new_words[j1 + k])

    result: list[Segment] = []
    for segment, words in zip(segments, assigned):
        text = " ".join(words)
        if not text:
            continue
        changed = text != " ".join(segment.text.split())
        result.append(
            Segment(
                start=segment.start,
                end=segment.end,
                text=text if changed else segment.text,
                speaker=segment.speaker,
                words=[] if changed else segment.words,
            )
        )
    return result
