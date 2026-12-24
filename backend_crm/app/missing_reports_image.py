"""Hisobot topshirmaganlar ro'yxati — bo'limlar bo'yicha guruhlangan rasm(lar).
Telegram guruhiga albom sifatida yuboriladi; ro'yxat uzun bo'lsa bir necha sahifaga bo'linadi.
Sarlavha va muddat faqat birinchi rasmda, keyingilarida ro'yxat davom etadi."""
from io import BytesIO
from typing import List, Tuple

from PIL import Image, ImageDraw

from .correction_image import _font, _one_line

W = 1080
PAD = 48
MAX_BODY = 1230      # birinchi sahifadagi ro'yxat balandligi — telefonda o'qiladigan bo'lsin
HEADER_H = 300
TOP_PAD = 36         # sarlavhasiz (2-, 3-...) sahifalar tepasi
FOOTER_H = 96
DEPT_H = 68
ROW_H = 74
GAP = 22             # bo'limlar orasi
MAX_PAGES = 10       # Telegram albomi chegarasi

BG = (241, 246, 252)
NAVY = (10, 22, 41)
WHITE = (255, 255, 255)
GRAY = (125, 133, 146)
LINE = (236, 241, 247)
BLUE = (63, 140, 255)
RED = (232, 62, 62)
RED_BG = (255, 236, 236)
GREEN = (0, 196, 140)

Group = Tuple[str, List[Tuple[str, str]]]     # (bo'lim, [(F.I.Sh., lavozim), ...])
Block = Tuple[str, int, List[Tuple[int, str, str]]]   # (bo'lim, jami soni, [(t/r, ism, lavozim)])


def _paginate(groups: List[Group], max_body: int) -> List[List[Block]]:
    """Bo'lim sahifaga sig'masa — davomi keyingi sahifada (sarlavhasi takrorlanadi)."""
    pages: List[List[Block]] = [[]]
    left, n = max_body, 0
    for name, people in groups:
        rows = []
        for full_name, position in people:
            n += 1
            rows.append((n, full_name, position))
        while rows:
            fit = (left - DEPT_H - GAP) // ROW_H
            if fit < min(2, len(rows)) and pages[-1]:
                pages.append([])
                left = max_body + HEADER_H - TOP_PAD   # sarlavha o'rni ham ro'yxatga
                continue
            take = max(1, min(fit, len(rows)))
            pages[-1].append((name, len(people), rows[:take]))
            left -= DEPT_H + GAP + take * ROW_H
            rows = rows[take:]
    return pages


def _draw_header(d: ImageDraw.ImageDraw, period: str, submitted: int, total: int, missing: int) -> None:
    d.rectangle([0, 0, W, HEADER_H - 30], fill=NAVY)
    d.rectangle([0, 0, W, 8], fill=RED)
    d.text((PAD, 62), "TMSITI  •  OYLIK HISOBOT", font=_font(22, "SemiBold"), fill=(140, 160, 190), anchor="lm")
    d.text((PAD, 116), "Hisobot topshirmaganlar", font=_font(50, "Bold"), fill=WHITE, anchor="lm")
    d.text((PAD, 172), period, font=_font(28, "Medium"), fill=(190, 205, 225), anchor="lm")
    d.rounded_rectangle([W - PAD - 170, 48, W - PAD, 188], radius=24, fill=RED)
    d.text((W - PAD - 85, 104), str(missing), font=_font(64, "Bold"), fill=WHITE, anchor="mm")
    d.text((W - PAD - 85, 160), "xodim", font=_font(22, "SemiBold"), fill=WHITE, anchor="mm")
    # Topshirish ulushi
    y, x1 = 226, W - PAD
    label = f"{submitted} / {total} topshirgan"
    lf = _font(22, "SemiBold")
    bar_x1 = x1 - d.textlength(label, font=lf) - 24
    d.rounded_rectangle([PAD, y - 7, bar_x1, y + 7], radius=7, fill=(40, 56, 84))
    fill_w = (bar_x1 - PAD) * submitted / total if total else 0
    if fill_w >= 14:
        d.rounded_rectangle([PAD, y - 7, PAD + fill_w, y + 7], radius=7, fill=GREEN)
    d.text((x1, y), label, font=lf, fill=WHITE, anchor="rm")


def _draw_page(blocks: List[Block], page: int, pages: int, period: str,
               submitted: int, total: int, missing: int, deadline: str) -> bytes:
    body = sum(DEPT_H + GAP + len(rows) * ROW_H for _, _, rows in blocks)
    first = page == 1
    top = HEADER_H if first else TOP_PAD
    im = Image.new("RGB", (W, top + body + FOOTER_H), BG)
    d = ImageDraw.Draw(im)
    if first:
        _draw_header(d, period, submitted, total, missing)

    # Bo'limlar
    y = top
    for name, count, rows in blocks:
        h = DEPT_H + len(rows) * ROW_H
        d.rounded_rectangle([PAD - 16, y, W - PAD + 16, y + h], radius=22, fill=WHITE)
        d.rounded_rectangle([PAD + 6, y + 20, PAD + 13, y + DEPT_H - 16], radius=3, fill=BLUE)
        chip, cf = f"{count} ta", _font(21, "Bold")
        cw = d.textlength(chip, font=cf) + 32
        d.rounded_rectangle([W - PAD - cw, y + 16, W - PAD, y + 54], radius=19, fill=RED_BG)
        d.text((W - PAD - cw / 2, y + 35), chip, font=cf, fill=RED, anchor="mm")
        f, txt = _one_line(d, name, W - 2 * PAD - cw - 60, 27, "Bold", 21)
        d.text((PAD + 28, y + 36), txt, font=f, fill=NAVY, anchor="lm")
        ry = y + DEPT_H
        for n, full_name, position in rows:
            d.line([PAD + 6, ry, W - PAD, ry], fill=LINE, width=2)
            cy = ry + ROW_H / 2
            d.text((PAD + 42, cy), str(n), font=_font(23, "SemiBold"), fill=GRAY, anchor="mm")
            f, txt = _one_line(d, full_name, W - 2 * PAD - 100, 31, "SemiBold", 22)
            d.text((PAD + 82, cy - 14), txt, font=f, fill=NAVY, anchor="lm")
            f, txt = _one_line(d, position or "—", W - 2 * PAD - 100, 22, "Regular", 19)
            d.text((PAD + 82, cy + 19), txt, font=f, fill=GRAY, anchor="lm")
            ry += ROW_H
        y += h + GAP

    # Pastki qism
    cy = y + (FOOTER_H - GAP) / 2 + 4
    if first:
        d.text((PAD, cy), deadline, font=_font(24, "SemiBold"), fill=RED, anchor="lm")
    if pages > 1:
        d.text((W - PAD, cy), f"{page} / {pages}", font=_font(22, "SemiBold"), fill=GRAY, anchor="rm")

    buf = BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def build_missing_reports_images(groups: List[Group], period: str, submitted: int, total: int,
                                 deadline: str) -> List[bytes]:
    missing = sum(len(p) for _, p in groups)
    max_body = MAX_BODY
    pages = _paginate(groups, max_body)
    while len(pages) > MAX_PAGES:     # hech kim ro'yxatdan tushib qolmasin
        max_body += 200
        pages = _paginate(groups, max_body)
    return [_draw_page(b, i, len(pages), period, submitted, total, missing, deadline)
            for i, b in enumerate(pages, 1)]
