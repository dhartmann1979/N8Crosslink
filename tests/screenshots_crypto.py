#!/usr/bin/env python3
"""Screenshots für 🛡️ Verschlüsselung (1.34.0) aus dem laufenden Demo-Server (tests/demo_server.py).

  python3 tests/demo_server.py --port 8098 &
  python3 tests/screenshots_crypto.py [http://127.0.0.1:8098] [docs/screenshots]

„Jetzt verschlüsseln“ wird nicht gedrückt – das würde die Demo neu starten. Das Salz der Demo ist zufällig und gehört zu nichts.
"""
import sys
import time

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8098"
OUT = sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots"

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1, locale="de-DE")
    page = ctx.new_page()
    page.on("dialog", lambda d: d.accept())
    page.goto(BASE)
    time.sleep(1.5)
    page.evaluate("""fetch('/api/login', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-N8': '1'},
                     body: JSON.stringify({username: 'demo', password: 'demo12345'})})""")
    time.sleep(0.8)
    page.goto(BASE)
    time.sleep(2.5)
    page.evaluate("document.querySelectorAll('.n8-crash-ov').forEach(e => e.remove())")
    page.screenshot(path=f"{OUT}/banner-datenbank.png", clip={"x": 0, "y": 0, "width": 1440, "height": 360})
    page.evaluate("S.adminSec='crypto'; showTab('admin')")
    time.sleep(2.5)
    page.evaluate("document.querySelectorAll('.n8-crash-ov').forEach(e => e.remove())")
    page.screenshot(path=f"{OUT}/admin-verschluesselung.png", full_page=True)
    page.click("[data-dbc-start]")
    time.sleep(0.5)
    page.screenshot(path=f"{OUT}/admin-verschluesselung-start.png", full_page=False)
    page.click("[data-dbc-next]")
    time.sleep(1)
    page.screenshot(path=f"{OUT}/admin-verschluesselung-salz.png", full_page=False)
    page.click("[data-dbc-next]")
    time.sleep(1.5)
    page.evaluate("(() => { const c = document.querySelector('#dbcWritten'); c.checked = true; c.dispatchEvent(new Event('change')); })()")
    page.screenshot(path=f"{OUT}/admin-verschluesselung-aufschreiben.png", full_page=False)
    salt = page.evaluate("DBC.salt")
    page.click("[data-dbc-next]")
    time.sleep(0.5)
    page.type("#dbcAgain", salt.lower().replace("-", " "))
    time.sleep(0.3)
    page.screenshot(path=f"{OUT}/admin-verschluesselung-abtippen.png", full_page=False)
    page.click("[data-dbc-next]")
    time.sleep(0.5)
    page.screenshot(path=f"{OUT}/admin-verschluesselung-bereit.png", full_page=False)
    m = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, locale="de-DE")
    mp = m.new_page()
    mp.goto(BASE)
    mp.evaluate("""fetch('/api/login', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-N8': '1'},
                   body: JSON.stringify({username: 'demo', password: 'demo12345'})})""")
    time.sleep(0.8)
    mp.goto(BASE)
    time.sleep(2)
    mp.evaluate("document.querySelectorAll('.n8-crash-ov').forEach(e => e.remove()); S.adminSec='crypto'; showTab('admin')")
    time.sleep(2.5)
    mp.evaluate("document.querySelector('#adminBody').scrollIntoView()")
    time.sleep(0.5)
    mp.screenshot(path=f"{OUT}/admin-verschluesselung-mobil.png", full_page=False)
    b.close()
print("fertig")


# ---------------------------------------------------------------- Bilder für die Anleitung (docs/anleitung/img/<sprache>/dbcrypt.webp)
def anleitung(lang: str) -> None:
    """Admin → System → 🛡️ Verschlüsselung mit den gelben Markierungen ① (Menü) und ② (Assistent) – wie die anderen Bilder."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 860}, device_scale_factor=1, locale="de-DE" if lang == "de" else "en-GB")
        pg = ctx.new_page()
        pg.goto(BASE)
        pg.evaluate("""fetch('/api/login', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-N8': '1'},
                       body: JSON.stringify({username: 'demo', password: 'demo12345'})})""")
        time.sleep(0.8)
        pg.goto(BASE)
        time.sleep(1.5)
        pg.evaluate(f"N8Kit.setLang('{lang}')")
        pg.evaluate("document.querySelectorAll('.n8-crash-ov, #pwBanner, #legalBanner, #dbcBanner, .n8-ticker').forEach(e => e.remove()); "
                    "S.adminSec='crypto'; showTab('admin')")
        time.sleep(2.5)
        pg.evaluate("document.querySelectorAll('.n8-crash-ov, #pwBanner, #legalBanner, #dbcBanner').forEach(e => e.remove())")
        time.sleep(0.3)
        menu = pg.locator("#adminNav .n8-tree-i.on").first.bounding_box()
        body = pg.locator("#adminBody .dbc-grid").bounding_box()
        shot = pg.screenshot()
        b.close()
    import io
    im = Image.open(io.BytesIO(shot)).convert("RGB")
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    for n, bb in ((1, menu), (2, body)):
        if not bb:
            continue
        x0, y0, x1, y1 = bb["x"] - 6, bb["y"] - 6, bb["x"] + bb["width"] + 6, bb["y"] + bb["height"] + 6
        d.rounded_rectangle((x0, y0, x1, y1), radius=12, outline=(255, 214, 10), width=4)
        cx, cy = x0 + 2, y0 + 2
        d.ellipse((cx - 17, cy - 17, cx + 17, cy + 17), fill=(255, 214, 10), outline=(20, 20, 20), width=2)
        d.text((cx, cy), str(n), fill=(20, 20, 20), font=font, anchor="mm")
    # Rahmen wie die übrigen Bilder: abgerundet, mit Schatten auf hellem Grund
    w, h = im.size
    pad = 24
    canvas = Image.new("RGB", (w + 2 * pad, h + 2 * pad), (255, 255, 255))
    shadow = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(shadow).rounded_rectangle((pad, pad + 4, pad + w, pad + h + 4), radius=26, fill=110)
    canvas.paste((200, 200, 210), (0, 0), shadow.filter(ImageFilter.GaussianBlur(10)))
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=26, fill=255)
    canvas.paste(im, (pad, pad), mask)
    canvas.save(f"docs/anleitung/img/{lang}/dbcrypt.webp", quality=88)


if "--anleitung" in sys.argv or len(sys.argv) <= 3:
    for _l in ("de", "en"):
        anleitung(_l)
    print("Anleitung fertig")
