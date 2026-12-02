/* N8 Crosslink – 🛡️ Admin → System → Verschlüsselung (1.34.0)
 * Oben: Datenbank-Verschlüsselung (N8 DB-Crypt, SQLCipher) mit Assistent: Was passiert → Salz → Aufschreiben → Noch einmal
 * tippen → Verschlüsseln. Das Salz wird nie gespeichert; der Server behält nur den daraus abgeleiteten Schlüssel (data/.dbkey)
 * und verschlüsselt die Datenbank beim nächsten Start, bevor er sie öffnet. Darunter: jede Verbindung mit ihrem Schutz.
 * Dazu der Hinweisbalken für Admins, solange die Datenbank nicht verschlüsselt ist.
 * Nutzt die Helfer aus crosslink.js: $, esc, api, toast, kv, S, showTab, loadAdmin. */
'use strict';

const DBC = { st: null, links: [], step: 0, mode: 'gen', salt: '', fp: '', again: '', written: false };
const DBC_ALPHA = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const DBC_STEPS = ['Was passiert', 'Salz', 'Aufschreiben', 'Noch einmal tippen', 'Verschlüsseln'];
const DBC_ST = { ok: ['ok', '🔒 verschlüsselt'], warn: ['warn', '⚠️ unverschlüsselt'], proto: ['dim', '📜 Protokoll ohne Verschlüsselung'], local: ['ok', '🏠 nur auf diesem Rechner'], off: ['dim', '– nicht in Gebrauch'] };

function dbcNorm(s) {          // wie n8_dbcrypt.normalize auf dem Server
  s = String(s || '').normalize('NFC').trim();
  const g = s.replace(/[\s\-_]+/g, '').toUpperCase();
  if (g.length === 40 && [...g].every(c => DBC_ALPHA.includes(c))) return g.match(/.{5}/g).join('-');
  return s.replace(/\s+/g, ' ');
}
const dbcBytes = n => n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.round((n || 0) / 1024) + ' KB';
const dbcDate = ts => ts ? new Date(ts * 1000).toLocaleString(N8Kit.locale()) : '–';
const dbcSuper = () => S.me?.role === 'superadmin';

/* ---------- Hinweisbalken (Admins), solange die Datenbank unverschlüsselt ist ---------- */
async function checkDbcrypt() {
  const bar = $('#dbcBanner'); if (!bar) return;
  if (!S.me?.user) { bar.hidden = true; return; }
  let d; try { d = await api('/api/admin/dbcrypt'); } catch (e) { return; }
  DBC.st = d;
  bar.innerHTML = `🔐 <span class="grow"><b>Die Datenbank ist noch nicht verschlüsselt.</b> Seit 1.34.0 lässt sie sich mit SQLCipher (AES-256) verschlüsseln –
    ein Assistent führt Schritt für Schritt, mit einem Salz, das nur du kennst.${d.available ? '' : ' <span style="color:var(--text-dim)">(SQLCipher wird zuerst installiert – ein Klick im Assistenten.)</span>'}
    ${dbcSuper() ? '' : ' <span style="color:var(--text-dim)">Einschalten kann nur ein Superadmin.</span>'}</span>
    ${dbcSuper() ? '<button class="btn" data-dbc-open>🧭 Assistent starten</button>' : ''}<button class="btn secondary" data-dbc-later>Später (7 Tage)</button>`;
  bar.hidden = !d.banner;
  const r = d.result;          // gerade fertig geworden: einmal melden
  if (r && r.time) {
    let seen = ''; try { seen = localStorage.getItem('n8x-dbc-seen') || ''; } catch (e) { /* privat */ }
    if (String(r.time) !== seen) {
      try { localStorage.setItem('n8x-dbc-seen', String(r.time)); } catch (e) { /* privat */ }
      toast(r.ok ? `🔐 Datenbank verschlüsselt – Fingerabdruck ${r.fingerprint}` : `⚠️ Verschlüsselung fehlgeschlagen: ${r.error}`);
    }
  }
}
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-dbc-open],[data-dbc-later]'); if (!b) return;
  if (b.dataset.dbcOpen !== undefined) { S.adminSec = 'crypto'; DBC.step = 0; showTab('admin'); return; }
  try { await api('/api/admin/dbcrypt/later', { method: 'POST' }); $('#dbcBanner').hidden = true; toast('Hinweis für 7 Tage ausgeblendet'); }
  catch (err) { toast('⚠️ ' + err.message); }
});

/* ---------- die Seite ---------- */
async function renderCrypto() {
  const el = $('#adminBody'); el.classList.remove('card');
  el.innerHTML = '<div class="card"><p style="color:var(--text-dim)">lade …</p></div>';
  try { const d = await api('/api/admin/crypto'); DBC.st = d.db; DBC.links = d.links || []; }
  catch (e) { el.innerHTML = `<div class="card"><div class="err">⚠️ ${esc(e.message)}</div></div>`; return; }
  if (DBC.st.pending) return dbcProgress();
  dbcDraw();
}
function dbcDraw() {
  const el = $('#adminBody');
  if (DBC.step) { el.innerHTML = `<div class="card dbc-wiz">${dbcWizard()}</div>`; dbcBind(); return; }
  el.innerHTML = `<div class="dbc-grid"><div class="card">${dbcStatusTile(DBC.st)}</div><div class="card">${dbcInfoTile(DBC.st)}</div></div>
    <div class="card" style="margin-top:12px">${dbcLinksTile(DBC.links)}</div>`;
}
function dbcStatusTile(d) {
  const r = d.result;
  const state = d.encrypted
    ? `<div class="dbc-state ok"><div class="dbc-ico">🔐</div><div><b>Verschlüsselt</b><div class="dim">${esc(d.library || 'SQLCipher')} · AES-256 · HMAC-SHA512 je Seite</div></div></div>`
    : `<div class="dbc-state warn"><div class="dbc-ico">🔓</div><div><b>Nicht verschlüsselt</b><div class="dim">Wer eine Kopie der Datenbankdatei bekommt, kann sie lesen – samt FRN-, DMR- und Zello-Zugangsdaten.</div></div></div>`;
  return `<h2 class="section-header">🔐 Datenbank-Verschlüsselung</h2>
    <p class="dbc-sub">Die SQLite-Datenbank enthält alles: Einstellungen mit den Zugangsdaten für FRN, DMR und Zello, den Sync-Schlüssel fürs Portal,
      Benutzer, Last Heard und Statistik. Verschlüsselt ist eine Kopie der Datei ohne den Schlüssel nicht lesbar – Snapshots, Kopien, eine ausgebaute Karte.</p>
    ${state}
    ${kv([['Bibliothek', d.available ? esc(d.library) : '<span style="color:var(--red)">fehlt</span> – „SQLCipher jetzt installieren“ unten'],
          ...(d.encrypted ? [['Fingerabdruck', `<code>${esc(d.fingerprint || '?')}</code>`], ['Seit', `${esc(dbcDate(d.since))}${d.by ? ' · ' + esc(d.by) : ''}`],
            ['Salz', d.kind === 'own' ? 'eigene Phrase' : 'erzeugt'], ['Schlüsseldatei', `<code>${esc(d.key_path)}</code> (600)`]] : []),
          ['Datenbank', dbcBytes(d.db_size)]])}
    ${r && r.ok === false ? `<div class="banner warn" style="margin:8px 0">⚠️ <span class="grow">Letzter Versuch fehlgeschlagen (${esc(dbcDate(r.time))}): <b>${esc(r.error)}</b> – die Datenbank ist unverändert.</span></div>` : ''}
    ${!d.available ? `<div class="banner" style="margin:8px 0">🧩 <span class="grow">SQLCipher ist auf diesem Server noch nicht installiert. „Installieren“ führt „Korrigieren“ unter Berechtigungen &amp; sudo aus –
        auf einem Raspberry Pi wird SQLCipher dabei gebaut, das dauert einige Minuten. Kein Neustart nötig.</span></div>
      <div class="form-actions" style="justify-content:flex-start"><button class="btn" data-dbc-install>🔧 SQLCipher jetzt installieren</button></div><div id="dbcInst"></div>` : ''}
    ${!dbcSuper() ? '<p class="dbc-sub">👑 Einschalten oder ein neues Salz setzen kann nur ein Superadmin.</p>'
      : d.available ? `<div class="form-actions" style="justify-content:flex-start"><button class="btn" data-dbc-start>${d.encrypted ? '🔁 Neues Salz (neuer Schlüssel)' : '🧭 Assistent starten'}</button></div>` : ''}`;
}
function dbcInfoTile(d) {
  return `<h2 class="section-header">🧂 Salz und Schlüssel</h2>
    <p class="dbc-sub">Du wählst das Salz – erzeugt (empfohlen, 40 Zeichen) oder eine eigene Phrase. Daraus leitet der Server den 256-Bit-Schlüssel ab (scrypt)
      und bewahrt nur den Schlüssel neben der Datenbank auf, damit der Dienst von selbst startet.</p>
    <ul class="dbc-list">
      <li><b>Das Salz wird nirgends gespeichert.</b> Aufschreiben oder in den Passwortsafe – es ist dein Wiederherstellungsschlüssel.</li>
      <li>Schlüsseldatei verloren (z. B. nur die Datenbank auf einen neuen Rechner kopiert)? <code>${esc(d.recover || 'sudo /opt/n8crosslink/install.sh --db-key-recover')}</code> legt sie aus dem Salz neu an.</li>
      <li>Backups (.n8xbak) bleiben, wie sie sind: verschlüsselt mit dem Superadmin-Passwort und auf jedem Rechner wiederherstellbar – beim Einspielen wird die Datenbank mit dem Schlüssel dieses Rechners verschlüsselt.</li>
      <li>Schützt die Datei im Ruhezustand – nicht gegen root auf dem laufenden Rechner.</li>
    </ul>
    <div class="banner" style="margin:8px 0">🧩 <span class="grow">Derselbe Assistent steckt in allen N8schicht-Systemen (ADN-FRN-Server, HBlink4, Crosslink …). Du darfst überall dasselbe Salz nehmen – jedes System leitet daraus seinen eigenen Schlüssel ab.</span></div>`;
}
function dbcLinksTile(rows) {
  const n = rows.filter(r => r.status === 'warn').length;
  return `<h2 class="section-header">🔗 Verbindungen zu anderen N8-Systemen und Netzen <span class="grow"></span>${n ? `<span class="badge warn">${n} offen</span>` : '<span class="badge ok">alles verschlüsselt, was geht</span>'}</h2>
    <div class="tbl-wrap"><table class="tbl dbc-links"><thead><tr><th>Verbindung</th><th>Gegenstelle</th><th>Schutz</th><th>Zustand</th></tr></thead><tbody>
    ${rows.map(r => { const [cls, lab] = DBC_ST[r.status] || DBC_ST.off; return `<tr class="st-${esc(r.status)}"><td><b>${esc(r.name)}</b>${r.text ? `<div class="dim">${esc(r.text)}</div>` : ''}${r.fix ? `<div class="dbc-fix">➜ ${esc(r.fix)}</div>` : ''}</td>
      <td><code>${esc(r.peer || '–')}</code></td><td>${esc(r.transport)}</td><td><span class="badge ${cls}">${esc(lab)}</span></td></tr>`; }).join('')}
    </tbody></table></div>
    <p class="dbc-sub">📜 = das Protokoll der Gegenstelle kennt keine Verschlüsselung (FRN, HomeBrew/DMR, AMBEserver). Der Crosslink spricht es so, damit er mit jedem FRN- und DMR-Server
      funktioniert; verschlüsseln ließe es sich nur mit einem Tunnel bis zur Gegenstelle (z. B. WireGuard). Die Zugangsdaten dazu liegen verschlüsselt in der Datenbank.</p>`;
}

/* ---------- Assistent ---------- */
function dbcWizard() {
  const d = DBC.st;
  const steps = DBC_STEPS.map((t, i) => `<li class="${i + 1 < DBC.step ? 'done' : i + 1 === DBC.step ? 'cur' : ''}"><span class="n">${i + 1 < DBC.step ? '✓' : i + 1}</span><span>${esc(t)}</span></li>`).join('');
  return `<h2 class="section-header">🧭 ${d.encrypted ? 'Neues Salz für die Datenbank' : 'Datenbank verschlüsseln'} <span style="opacity:.7">– Schritt ${DBC.step}/5</span></h2>
    <ol class="dbc-steps">${steps}</ol><div class="dbc-body">${dbcStep()}</div>
    <div class="form-actions" style="justify-content:flex-start"><button class="btn secondary" data-dbc-back>${DBC.step === 1 ? 'Abbrechen' : '◀ Zurück'}</button>
      ${DBC.step < 5 ? '<button class="btn" data-dbc-next>Weiter ▶</button>' : '<button class="btn" data-dbc-go>🔐 Jetzt verschlüsseln</button>'}</div>`;
}
function dbcStep() {
  const d = DBC.st;
  if (DBC.step === 1) return `<p>${d.encrypted ? 'Die Datenbank bekommt aus einem neuen Salz einen neuen Schlüssel (SQLCipher-Rekey). Das alte Salz gilt danach nicht mehr.'
      : 'Der Assistent verschlüsselt die SQLite-Datenbank dieses Crosslinks mit SQLCipher (AES-256).'}</p>
    <ol class="dbc-list"><li>Du wählst ein <b>Salz</b> – erzeugt oder eine eigene Phrase.</li><li>Du <b>schreibst es auf</b> (Passwortsafe, Papier an einem sicheren Ort).</li>
      <li>Du <b>tippst es noch einmal</b> – damit dich kein Tippfehler aussperrt.</li>
      <li>Der Dienst <b>startet neu</b>, verschlüsselt die Datenbank, bevor er sie öffnet, prüft jede Tabelle und löscht die unverschlüsselte Datei.
        Das dauert ein paar Sekunden; FRN, DMR und Zello verbinden sich danach von selbst wieder.</li></ol>
    <div class="banner" style="margin:8px 0">💾 <span class="grow">Am besten vorher ein Backup erstellen.</span><button class="btn secondary" data-dbc-backup>💾 Backup</button></div>`;
  if (DBC.step === 2) return `<div class="dbc-choice">
      <label class="dbc-opt ${DBC.mode === 'gen' ? 'on' : ''}"><input type="radio" name="dbcmode" value="gen" ${DBC.mode === 'gen' ? 'checked' : ''}> <b>🎲 Salz erzeugen</b> <span class="badge ok">empfohlen</span>
        <div class="dim">40 Zeichen in 8 Gruppen, etwa 200 Bit – ohne 0/O und 1/I, leicht abzuschreiben.</div></label>
      <label class="dbc-opt ${DBC.mode === 'own' ? 'on' : ''}"><input type="radio" name="dbcmode" value="own" ${DBC.mode === 'own' ? 'checked' : ''}> <b>✍️ Eigene Phrase</b>
        <div class="dim">Mindestens 20 Zeichen – ein Satz, den nur du kennst. Zählt genau so, wie du ihn tippst (Groß/klein).</div></label></div>
    ${DBC.mode === 'gen' ? `<div class="dbc-salt" translate="no">${esc(DBC.salt || '…')}</div>
      <div class="form-actions" style="justify-content:flex-start"><button class="btn secondary" data-dbc-new>🎲 Ein anderes</button><button class="btn secondary" data-dbc-copy>📋 Kopieren</button><button class="btn secondary" data-dbc-dl>⬇️ Als Textdatei sichern</button></div>`
      : `<div class="form"><div class="field wide"><label for="dbcOwn">Dein Salz</label><input type="password" id="dbcOwn" value="${esc(DBC.salt)}" autocomplete="off" spellcheck="false" translate="no">
          <small id="dbcLen"></small></div></div>`}`;
  if (DBC.step === 3) return `<p><b>Schreib das Salz jetzt auf</b> – ohne es lässt sich der Schlüssel nicht neu anlegen, wenn die Schlüsseldatei verloren geht.</p>
    <div class="dbc-salt ${DBC.mode === 'own' ? 'own' : ''}" translate="no">${DBC.mode === 'own' ? '•'.repeat(Math.min(40, DBC.salt.length)) : esc(DBC.salt)}</div>
    ${kv([['Fingerabdruck des Schlüssels', `<code>${esc(DBC.fp)}</code>`]])}
    <p class="dbc-sub">Der Fingerabdruck steht danach im Adminbereich – damit prüfst du später, ob ein Salz das richtige ist (gleiches Salz, gleicher Fingerabdruck).</p>
    ${DBC.mode === 'gen' ? '<div class="form-actions" style="justify-content:flex-start"><button class="btn secondary" data-dbc-copy>📋 Kopieren</button><button class="btn secondary" data-dbc-dl>⬇️ Als Textdatei sichern</button></div>' : ''}
    <div class="field"><label class="switch"><input type="checkbox" id="dbcWritten" ${DBC.written ? 'checked' : ''}><span></span>Ich habe das Salz aufgeschrieben und bewahre es sicher auf.</label></div>`;
  if (DBC.step === 4) return `<p>Tippe das Salz noch einmal – von deiner Notiz, nicht kopieren${DBC.mode === 'gen' ? ' (Groß/klein, Leerzeichen und Striche sind egal)' : ''}.</p>
    <div class="form"><div class="field wide"><label for="dbcAgain">Salz</label><input type="text" id="dbcAgain" autocomplete="off" spellcheck="false" translate="no" style="font-family:var(--mono, monospace)">
      <small id="dbcMatch"></small></div></div>`;
  return `<p>${d.encrypted ? 'Bereit: Die Datenbank bekommt den neuen Schlüssel.' : 'Bereit: Die Datenbank wird jetzt verschlüsselt.'}</p>
    ${kv([['Salz', `${DBC.mode === 'gen' ? 'erzeugt' : 'eigene Phrase'} · geprüft ✓`], ['Fingerabdruck', `<code>${esc(DBC.fp)}</code>`], ['Datenbank', dbcBytes(d.db_size)]])}
    <div class="form"><div class="field"><label for="dbcPw">Dein Superadmin-Passwort zur Bestätigung</label><input type="password" id="dbcPw" autocomplete="current-password"></div></div>
    <div class="banner" style="margin:8px 0">♻️ <span class="grow">Der Dienst startet neu (ein paar Sekunden) und wandelt die Datenbank um, bevor er sie öffnet. Geht etwas schief, bleibt die Datenbank, wie sie war, und der Grund steht hier.</span></div>`;
}
function dbcBind() {
  const own = $('#dbcOwn');
  if (own) {
    const upd = () => { const n = dbcNorm(own.value), ok = n.length >= (DBC.st.min_own || 20) && new Set(n).size >= 8;
      $('#dbcLen').innerHTML = `${n.length} Zeichen ` + (ok ? '<span style="color:var(--green)">✓</span>' : `– mindestens ${DBC.st.min_own || 20}, verschiedene Zeichen`); };
    own.addEventListener('input', upd); upd(); own.focus();
  }
  const again = $('#dbcAgain');
  if (again) {
    const upd = () => { const m = dbcNorm(again.value) === dbcNorm(DBC.salt);
      $('#dbcMatch').innerHTML = again.value ? (m ? '<span style="color:var(--green)">✓ passt</span>' : '<span style="color:var(--red)">✕ passt noch nicht</span>') : ''; };
    again.addEventListener('input', upd); again.focus();
    again.addEventListener('paste', e => { if (DBC.mode === 'gen') { e.preventDefault(); toast('Bitte von der Notiz abtippen'); } });
  }
  $$('input[name=dbcmode]').forEach(i => i.addEventListener('change', async () => {
    DBC.mode = i.value; DBC.salt = ''; DBC.fp = ''; if (DBC.mode === 'gen') await dbcNewSalt(); dbcDraw(); }));
  const w = $('#dbcWritten'); if (w) w.addEventListener('change', () => { DBC.written = w.checked; });
}
async function dbcNewSalt() { DBC.salt = (await api('/api/admin/dbcrypt/salt', { method: 'POST' })).salt; DBC.fp = ''; }
function dbcDownload() {
  const host = location.hostname, txt = `N8 DB-Crypt – Salz der Datenbank\n\nSystem:        N8 Crosslink (${host})\nSalz:          ${DBC.salt}\nFingerabdruck: ${DBC.fp || '(nach Schritt 2)'}\nErstellt:      ${new Date().toLocaleString()}\n\nWiederherstellen: ${DBC.st.recover || 'sudo /opt/n8crosslink/install.sh --db-key-recover'}\nSicher aufbewahren – nicht auf dem Server speichern.\n`;
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([txt], { type: 'text/plain' }));
  a.download = `n8-salz-crosslink-${host}.txt`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
document.addEventListener('click', async e => {
  const b = e.target.closest('#adminBody button'); if (!b || S.adminSec !== 'crypto') return;
  const ds = b.dataset;
  try {
    if (ds.dbcInstall !== undefined) {
      b.disabled = true; $('#dbcInst').innerHTML = '<p class="dbc-sub"><span class="spinner"></span> SQLCipher wird installiert – das kann einige Minuten dauern …</p>';
      let r = {}; try { r = await api('/api/admin/system/fix-perms', { method: 'POST' }); } catch (err) { r = { message: err.message }; }
      const st = await api('/api/admin/dbcrypt'); DBC.st = st;
      if (st.available) { toast(`🔐 ${st.library} installiert`); checkDbcrypt(); return dbcDraw(); }
      b.disabled = false;
      $('#dbcInst').innerHTML = `<div class="banner warn" style="margin:8px 0">⚠️ <span class="grow">SQLCipher ließ sich nicht installieren. Auf der Konsole: <code>sudo /opt/n8crosslink/install.sh --fix-perms</code></span></div>
        <pre style="max-height:220px;overflow:auto;font-size:11px;white-space:pre-wrap">${esc(String(r.message || '').replace(/\x1b\[[0-9;]*m/g, '').split('\n').filter(l => /sqlcipher|apt|pip|fehl|error/i.test(l)).slice(-25).join('\n'))}</pre>`;
      return;
    }
    if (ds.dbcBackup !== undefined) { S.adminSec = 'backup'; return loadAdmin(); }
    if (ds.dbcStart !== undefined) { Object.assign(DBC, { step: 1, mode: 'gen', salt: '', fp: '', again: '', written: false }); return dbcDraw(); }
    if (ds.dbcBack !== undefined) { DBC.step = DBC.step === 1 ? 0 : DBC.step - 1; if (!DBC.step) DBC.salt = ''; return dbcDraw(); }
    if (ds.dbcNew !== undefined) { await dbcNewSalt(); return dbcDraw(); }
    if (ds.dbcCopy !== undefined) { await navigator.clipboard.writeText(DBC.salt); return toast('📋 Kopiert'); }
    if (ds.dbcDl !== undefined) return dbcDownload();
    if (ds.dbcNext !== undefined) {
      if (DBC.step === 1) { DBC.step = 2; if (DBC.mode === 'gen' && !DBC.salt) await dbcNewSalt(); return dbcDraw(); }
      if (DBC.step === 2) {
        if (DBC.mode === 'own') DBC.salt = $('#dbcOwn').value;
        b.disabled = true;
        const r = await api('/api/admin/dbcrypt/check', { method: 'POST', body: { salt: DBC.salt } });
        Object.assign(DBC, { salt: r.salt, fp: r.fingerprint, step: 3 }); return dbcDraw();
      }
      if (DBC.step === 3) { if (!DBC.written) return toast('Bitte bestätigen, dass du das Salz aufgeschrieben hast'); DBC.step = 4; return dbcDraw(); }
      if (DBC.step === 4) { if (dbcNorm($('#dbcAgain').value) !== dbcNorm(DBC.salt)) return toast('⚠️ Das Salz passt nicht – bitte mit der Notiz vergleichen');
        DBC.again = $('#dbcAgain').value; DBC.step = 5; return dbcDraw(); }
    }
    if (ds.dbcGo !== undefined) {
      b.disabled = true;
      await api('/api/admin/dbcrypt/start', { method: 'POST', body: { salt: DBC.salt, confirm: DBC.again, password: $('#dbcPw').value } });
      Object.assign(DBC, { salt: '', again: '', step: 0, startedAt: Date.now() / 1000 });
      return dbcProgress();
    }
  } catch (err) { b.disabled = false; toast('⚠️ ' + err.message); }
});
// nach „Jetzt verschlüsseln“: der Dienst startet neu und wandelt die Datenbank um – warten und das Ergebnis zeigen
async function dbcProgress() {
  const el = $('#adminBody'), since = DBC.startedAt || 0;
  const bar = $('#dbcBanner'); if (bar) bar.hidden = true;
  const steps = ['Der Dienst startet neu', 'Datenbank verschlüsseln und prüfen', 'Weboberfläche antwortet wieder'];
  const draw = (n, bad) => { el.innerHTML = `<div class="card dbc-wiz"><h2 class="section-header">🔐 Datenbank wird verschlüsselt</h2>
    <ol class="dbc-steps vertical">${steps.map((s, i) => `<li class="${i < n ? 'done' : i === n ? (bad ? 'bad' : 'cur') : ''}"><span class="n">${i < n ? '✓' : i === n && !bad ? '<span class="spinner"></span>' : i + 1}</span><span>${esc(s)}</span></li>`).join('')}</ol><div id="dbcRes"></div></div>`; };
  draw(0);
  for (let i = 0; i < 90; i++) {
    await new Promise(r => setTimeout(r, 1500));
    let d; try { d = await api('/api/admin/dbcrypt'); } catch (e) { draw(1); continue; }
    if (d.pending) { draw(1); continue; }
    if (d.result && d.result.time >= since - 5) {
      DBC.st = d; draw(3, !d.result.ok);
      $('#dbcRes').innerHTML = d.result.ok
        ? `<div class="banner" style="margin:8px 0">✅ <span class="grow"><b>${d.result.mode === 'rekey' ? 'Neuer Schlüssel aktiv' : 'Datenbank verschlüsselt'}</b> – Fingerabdruck <code>${esc(d.result.fingerprint)}</code>. Bewahre das Salz sicher auf – es ist nirgends gespeichert.</span></div>
           <div class="form-actions" style="justify-content:flex-start"><button class="btn" data-dbc-done>OK</button></div>`
        : `<div class="banner warn" style="margin:8px 0">⚠️ <span class="grow"><b>${esc(d.result.error)}</b> – die Datenbank ist unverändert.</span></div><div class="form-actions" style="justify-content:flex-start"><button class="btn secondary" data-dbc-done>◀ Zurück</button></div>`;
      try { localStorage.setItem('n8x-dbc-seen', String(d.result.time)); } catch (e) { /* privat */ }
      $('[data-dbc-done]').onclick = () => renderCrypto();
      return;
    }
  }
  $('#dbcRes').innerHTML = '<div class="banner warn" style="margin:8px 0">⚠️ <span class="grow">Die Weboberfläche antwortet noch nicht – in einer Minute neu laden oder ins Protokoll schauen (journalctl -u n8crosslink).</span></div>';
}
