"""What a business does, read off the applicant's words. The one place that decides.

Five modules each kept their own list and most matched inside words, so a pizza
shop was not a food business and a barber was a licensed one. Ask here instead of
adding another list; `tests/test_activities.py` fails on one. ROADMAP.md R2.
"""

import re
import unicodedata
from functools import cache

from lismore_da_mcp.data.activities import ACTIVITY_WORDS, NOT_WHAT_IT_SOUNDS_LIKE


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
