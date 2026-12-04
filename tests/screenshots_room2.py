#!/usr/bin/env python3
"""Screenshots für 🚪 Raum 2 (1.38.0) aus dem laufenden Demo-Server mit Raum 2 und FRN-Parrot.

  python3 tests/demo_server.py --port 8098 --room2 &
  python3 tests/screenshots_room2.py [http://127.0.0.1:8098] [docs/screenshots]

Bilder: Dashboard mit beiden Räumen (der Parrot spielt gerade zurück), Admin-Menü mit Raum 1 / Raum 2, Überblick Raum 2,
FRN-Raum 2, DMR-Talkgroup 2, Routing, dazu die Bilder der Anleitung (frn, dmr, room2) in allen neun Sprachen.
Die Demo hat keine echten Zugangsdaten – E-Mail-Adressen und Server sind Beispiele.
"""
import io
import os
import sys
import time

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "http://127.0.0.1:8098"
OUT = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "docs/screenshots"
EXE = os.environ.get("N8X_CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
LOGIN = """fetch('/api/login', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-N8': '1'},
           body: JSON.stringify({username: 'demo', password: 'demo12345'})})"""
CLEAN = "document.querySelectorAll('.n8-crash-ov, #pwBanner, #legalBanner, #dbcBanner, #updateBanner, #restartBanner').forEach(e => e.remove())"


def launch(p):  # noqa: ANN001, ANN201
    """Chromium von Playwright – oder ein vorhandenes (N8X_CHROMIUM, /opt/pw-browsers/chromium, google-chrome)."""
    for exe in (EXE, "/usr/bin/google-chrome"):
        if exe and os.path.exists(exe):
            return p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
    return p.chromium.launch()


def login(page, lang: str = "de") -> None:  # noqa: ANN001
    page.goto(BASE)
    time.sleep(1.2)
    page.evaluate(LOGIN)
    time.sleep(0.8)
    page.goto(BASE)
    time.sleep(2.0)
    if lang != "de":
        page.evaluate(f"N8Kit.setLang('{lang}')")
        time.sleep(0.6)
    page.evaluate(CLEAN)


def admin(page, sec: str, open_groups=()) -> None:  # noqa: ANN001
    page.evaluate(f"S.adminSec='{sec}'; showTab('admin')")
    time.sleep(2.0)
    for g in open_groups:   # weitere Gruppen im Menübaum aufklappen (Raum 1 und Raum 2 nebeneinander zeigen)
        page.evaluate(f"(() => {{ const e = document.querySelector('#adminNav .n8-tree-g[data-g=\"{g}\"]'); if (e && !e.classList.contains('open')) e.querySelector('.n8-tree-gh').click(); }})()")
    time.sleep(0.4)
    page.evaluate(CLEAN)


def wait_room2_live(page, timeout: float = 40) -> None:  # noqa: ANN001
    """Warten, bis der Parrot (FRN 2 → DMR 2) gerade spricht – dann zeigt das Dashboard Raum 2 auf Sendung."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if page.evaluate("(() => { const s = S.state && S.state.active; return !!s && s.source === 'frn2' && (Date.now()/1000 - s.since) > 1.2; })()"):
            return
        time.sleep(0.15)


def shots() -> None:
    with sync_playwright() as p:
        b = launch(p)
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1, locale="de-DE")
        page = ctx.new_page()
        page.on("dialog", lambda d: d.accept())
        login(page)
        wait_room2_live(page)
        page.evaluate(CLEAN)
        page.screenshot(path=f"{OUT}/dashboard-raum2.png", clip={"x": 0, "y": 0, "width": 1440, "height": 1000})
        page.evaluate("document.querySelector('[data-section=room2]').scrollIntoView({block: 'start'})")
        time.sleep(0.4)
        page.screenshot(path=f"{OUT}/dashboard-raum2-stationen.png", clip={"x": 0, "y": 0, "width": 1440, "height": 520})
        page.evaluate("window.scrollTo(0, 0)")
        admin(page, "room2", open_groups=("raum1",))
        page.screenshot(path=f"{OUT}/admin-raum2-ueberblick.png", full_page=True)
        admin(page, "frn2")
        time.sleep(1.5)
        page.screenshot(path=f"{OUT}/admin-raum2-frn.png", full_page=True)
        admin(page, "dmr2")
        page.screenshot(path=f"{OUT}/admin-raum2-dmr.png", full_page=True)
        admin(page, "routes")
        page.screenshot(path=f"{OUT}/admin-routing.png", full_page=True)
        page.evaluate("showTab('nets')")
        time.sleep(1.5)
        page.evaluate(CLEAN)
        page.screenshot(path=f"{OUT}/netze-raum2.png", full_page=True)
        # Handy
        m = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, locale="de-DE")
        mp = m.new_page()
        login(mp)
        admin(mp, "room2")
        mp.evaluate("document.querySelector('#adminBody').scrollIntoView()")
        time.sleep(0.4)
        mp.screenshot(path=f"{OUT}/admin-raum2-mobil.png", full_page=False)
        b.close()
    print("Screenshots fertig")


# ---------------------------------------------------------------- Bilder für die Anleitung (docs/anleitung/img/<sprache>/*.webp)
def frame(shot: bytes, boxes: list, dest: str) -> None:
    """Gelbe Markierungen ① ② wie bei den übrigen Bildern, abgerundeter Rahmen mit Schatten."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    im = Image.open(io.BytesIO(shot)).convert("RGB")
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    for n, bb in enumerate(boxes, 1):
        if not bb:
            continue
        x0, y0, x1, y1 = bb["x"] - 6, bb["y"] - 6, bb["x"] + bb["width"] + 6, bb["y"] + bb["height"] + 6
        y1 = min(y1, im.size[1] - 3)
        d.rounded_rectangle((x0, y0, x1, y1), radius=12, outline=(255, 214, 10), width=4)
        cx, cy = x0 + 2, y0 + 2
        d.ellipse((cx - 17, cy - 17, cx + 17, cy + 17), fill=(255, 214, 10), outline=(20, 20, 20), width=2)
        d.text((cx, cy), str(n), fill=(20, 20, 20), font=font, anchor="mm")
    w, h = im.size
    pad = 24
    canvas = Image.new("RGB", (w + 2 * pad, h + 2 * pad), (255, 255, 255))
    shadow = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(shadow).rounded_rectangle((pad, pad + 4, pad + w, pad + h + 4), radius=26, fill=110)
    canvas.paste((200, 200, 210), (0, 0), shadow.filter(ImageFilter.GaussianBlur(10)))
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=26, fill=255)
    canvas.paste(im, (pad, pad), mask)
    canvas.save(dest, quality=88)


def anleitung(lang: str) -> None:
    with sync_playwright() as p:
        b = launch(p)
        loc = {"de": "de-DE", "en": "en-GB", "fr": "fr-FR", "fr-BE": "fr-BE", "hu": "hu-HU", "sv": "sv-SE", "nl": "nl-NL", "it": "it-IT", "es": "es-ES"}[lang]
        ctx = b.new_context(viewport={"width": 1440, "height": 860}, device_scale_factor=1, locale=loc)
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        login(pg, lang)
        for sec, name, body in (("frn", "frn", "#adminBody .form"), ("dmr", "dmr", "#adminBody .form"), ("room2", "room2", "#adminBody .r2-flow")):
            admin(pg, sec, open_groups=("raum2",) if sec != "room2" else ("raum1",))
            if sec == "frn":
                time.sleep(1.2)
            pg.evaluate("window.scrollTo(0, 0)")
            menu = pg.locator("#adminNav .n8-tree-i.on").first.bounding_box()
            bb = pg.locator(body).first.bounding_box()
            frame(pg.screenshot(), [menu, bb], f"docs/anleitung/img/{lang}/{name}.webp")
        b.close()


if __name__ == "__main__":
    if "--nur-anleitung" not in sys.argv:
        shots()
    if "--ohne-anleitung" not in sys.argv:
        for _l in ("de", "en", "fr", "fr-BE", "hu", "sv", "nl", "it", "es"):
            anleitung(_l)
        print("Anleitung fertig")
