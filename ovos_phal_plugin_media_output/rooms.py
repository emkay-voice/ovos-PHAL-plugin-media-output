"""Rooms as said: "stuen" is the room "Stue", "køkkenet" is "Køkken".

A room said may carry an ending its name has not (Danish's definite form,
Basque's "in"), so a name that starts the word said, with at most a few
letters more, is that room.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Optional

#: an ending a spoken room may have that its name has not
MAX_ENDING = 4


def norm(text: str) -> str:
    """Lower case, no punctuation, single spaces (accents kept: "køkken")."""
    text = unicodedata.normalize("NFC", str(text or "")).casefold()
    text = re.sub(r"[^\w' ]+", " ", text)
    return " ".join(text.split())


def fits(spoken: str, name: str) -> bool:
    """A spoken room is a room's name, maybe with an ending (stuen = stue)."""
    spoken, name = norm(spoken), norm(name)
    if not name or not spoken:
        return False
    if spoken == name:
        return True
    return (len(name) >= 3 and spoken.startswith(name)
            and len(spoken) - len(name) <= MAX_ENDING and " " not in spoken[len(name):])


def find(spoken: str, rooms: Iterable[str]) -> Optional[str]:
    """The room said, as it is named, or None. The same name first, then the
    longest that fits ("stuen" is "Stue", not "St")."""
    rooms = [r for r in rooms if norm(r)]
    for r in rooms:
        if norm(r) == norm(spoken):
            return r
    found = [r for r in rooms if fits(spoken, r)]
    return max(found, key=lambda r: len(norm(r))) if found else None
