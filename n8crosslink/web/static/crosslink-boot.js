/* N8 Crosslink – Start der Kopfzeile (war ein Inline-Skript; 1.39: Content-Security-Policy ohne 'unsafe-inline'). */
'use strict';
// N8 Kit: DE | EN neben Links und Anmeldung (derselbe Umschalter auf allen N8schicht-Seiten)
N8Kit.langSwitch(document.querySelector('header .hdr-right'), { before: document.getElementById('userArea') });
N8Kit.ticker({ src: '/api/n8/ticker' });   // 📰 N8 Kit 1.7: Schlagzeilen des N8-Portals unter der Kopfzeile (über diesen Server geholt)
