"""Read the visible text of a PDF and find where on the page a value is printed."""
import re
import threading
from contextlib import contextmanager
from io import BytesIO

import pdfplumber
import pypdfium2

from ..formats import clean_text

MAX_PAGES = 20
MAX_PAGE_BYTES = 300_000  # drawing commands of one page; a full page of text needs about 15,000
MAX_TEXT = 100_000  # characters; 20 full pages
MAX_SIDE = 2000  # points; A4 is 842 points high, A2 is 1684
MIN_SIZE = 5.5  # points; smaller text cannot be read on paper
MIN_CONTRAST = 40  # difference in brightness (0 to 255) between a word and what is around it
SCALE = 2  # pixels per point when looking at the page

_one_at_a_time = threading.Lock()  # pdfium is not thread-safe, and big PDFs should not add up


class PdfError(Exception):
    pass


@contextmanager
def _open(data):
    """The opened PDF, for one thread at a time. Cheap checks first, so that a nasty file cannot block the server.

    It is closed in here on purpose. Otherwise Python closes it at some later moment, and if
    another thread is using pdfium just then, the whole app crashes.
    """
    if not data.startswith(b"%PDF-"):
        raise PdfError("This file is not a PDF.")
    with _one_at_a_time:
        try:
            pdf = pypdfium2.PdfDocument(data)
        except pypdfium2.PdfiumError as exc:
            raise PdfError("This PDF is damaged or password-protected and cannot be read.") from exc
        try:
            if len(pdf) > MAX_PAGES:
                raise PdfError(f"This PDF has more than {MAX_PAGES} pages.")
            yield pdf
        finally:
            pdf.close()


def _hidden_words(page, words, image):
    """Find words a person cannot see, whatever the trick: each word must differ from its surroundings.

    The page is drawn as the person sees it. White text, transparent text and text under a
    box all leave an area of one brightness where the text layer claims to have a word.
    """
    x0, y0, x1, y1 = page.bbox
    hidden = []
    for i, w in enumerate(words):
        if not any(c.isalnum() for c in w["text"]):
            continue  # a lone sign such as € carries no value, and some fonts give it no width
        small = w["bottom"] - w["top"] < MIN_SIZE or (len(w["text"]) > 2 and (w["x1"] - w["x0"]) / len(w["text"]) < 1)
        outside = w["x1"] <= x0 or w["x0"] >= x1 or w["bottom"] <= y0 or w["top"] >= y1
        seen = False
        if not (small or outside):
            box = [int((v - o) * SCALE) for v, o in ((w["x0"], x0), (w["top"], y0), (w["x1"], x0), (w["bottom"], y0))]
            area = image.crop((max(box[0], 0), max(box[1], 0), min(box[2] + 1, image.width), min(box[3] + 1, image.height)))
            dark, light = area.getextrema() if area.width and area.height else (0, 0)
            seen = light - dark >= MIN_CONTRAST
        if not seen:
            hidden.append(i)
    return hidden


def _overlaps(words):
    """Two different words printed in the same place: one of them covers the other."""
    found, rows = [], sorted(words, key=lambda w: w["top"])
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if b["top"] >= a["bottom"]:
                break
            wide = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
            high = min(a["bottom"], b["bottom"]) - max(a["top"], b["top"])
            if wide > 0 and wide * high > .5 * min((w["x1"] - w["x0"]) * (w["bottom"] - w["top"]) for w in (a, b)):
                if a["text"] != b["text"]:
                    found.append(f"{a['text']} / {b['text']}")
    return found


def read_pdf(data: bytes) -> tuple[str, list[dict]]:
    """Return the visible text and, per page, its size, words with positions, and any hidden text."""
    with _open(data) as pdf:
        for page in pdf:
            if max(page.get_size()) > MAX_SIDE:
                raise PdfError("This PDF has very large pages. Please ask for a PDF in A4.")
        try:
            with pdfplumber.open(BytesIO(data)) as plumber:
                texts, pages = [], []
                for number, page in enumerate(plumber.pages):
                    if sum(len(stream.get_data()) for stream in page.page_obj.contents) > MAX_PAGE_BYTES:
                        raise PdfError("A page of this PDF contains far more text than a normal order.")
                    words = page.extract_words(extra_attrs=["size"])
                    image = pdf[number].render(scale=SCALE).to_pil().convert("L")
                    hidden = _hidden_words(page, words, image)
                    boxes = [(words[i]["x0"], words[i]["top"], words[i]["x1"], words[i]["bottom"]) for i in hidden]

                    def visible(obj, boxes=boxes):
                        if obj["object_type"] != "char" or not boxes:
                            return True
                        x, y = (obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2
                        return not any(a <= x <= c and b <= y <= d for a, b, c, d in boxes)
                    shown = [w for i, w in enumerate(words) if i not in set(hidden)]
                    # a sign without a known letter, such as a thin space in some fonts, arrives as a control character
                    texts.append(clean_text(page.filter(visible).extract_text()))
                    pages.append({
                        "w": float(page.width), "h": float(page.height),
                        "hidden": " ".join([words[i]["text"] for i in hidden] + _overlaps(shown)),
                        "extras": bool(page.annots),
                        "words": [(clean_text(w["text"]), w["x0"], w["top"], w["x1"], w["bottom"]) for w in shown]})
        except PdfError:
            raise
        except Exception as exc:
            raise PdfError("This PDF is damaged and cannot be read.") from exc
    text = "\n".join(texts).strip()
    if len(text) > MAX_TEXT:
        raise PdfError("This PDF contains far more text than a normal order.")
    if len(text) < 40:
        raise PdfError("This PDF contains no readable text. It is probably a scan. "
                       "Ask the client for the original PDF, or enter the project by hand.")
    return text, pages


def page_image(data: bytes, number: int) -> bytes:
    with _open(data) as pdf:
        if not 1 <= number <= len(pdf):
            raise PdfError("No such page.")
        page = pdf[number - 1]
        out = BytesIO()
        page.render(scale=1100 / max(page.get_size())).to_pil().convert("RGB").save(out, "PNG")
        return out.getvalue()


def _bare(token):
    return re.sub(r"^\W+|\W+$", "", token).casefold()


def locate(pages, value) -> dict | None:
    """Find a value among the words of the page. Positions are percentages of the page size."""
    wanted = [t for t in (_bare(x) for x in str(value).split()) if t]
    if not wanted:
        return None
    for number, page in enumerate(pages, 1):
        words = [w for w in page["words"] if _bare(w[0])]
        bare = [_bare(w[0]) for w in words]
        for i in range(len(bare) - len(wanted) + 1):
            if bare[i:i + len(wanted)] == wanted:
                hit = words[i:i + len(wanted)]
                x0, top = min(w[1] for w in hit), min(w[2] for w in hit)
                x1, bottom = max(w[3] for w in hit), max(w[4] for w in hit)
                return {"page": number, "x": round(100 * x0 / page["w"], 2), "y": round(100 * top / page["h"], 2),
                        "w": round(100 * (x1 - x0) / page["w"], 2), "h": round(100 * (bottom - top) / page["h"], 2)}
    return None
