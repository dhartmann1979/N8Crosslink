/* N8 Theme sofort anwenden – Farben kommen als JSON in data-theme des <script>-Tags (statt Inline-Skript, CSP ohne 'unsafe-inline'). */
(function () {
    const s = document.currentScript;
    let t = null;
    try { t = JSON.parse((s && s.dataset.theme) || 'null'); } catch (e) { t = null; }
    if (window.N8Theme) N8Theme.apply(t);
})();
