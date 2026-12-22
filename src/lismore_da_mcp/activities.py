"""What a business does, read off the applicant's words. The one place that decides.

Five modules each kept their own list and most matched inside words, so a pizza
shop was not a food business and a barber was a licensed one. Ask here instead of
adding another list; `tests/test_activities.py` fails on one. ROADMAP.md R2.
"""

import re
import unicodedata
from functools import cache

from lismore_da_mcp.data.activities import (
    ACTIVITY_WORDS,
    ALSO_CALLED,
    NOT_A_PLAIN_SHOP,
    NOT_WHAT_IT_SOUNDS_LIKE,
    PLAIN_SHOP,
    SAME_KIND,
)


@cache
def _pattern(words: tuple[str, ...]) -> re.Pattern:
    def one(word: str) -> str:
        if word.endswith("*"):
            return re.escape(word[:-1]) + r"\w*"
        if word.endswith("y"):
            return re.escape(word[:-1]) + "(?:y|ies)"
        return re.escape(word) + "(?:s|es)?"

    longest_first = sorted(words, key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(one(w) for w in longest_first) + r")\b")


def _plain(text: str) -> str:
    """Lower case, no accents, single spaces: 'Café ' is 'cafe'."""
    folded = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return " ".join(folded.lower().split())


def does(activity: str, *descriptions: str) -> bool:
    """Whether any of these descriptions says the business does this.

    `activity` is a key of `ACTIVITY_WORDS`. A misspelt one raises, rather than
    answering no for every business.
    """
    text = _plain(" / ".join(d for d in descriptions if d))
    if activity != "trade_waste":
        # A nail bar is not a bar, and is a salon.
        text = _pattern(NOT_WHAT_IT_SOUNDS_LIKE).sub(" ", text)
    return bool(_pattern(ACTIVITY_WORDS[activity]).search(text))


def also_called(description: str) -> set[str]:
    """Kinds this may be under a wider name Council uses. For `precedents.py` only."""
    text = _plain(description)
    return {kind for kind, words in ALSO_CALLED.items() if _pattern(words).search(text)}


def kinds(description: str) -> dict[str, str]:
    """The kinds of business a description names, each with the word that said so.

    Empty for one this does not know, which is not the same as "no business".
    """
    text = _plain(description)
    without = _pattern(NOT_WHAT_IT_SOUNDS_LIKE).sub(" ", text)
    found = {}
    for kind, words in SAME_KIND.items():
        # "Nail bar" is taken out so that it is not a bar. It is still a beauty salon.
        hit = _pattern(words).search(text if kind == "beauty salon" else without)
        if hit:
            found[kind] = hit.group(0)
    if not found and not _pattern(NOT_A_PLAIN_SHOP).search(text):
        hit = _pattern(PLAIN_SHOP).search(text)
        if hit:
            found["shop"] = hit.group(0)
    return found
