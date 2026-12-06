#!/usr/bin/env python3
"""Screenshots zum Rust-Vocoder (1.40.0) aus dem laufenden Demo-Server mit echtem N8schicht-Vocoder.

  python3 tests/demo_server.py --port 8098 &          # findet lib/n8vocoder-worker und lib/libn8vocoder.so
  python3 tests/screenshots_vocoder.py [http://127.0.0.1:8098] [docs/screenshots]

Bilder: Admin → Vocoder (Zustand mit „Rust-Worker“), Klang-Einstellungen, Encoder-Regler (neue Grundwerte), Probehören,
Netze → Vocoder-Karte (Version und Programm). Die Demo hat keine echten Zugangsdaten.
"""
import os
import sys
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from screenshots_room2 import BASE, OUT, launch, login, admin  # noqa: E402


def main() -> int:
    with sync_playwright() as p:
        b = launch(p)
        page = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2, locale="de-DE")
        page.add_init_script("try { localStorage.setItem(\"n8_lang\", \"de\") } catch (e) {}")
        login(page)
        admin(page, "vocoder")
        page.screenshot(path=f"{OUT}/admin-vocoder.png", full_page=True)
        page.click("#vocTuneBtn")
        time.sleep(1.2)
        page.screenshot(path=f"{OUT}/admin-vocoder-klang.png", full_page=False)
        # Encoder-Regler (neu in 1.40.0: Glättung nächster Rahmen, Stimmhaft/stimmlos beruhigen)
        page.evaluate("""(() => { const l = [...document.querySelectorAll('label, b, div, span')].find(e => e.children.length === 0
                         && e.textContent.trim().startsWith('Tiefen-Filter vor dem Kodieren')); if (l) l.scrollIntoView({block: 'start'}); })()""")
        time.sleep(0.6)
        page.screenshot(path=f"{OUT}/admin-vocoder-encoder.png", full_page=False)
        page.click("#vpRun")
        try:   # Probehören braucht espeak-ng für den Testsatz
            page.wait_for_selector("#vpResult audio", timeout=30000)
            time.sleep(0.8)
            page.eval_on_selector("#vpResult", "el => el.scrollIntoView({block: 'end'})")
            time.sleep(0.5)
            page.screenshot(path=f"{OUT}/admin-vocoder-probehoeren.png", full_page=False)
        except Exception as e:  # noqa: BLE001
            print("Probehören übersprungen:", page.inner_text("#vpResult")[:200] or e)
        page.click("#vpClose")
        time.sleep(0.5)
        page.evaluate("showTab('nets')")
        time.sleep(2.0)
        # die Karten werden laufend neu gezeichnet: Lage einmal bestimmen, dann als Ausschnitt aufnehmen
        page.evaluate("[...document.querySelectorAll('h2.section-header')].find(h => h.textContent.includes('Vocoder (AMBE+2)')).scrollIntoView({block: 'center'})")
        time.sleep(0.5)
        box = page.evaluate("""(() => { const h = [...document.querySelectorAll('h2.section-header')].find(h => h.textContent.includes('Vocoder (AMBE+2)'));
                                        const r = h.parentElement.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height}; })()""")
        page.screenshot(path=f"{OUT}/netze-vocoder-rust.png", clip=box)
        b.close()
    print("Screenshots geschrieben nach", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
