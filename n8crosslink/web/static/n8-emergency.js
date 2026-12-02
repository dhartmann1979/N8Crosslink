/*
 * N8 Notzugang 1.0.0 – Anzeige im Adminbereich der N8-Systeme (HBlink4-FreeRadioID, N8 Crosslink, N8 Hotspot, N8 Gateway).
 * Die gleiche Datei liegt in jedem Repository; in einem ändern, in die anderen kopieren. Server-Seite: n8_emergency.py.
 *
 *   N8Emergency.view(el, { req, toast })   Admin → Zugang → 🆘 Notzugang
 *                                          req(method, url, body) → JSON (der eigene fetch der Seite mit seinem CSRF-Kopf)
 *                                          GET /api/admin/emergency · POST /api/admin/emergency {accept: bool}
 *   N8Emergency.NAV_ITEM                   { id: 'emergency', label: '🆘 Notzugang' }
 *
 * Festgelegt wird der Notzugang nur im N8-Portal (adn-frn-server: 🔐 Admin → 🆘 Notzugang); hier sieht man den Stand und kann
 * ihn für dieses System ablehnen.
 */
(function () {
    'use strict';
    if (window.N8Emergency) return;
    const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const when = t => t ? new Date(t * 1000).toLocaleString(window.N8Kit && N8Kit.locale ? N8Kit.locale() : 'de-DE') : '–';
    const KIND = { login: '🔓 Anmeldung', locked: '⛔ Gesperrt (5 falsche Passwörter)', revoked: '🗑️ Widerrufen' };

    async function view(el, o) {
        const toast = (m, bad) => { if (o.toast) o.toast(m, bad); else if (bad) alert(m); };
        let d;
        try { d = await o.req('GET', '/api/admin/emergency'); }
        catch (e) { el.innerHTML = `<div class="n8-card"><h3>🆘 Notzugang</h3><div class="n8-help">⚠️ ${esc(e.message || e)}</div></div>`; return; }
        const st = !d.rev ? `<div class="n8em-st">⏳ Noch kein Notzugang vom Portal bekommen. Er kommt mit dem Portal-Feed – dafür muss
                <b>📰 Live-Daten für die Portal-Seite</b> mit Sync-Schlüssel eingeschaltet und dieses System im Portal als Widget eingetragen sein.</div>`
            : !d.active ? `<div class="n8em-st">🗑️ Der Notzugang wurde im Portal widerrufen (${esc(when(d.received))}).</div>`
            : !d.accept ? `<div class="n8em-st n8em-off">🚫 Ein Notzugang ist da (<b>${esc(d.user)}</b>), wird auf diesem System aber <b>abgelehnt</b>.</div>`
            : `<div class="n8em-st n8em-on">🆘 Notzugang aktiv: Konto <b>${esc(d.user)}</b>${d.by ? ' · festgelegt von ' + esc(d.by) : ''} · ${esc(when(d.set_at))}
                · angekommen ${esc(when(d.received))}</div>`;
        el.innerHTML = `<div class="n8em">
          <div class="n8-card"><h3>🆘 Notzugang vom Portal</h3>
            <p class="n8-help">Ein Admin-Zugang für den Notfall – wenn die eigenen Konten dieses Systems kaputt, vergessen oder gesperrt sind.
              Festgelegt wird er im <b>N8-Portal</b> (🔐 Admin → 🆘 Notzugang). Das Portal schickt nur den <b>Hash</b> des Passworts, verschlüsselt
              und signiert mit dem Sync-Schlüssel. Beim ersten Gebrauch legt er hier ein Admin-Konto mit seinem Namen an; der Widerruf im Portal löscht es wieder.
              Jede Anmeldung damit steht im Protokoll und geht als Sicherheits-Mail an die Admins des Portals. 5 falsche Passwörter sperren ihn 15 Minuten.</p>
            ${st}
            ${d.locked_until ? `<div class="n8em-st n8em-off">⛔ Gerade gesperrt bis ${esc(when(d.locked_until))}.</div>` : ''}
            <label class="n8em-acc"><input type="checkbox" data-a="accept" ${d.accept ? 'checked' : ''}> Notzugang vom Portal auf diesem System annehmen (Standard)</label>
          </div>
          <div class="n8-card"><h3>📜 Letzte Ereignisse</h3>
            ${(d.events || []).length ? `<table class="n8em-tbl"><tr><th>Zeit</th><th>Ereignis</th><th>Konto</th><th>Adresse</th></tr>
              ${d.events.map(e => `<tr><td>${esc(when(e.ts))}</td><td>${KIND[e.kind] || esc(e.kind)}</td><td>${esc(e.user)}</td><td>${esc(e.ip)}</td></tr>`).join('')}</table>`
            : '<p class="n8-help">Noch keine.</p>'}
          </div></div>`;
        el.querySelector('[data-a="accept"]').onchange = async ev => {
            const on = ev.target.checked;
            if (!on && !confirm('Notzugang auf diesem System ablehnen? Ein Konto, das er hier angelegt hat, wird gelöscht.')) { ev.target.checked = true; return; }
            try { await o.req('POST', '/api/admin/emergency', { accept: on }); toast(on ? 'Notzugang wird angenommen' : 'Notzugang abgelehnt'); }
            catch (e) { toast(e.message || String(e), true); }
            view(el, o);
        };
    }

    const css = `.n8em>.n8-card+.n8-card{margin-top:14px}
.n8em-st{margin:10px 0;padding:10px 12px;border-radius:12px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.12)}
.n8em-on{border-color:rgba(245,180,60,.55);background:rgba(245,180,60,.10)}.n8em-off{border-color:rgba(240,90,90,.5);background:rgba(240,90,90,.10)}
.n8em-acc{display:flex;gap:8px;align-items:center;margin-top:6px}.n8em-tbl{width:100%;border-collapse:collapse;font-size:13px}
.n8em-tbl th,.n8em-tbl td{text-align:left;padding:6px 8px;border-bottom:1px solid rgba(255,255,255,.08)}`;
    const s = document.createElement('style'); s.textContent = css; (document.head || document.documentElement).appendChild(s);
    window.N8Emergency = { view, NAV_ITEM: { id: 'emergency', label: '🆘 Notzugang' }, VERSION: '1.0.0' };
})();
