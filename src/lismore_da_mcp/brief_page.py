"""Draws the one-page brief from `brief.sheet()`. ROADMAP.md A5.

One A4 page, always. The text is set at the largest size that fits; if the smallest
is still too long, the "if there is time" list is shortened and says by how many.
Whatever height is left goes to the space for writing answers, because that is what
the page is for.
"""

import fitz  # PyMuPDF

PAGE = fitz.paper_rect("a4")
MARGIN = 40
WIDTH = PAGE.width - 2 * MARGIN
BOTTOM = PAGE.height - 34

# Points. Below 9 a printed page is hard to read across a counter.
SIZES = (10.5, 10, 9.5, 9)
LEADING = 1.25
# Room to write one answer: enough for a line of handwriting, and no more than three.
ANSWER_MIN, ANSWER_MAX, ANSWER_LINE = 21, 63, 21

INK, GREY, RULE = (0.1, 0.1, 0.1), (0.36, 0.36, 0.36), (0.6, 0.6, 0.6)


class DoesNotFit(ValueError):
    """The text will not go on one page at a readable size."""


class _Layout:
    """Text and lines placed down a page. Placing draws nothing, so sizes can be tried."""

    def __init__(self, size: float, answer: float):
        self.size, self.answer = size, answer
        self.regular, self.bold = fitz.Font("helv"), fitz.Font("hebo")
        self.y = MARGIN - 8.0
        self.widths: dict = {}
        self.texts: list = []
        self.lines: list = []

    def _width(self, text: str, font, size: float) -> float:
        # Measured once a word: a page is tried at several sizes, and measuring
        # every growing line made that slow.
        key = (font.name, text)
        if key not in self.widths:
            self.widths[key] = font.text_length(text, 1)
        return self.widths[key] * size

    def wrap(self, text: str, font, size: float, width: float) -> list[str]:
        lines: list[str] = []
        line, used, space = "", 0.0, self._width(" ", font, size)
        for word in text.split():
            # A single word wider than the line is broken, not run off the page.
            while self._width(word, font, size) > width:
                keep = len(word) - 1
                while self._width(word[:keep], font, size) > width:
                    keep -= 1
                if line:
                    lines.append(line)
                    line, used = "", 0.0
                lines.append(word[:keep])
                word = word[keep:]
            wide = self._width(word, font, size)
            if line and used + space + wide > width:
                lines.append(line)
                line, used = word, wide
            else:
                used += (space if line else 0) + wide
                line = f"{line} {word}".strip()
        return [*lines, line] if line else lines

    def text(self, text: str, *, bold=False, size=None, color=INK, indent=0.0, width=None) -> float:
        """Place wrapped text at the cursor and return the height it took."""
        size = size or self.size
        font = self.bold if bold else self.regular
        start = self.y
        for line in self.wrap(text, font, size, width or WIDTH - indent):
            self.y += size * LEADING
            self.texts.append((MARGIN + indent, self.y - size * 0.25, line, font, size, color))
        return self.y - start

    def row(self, label: str, value: str, share: float):
        """A bold label, in its share of the width, with its text beside it."""
        top = self.y
        left = WIDTH * share
        self.text(label, bold=True, width=left - 8)
        after_label, self.y = self.y, top
        self.text(value, indent=left)
        self.y = max(self.y, after_label) + 1

    def heading(self, text: str):
        self.y += self.size * 0.75
        self.text(text, bold=True, size=self.size + 1.5)
        self.rule(self.y + 1.5)
        self.y += 4

    def rule(self, y: float, x0: float = 0.0, x1: float = WIDTH):
        self.lines.append((MARGIN + x0, y, MARGIN + x1, y))

    def answer_space(self, indent: float):
        lines = max(1, int(self.answer // ANSWER_LINE))
        for n in range(1, lines + 1):
            self.rule(self.y + self.answer * n / lines, indent)
        self.y += self.answer + 3

    def draw(self, page):
        for x0, y0, x1, y1 in self.lines:
            page.draw_line((x0, y0), (x1, y1), color=RULE, width=0.5)
        for color in (INK, GREY):
            writer = fitz.TextWriter(page.rect, color=color)
            for x, y, line, font, size, wanted in self.texts:
                if wanted == color:
                    writer.append((x, y), line, font=font, fontsize=size)
            writer.write_text(page)


def _place(sheet: dict, size: float, answer: float, also_shown: int) -> _Layout:
    out = _Layout(size, answer)
    out.text(sheet["title"], bold=True, size=size + 7)
    out.text(sheet["where"], color=GREY)
    out.y += 5
    for label, value in sheet["proposal"]:
        out.row(label, value, 0.12)

    out.heading("Ask in this order")
    if sheet["ask_first"]:
        out.text(f"First: {sheet['ask_first']}", bold=True)
        out.answer_space(0)
    for n, question in enumerate(sheet["questions"], start=1):
        out.text(f"{n}.", bold=True)
        out.y -= size * LEADING
        out.text(question["ask"], bold=True, indent=16)
        out.text(f"At stake: {question['cost']}", color=GREY, indent=16)
        out.answer_space(16)

    if sheet["also"]:
        out.heading("If there is time")
        for ask in sheet["also"][:also_shown]:
            out.text("•")
            out.y -= size * LEADING
            out.text(ask, indent=16)
        left_out = len(sheet["also"]) - also_shown
        if left_out:
            out.text(f"{left_out} more in the full brief.", color=GREY, indent=16)

    out.heading("What it may cost")
    for label, value in sheet["charges_known"]:
        out.row(label, value, 0.27)
    out.heading("Not known until you ask")
    for label, value in sheet["charges_unknown"]:
        out.row(label, value, 0.27)

    out.y += size * 0.75
    out.text("Planner's name ______________________________    Date ________________")
    out.y += size * 0.5
    for line in sheet["foot"]:
        out.text(line, color=GREY, size=8)
    return out


def _fit(sheet: dict) -> _Layout:
    """The largest text that fits, with the spare height shared among the answers."""
    everything = len(sheet["also"])
    tries = [(size, everything) for size in SIZES]
    tries += [(SIZES[-1], shown) for shown in range(everything - 1, -1, -1)]
    for size, shown in tries:
        placed = _place(sheet, size, ANSWER_MIN, shown)
        spare = BOTTOM - placed.y
        if spare >= 0:
            answers = len(sheet["questions"]) + bool(sheet["ask_first"])
            space = ANSWER_MIN + min(spare / max(answers, 1), ANSWER_MAX - ANSWER_MIN)
            return _place(sheet, size, space, shown)
    raise DoesNotFit


def render(sheet: dict) -> bytes:
    """The page as a PDF."""
    placed = _fit(sheet)
    with fitz.open() as doc:
        placed.draw(doc.new_page(width=PAGE.width, height=PAGE.height))
        doc.set_metadata({"title": sheet["title"], "author": "Lismore DA assistant (independent tool)"})
        # A fallback font for one unusual character is megabytes whole.
        doc.subset_fonts()
        return doc.tobytes(garbage=4, deflate=True)
