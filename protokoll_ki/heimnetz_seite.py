"""Die Seiten des Browser-Zugangs (übernommen aus „Chat im Heimnetz“ von KAI KI, ergänzt um Protokolle und Scannen) — nach dem Klick-Dummy, Ansichten „Im Browser: Anmelden“ und „Im Browser:
Chat“: Anmeldung (Benutzer + Kennwort, „angemeldet bleiben 30 Tage“), links „Chats“ mit „+ Chat“, „Chats suchen“ und je Chat rechts
⋯ mit „Umbenennen“ und „Löschen“ (Rückfrage auf der Seite; 0.1.37 — wie in der App, ersetzt „Gespräch löschen“ oben) und „Abmelden“,
rechts der Chat (Frage als Sprechblase, Antwort beim Schreiben, darunter „Vorlesen“ — nur wenn in der App eingeschaltet, Satz für Satz:
der nächste Satz wird geholt, während der vorige spielt — und die Dauer), unten das Eingabefeld. Mit HTTPS zusätzlich der Mikrofon-Knopf
(erkannt auf dem Mac). Am Handy klappt die Gesprächsliste ein.
Eine Seite, alles eingebettet (kein Nachladen von außen; Content-Security-Policy mit Nonce). Farben = die von KAI aus aussehen.py,
hell und dunkel nach dem Gerät."""

FARB_NAMEN = ("bg", "leiste", "flaeche", "flaeche2", "flaeche3", "linie", "linie_stark", "text", "leise", "blass", "primaer",
              "primaer_hover", "primaer_text", "primaer_weich", "gruen", "rot", "gelb", "blau")


# Seitenleiste wie in der App (0.1.8, Peter 19.12.: „genau gleich, dass es sauber aussieht“) — EINE Stelle für alle Browser-Seiten:
# Marke + Version, Menüpunkte mit denselben Symbolen (aussehen.SYMBOLE), gewählter Punkt hinterlegt (flaeche3), Abstände wie im Stylesheet der App.
NAV = (("chat", "/", "Chat", "chat"), ("protokolle", "/protokolle", "Protokolle", "protokoll"), ("scan", "/scan", "Scannen", "scannen"))
NAV_CSS = r"""
.marke-zeile{display:flex;align-items:baseline;gap:6px;padding:4px 12px 14px}
.marke-zeile b{font-size:17px;font-weight:700}.marke-zeile span{font-size:11px;color:var(--blass)}
.nav{display:flex;flex-direction:column;gap:2px}
.nav a{display:flex;align-items:center;gap:10px;padding:7px 10px;border-radius:8px;color:var(--text);text-decoration:none;font-size:14px}
.nav a:hover{background:var(--flaeche2)}
.nav a.an{background:var(--flaeche3);font-weight:600}
.nav svg{width:18px;height:18px;flex:0 0 18px;fill:none;stroke:var(--leise);stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.nav a.an svg{stroke:var(--text)}
"""


def nav_html(aktiv: str) -> str:
    from . import __version__
    from .aussehen import SYMBOLE
    teile = [f'<div class="marke-zeile"><b>Protokoll KI</b><span>{__version__}</span></div><nav class="nav" aria-label="Seiten">']
    for key, href, name, sym in NAV:
        an = ' class="an" aria-current="page"' if key == aktiv else ""
        teile.append(f'<a href="{href}"{an}><svg viewBox="0 0 24 24">{SYMBOLE[sym]}</svg>{name}</a>')
    return "".join(teile) + "</nav>"


def _farben_css() -> tuple[str, str]:
    from .aussehen import FARBEN                    # EINE Stelle für die Farben (KAI)
    hell = ";".join(f"--{n.replace('_', '-')}:{FARBEN['hell'][n]}" for n in FARB_NAMEN)
    dunkel = ";".join(f"--{n.replace('_', '-')}:{FARBEN['dunkel'][n]}" for n in FARB_NAMEN)
    return hell, dunkel


SEITE = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>Protokoll KI</title>
<style>
:root{__HELL__;--schrift:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
@media (prefers-color-scheme: dark){:root{__DUNKEL__}}
*{box-sizing:border-box}
html,body{height:100%;margin:0;overflow:hidden}
body{background:var(--bg);color:var(--text);font:14px/1.5 var(--schrift);-webkit-text-size-adjust:100%}
button{font:inherit;color:inherit}
input[type=checkbox]{accent-color:var(--primaer);width:16px;height:16px}
[hidden]{display:none!important}
.klein{font-size:12px;color:var(--leise)}
.knopf{border:1px solid var(--linie-stark);background:var(--flaeche);border-radius:8px;padding:7px 14px;cursor:pointer;font-weight:500}
.knopf:hover{background:var(--flaeche2)}
.knopf.prim{background:var(--primaer);border-color:var(--primaer);color:var(--primaer-text);font-weight:600}
.knopf.prim:hover{background:var(--primaer-hover)}
.knopf:disabled{opacity:.55;cursor:not-allowed}
.fehler{color:var(--rot);font-size:13px;margin:10px 0 0}
/* Anmelden */
#anmelden{min-height:100%;display:grid;place-items:center;padding:24px 16px}
.login{width:min(340px,100%);background:var(--flaeche);border:1px solid var(--linie);border-radius:14px;padding:26px}
.login h1{margin:0 0 4px;font-size:20px}
.login label.feldname{display:block;font-size:12px;color:var(--leise);margin:14px 0 4px}
.login input[type=text],.login input[type=password]{width:100%;border:1px solid var(--linie-stark);border-radius:8px;padding:9px 10px;background:var(--flaeche);color:var(--text);font:inherit;font-size:16px}
.login input:focus,textarea:focus{outline:none;border-color:var(--primaer)}
.login .gross{width:100%;margin-top:18px;padding:10px 14px;font-size:14px}
.bleiben{display:flex;gap:8px;align-items:center;margin:12px 0 0;font-size:12px;color:var(--leise)}
/* Chat */
#chat{height:100%;height:100dvh;display:grid;grid-template-columns:214px minmax(0,1fr)}
.liste{background:var(--leiste);border-right:1px solid var(--linie);padding:18px 8px 10px;display:flex;flex-direction:column;min-height:0}
__NAVCSS__
.liste .knopf.prim{width:100%;margin-bottom:10px}
.eintraege{overflow-y:auto;flex:1;min-height:0}
.liste .kopfzeile{display:flex;align-items:center;justify-content:space-between;padding:2px 4px 6px 10px}
.liste .kopfzeile .klein{font-weight:600;text-transform:none}
.liste .kopfzeile .knopf{width:auto;margin:0;padding:4px 10px}
.suche{width:100%;border:1px solid var(--linie-stark);border-radius:8px;padding:6px 10px;background:var(--flaeche);color:var(--text);font:inherit;margin:0 0 8px}
.suche:focus{outline:none;border-color:var(--primaer)}
.zeile{position:relative;display:flex;align-items:center;border-radius:8px}
.zeile:hover,.zeile.offen{background:var(--flaeche2)}
.zeile.an{background:var(--flaeche3)}
.eintrag{display:block;flex:1;min-width:0;text-align:left;border:0;background:none;padding:7px 4px 7px 10px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.zeile.an .eintrag{font-weight:600}
.mehr{border:0;background:none;cursor:pointer;color:var(--leise);padding:4px 8px;border-radius:6px;font-size:16px;line-height:1;opacity:0}
.zeile:hover .mehr,.zeile.an .mehr,.zeile.offen .mehr,.mehr:focus-visible{opacity:1}
@media (hover:none){.mehr{opacity:1}}
.mehr:hover{background:var(--flaeche3)}
.menue{position:absolute;right:4px;top:100%;z-index:6;background:var(--flaeche);border:1px solid var(--linie-stark);border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.18);padding:4px;min-width:150px}
.menue button{display:block;width:100%;text-align:left;border:0;background:none;padding:7px 10px;border-radius:6px;cursor:pointer}
.menue button:hover{background:var(--flaeche2)}
.menue .rot{color:var(--rot)}
.umbenennen{flex:1;min-width:0;border:1px solid var(--primaer);border-radius:6px;padding:5px 8px;margin:2px;background:var(--flaeche);color:var(--text);font:inherit}
.liste .fuss{padding:14px 10px 0}
.liste .fuss a{color:var(--primaer);cursor:pointer}
.haupt{display:flex;flex-direction:column;min-height:0;padding:18px 28px 0}
.kopf{display:flex;gap:10px;align-items:flex-start}
.kopf .titel{font-size:16px;font-weight:700;overflow-wrap:anywhere}
.kopf .mitte{flex:1;min-width:0}
/* Rückfrage als Fenster in der Mitte (Peter 09.12.: oben über dem Chat verschwand sie bei langen Chats) — Hintergrund abgedunkelt */
.bestaetigen{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:20;width:min(420px,calc(100vw - 32px));display:flex;flex-wrap:wrap;gap:10px;align-items:center;
  background:var(--flaeche);border:1px solid var(--rot);color:var(--text);border-radius:12px;padding:16px;box-shadow:0 0 0 100vmax rgba(0,0,0,.4),0 8px 30px rgba(0,0,0,.3)}
.bestaetigen span{flex:1 1 100%;font-weight:600}
.knopf.rot{color:var(--rot);border-color:var(--rot)}
#menue{display:none}
.verlauf{flex:1;overflow-y:auto;min-height:0;padding:4px 2px 12px}
.leer{margin-top:16vh;text-align:center}
.leer h2{font-size:24px;font-weight:600;margin:0 0 6px}
.frage{margin:18px 0 10px auto;background:var(--primaer-weich);border-radius:16px 16px 4px 16px;padding:10px 14px;max-width:min(70%,620px);width:fit-content;white-space:pre-wrap;overflow-wrap:anywhere}
.antwort{line-height:1.55;overflow-wrap:anywhere;max-width:820px}
.antwort p{margin:6px 0}.antwort ol,.antwort ul{margin:6px 0;padding-left:22px}
.antwort pre{background:var(--flaeche2);border-radius:8px;padding:10px;overflow-x:auto}
.antwort code{font-family:ui-monospace,Menlo,monospace;font-size:12.5px}
.antwort table{border-collapse:collapse;margin:8px 0}.antwort td,.antwort th{border:1px solid var(--linie);padding:4px 8px;text-align:left}
.antwort h3,.antwort h4{margin:10px 0 4px;font-size:15px}
.antwort a{color:var(--primaer)}
.cursor{display:inline-block;width:.5em;color:var(--leise)}
.antwortfuss{display:flex;gap:14px;align-items:center;color:var(--leise);font-size:12px;margin:8px 0 6px}
.vor{display:inline-flex;gap:5px;align-items:center;color:var(--primaer);font-weight:600;cursor:pointer;border:0;background:none;padding:0;font-size:12px}
.vor svg,.rund svg{width:15px;height:15px;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.eingabe{margin:0 0 6px;border:1px solid var(--linie-stark);background:var(--flaeche);border-radius:22px;display:flex;align-items:flex-end;gap:8px;padding:6px 8px 6px 14px}
.eingabe:focus-within{border-color:var(--primaer)}
.eingabe textarea{flex:1;border:0;background:transparent;resize:none;font:inherit;font-size:15px;color:var(--text);padding:7px 0;max-height:9em;min-height:1.5em;outline:none}
.rund{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;background:var(--flaeche2);border:0;cursor:pointer;color:var(--leise);flex:0 0 auto}
.rund.senden{background:var(--primaer);color:var(--primaer-text)}
.rund.senden:disabled{background:var(--primaer-weich);color:var(--blass);cursor:default}
.rund.aufnahme{background:var(--rot);color:var(--flaeche)}
.hinweis{min-height:1.4em;margin:0 6px 12px;font-size:12px;color:var(--leise)}
.hinweis.rot{color:var(--rot)}
@media (max-width:700px){
  #chat{grid-template-columns:1fr}
  .liste{position:fixed;inset:0 25% 0 0;z-index:5;transform:translateX(-102%);visibility:hidden;transition:transform .2s,visibility .2s}
  #chat.offen .liste{transform:none;visibility:visible;box-shadow:0 0 40px rgba(0,0,0,.25)}
  .haupt{padding:12px max(12px,env(safe-area-inset-right)) 0 max(12px,env(safe-area-inset-left))}
  #menue{display:grid}
  .frage{max-width:85%}
  .eingabe{margin-bottom:max(6px,env(safe-area-inset-bottom))}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style></head>
<body>
<main id="anmelden" hidden>
  <form class="login" id="login-form" autocomplete="on">
    <h1>Protokoll KI</h1>
    <div class="klein" id="login-unter">Browser-Zugang</div>
    <div id="zugang-zeile"><label class="feldname" for="zugang">Benutzer</label><input type="text" id="zugang" name="username" autocomplete="username" autocapitalize="none" spellcheck="false"></div>
    <label class="feldname" for="kennwort">Kennwort</label><input type="password" id="kennwort" name="password" autocomplete="current-password">
    <button class="knopf prim gross" type="submit" id="anmelden-knopf">Anmelden</button>
    <label class="bleiben"><input type="checkbox" id="bleiben" checked> Angemeldet bleiben auf diesem Gerät: 30 Tage.</label>
    <p class="fehler" id="login-fehler" hidden></p>
  </form>
</main>
<div id="chat" hidden>
  <aside class="liste" id="liste">
    __NAV__
    <div class="kopfzeile" style="margin-top:16px"><span class="klein">Chats</span><button class="knopf prim" type="button" id="neu">+ Chat</button></div>
    <input class="suche" type="search" id="suche" placeholder="Chats suchen" aria-label="Chats suchen" autocomplete="off">
    <nav class="eintraege" id="eintraege" aria-label="Chats"></nav>
    <p class="klein fuss" id="fuss"></p>
  </aside>
  <section class="haupt">
    <div class="kopf">
      <button class="rund" id="menue" type="button" aria-label="Chats"><svg viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
      <div class="mitte"><div class="titel" id="titel">Neuer Chat</div><div class="klein" id="rechnet"></div></div>
    </div>
    <div class="bestaetigen" id="loeschen-frage" role="alertdialog" aria-labelledby="loeschen-text" hidden>
      <span id="loeschen-text">Chat löschen? Das lässt sich nicht rückgängig machen.</span>
      <button class="knopf rot" type="button" id="loeschen-ja">Löschen</button>
      <button class="knopf" type="button" id="loeschen-nein">Abbrechen</button>
    </div>
    <div class="verlauf" id="verlauf" aria-live="polite"></div>
    <div class="eingabe">
      <textarea id="frage" rows="1" placeholder="Frage stellen …" aria-label="Frage"></textarea>
      <button class="rund" id="mikro" type="button" aria-label="Frage sprechen" hidden><svg viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg></button>
      <button class="rund senden" id="senden" type="button" aria-label="Senden" disabled><svg viewBox="0 0 24 24"><path d="M12 19V5M6 11l6-6 6 6"/></svg></button>
    </div>
    <p class="hinweis" id="hinweis"></p>
  </section>
</div>
<script nonce="__NONCE__">
(function () {
  'use strict'
  var $ = function (s) { return document.querySelector(s) }
  var LAUTSPRECHER = '<svg viewBox="0 0 24 24"><path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16.5 8.5a5 5 0 0 1 0 7"/></svg>'
  var STOPP = '<svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>'
  var PFEIL = '<svg viewBox="0 0 24 24"><path d="M12 19V5M6 11l6-6 6 6"/></svg>'
  var stand = null, gid = null, nachrichten = [], laufend = null, ton = null, tonNr = null, tonAbbruch = null, aufnahme = null
  var liste = [], loeschId = null, menueOffen = null, umbenenneId = null, suchTakt = null

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] }) }
  function zeile(t) {
    return t.replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/__([^_]+)__/g, '<b>$1</b>')
      .replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, '$1<i>$2</i>')
      .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
  }
  // kleines, sicheres Markdown: erst alles maskieren, dann Absätze, Listen, Tabellen, Überschriften, Code
  function md(text) {
    var teile = esc(text || '').split(/```/), aus = ''
    teile.forEach(function (t, i) {
      if (i % 2) { aus += '<pre><code>' + t.replace(/^[a-z]*\n/, '') + '</code></pre>'; return }
      var z = t.split('\n'), liste = null, tabelle = [], absatz = []
      function absatzZu() { if (absatz.length) { aus += '<p>' + zeile(absatz.join('<br>')) + '</p>'; absatz = [] } }
      function listeZu() { if (liste) { aus += '</' + liste + '>'; liste = null } }
      function tabelleZu() {
        if (!tabelle.length) return
        var zeilen = tabelle.filter(function (r) { return !/^\|?\s*:?-{2,}/.test(r) })
        aus += '<table>' + zeilen.map(function (r, j) {
          var c = r.replace(/^\||\|$/g, '').split('|').map(function (x) { return zeile(x.trim()) })
          var tag = j === 0 ? 'th' : 'td'
          return '<tr>' + c.map(function (x) { return '<' + tag + '>' + x + '</' + tag + '>' }).join('') + '</tr>'
        }).join('') + '</table>'
        tabelle = []
      }
      z.forEach(function (l) {
        var m
        if (/^\s*\|/.test(l)) { absatzZu(); listeZu(); tabelle.push(l.trim()); return }
        tabelleZu()
        if ((m = l.match(/^\s*(#{1,4})\s+(.*)$/))) { absatzZu(); listeZu(); aus += '<h4>' + zeile(m[2]) + '</h4>'; return }
        if ((m = l.match(/^\s*[-*•]\s+(.*)$/))) { absatzZu(); if (liste !== 'ul') { listeZu(); aus += '<ul>'; liste = 'ul' } aus += '<li>' + zeile(m[1]) + '</li>'; return }
        if ((m = l.match(/^\s*\d+[.)]\s+(.*)$/))) { absatzZu(); if (liste !== 'ol') { listeZu(); aus += '<ol>'; liste = 'ol' } aus += '<li>' + zeile(m[1]) + '</li>'; return }
        if (!l.trim()) { absatzZu(); listeZu(); return }
        listeZu(); absatz.push(l)
      })
      absatzZu(); listeZu(); tabelleZu()
    })
    return aus
  }

  function api(pfad, opt) {
    opt = opt || {}
    opt.headers = Object.assign({ 'X-KAI-KI': '1' }, opt.headers || {})
    opt.credentials = 'same-origin'
    return fetch(pfad, opt).then(function (r) {
      if (r.status === 401 && pfad !== '/api/anmelden') { zeigeAnmelden(); throw new Error('Bitte anmelden.') }
      return r
    })
  }
  function hinweis(t, rot) { var h = $('#hinweis'); h.textContent = t || ''; h.classList.toggle('rot', !!rot) }

  // ---------- Anmelden ----------
  function zeigeAnmelden() {
    $('#chat').hidden = true; $('#anmelden').hidden = false
    $('#login-unter').textContent = 'Chat im Heimnetz · rechnet auf ' + (stand ? stand.rechner : 'dem Mac')
    setTimeout(function () { $('#zugang').focus() }, 0)
  }
  $('#login-form').addEventListener('submit', function (e) {
    e.preventDefault()
    var f = $('#login-fehler'); f.hidden = true; $('#anmelden-knopf').disabled = true
    api('/api/anmelden', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ zugang: $('#zugang').value, kennwort: $('#kennwort').value, bleiben: $('#bleiben').checked }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d } }) })
      .then(function (x) {
        $('#anmelden-knopf').disabled = false
        if (!x.ok) { f.textContent = x.d.fehler || 'Anmelden ging nicht.'; f.hidden = false; return }
        $('#kennwort').value = ''; laden()
      }).catch(function (err) { $('#anmelden-knopf').disabled = false; f.textContent = err.message; f.hidden = false })
  })

  // ---------- Chat ----------
  function zeigeChat() {
    $('#anmelden').hidden = true; $('#chat').hidden = false
    // Diktat des Geräts (0.1.9, Peter 19.12. — gleiche Regel wie client/src/diktat.js in KAI): iPhone/iPad/Android nur das 🎤 der
    // Tastatur (kein eigener Knopf), Windows/Mac Hinweis aufs eingebaute Diktat + eigener Knopf als „genau“ (Whisper auf dem Mac)
    var D = diktatDesGeraets()
    $('#mikro').hidden = !stand.mikro || !D.eigenesMikro
    $('#mikro').title = 'Genau diktieren (Whisper auf dem Mac) – für längere oder schwierige Texte'
    $('#frage').placeholder = D.hinweis ? 'Frage stellen … · ' + D.hinweis : 'Frage stellen …'
    var fuss = $('#fuss')
    if (stand.anmeldung === 'ohne') fuss.textContent = 'Ohne Anmeldung — für alle im WLAN.'
    else { fuss.innerHTML = 'Angemeldet als <b>' + esc(stand.name) + '</b> · <a id="abmelden" role="button" tabindex="0">Abmelden</a>'
      $('#abmelden').addEventListener('click', abmelden) }
    if (!stand.mikro && D.eigenesMikro && !$('#hinweis').textContent) hinweis('Genau diktieren (Whisper) geht nur über HTTPS – sonst das Diktat des Geräts nutzen.')
    $('#rechnet').textContent = 'Rechnet auf: ' + stand.rechner + ' · ' + stand.quelle
    listeLaden(); zeichnen()
  }
  function diktatDesGeraets() {
    var u = navigator.userAgent, ipad = /Macintosh/.test(u) && (navigator.maxTouchPoints || 0) > 1
    if (/iPhone|iPad|iPod|Android/.test(u) || ipad) return { hinweis: 'Diktieren: 🎤 auf der Tastatur', eigenesMikro: false }
    if (/Windows/.test(u)) return { hinweis: 'Diktieren: Windows-Taste + H', eigenesMikro: true }
    if (/Macintosh|Mac OS X/.test(u)) return { hinweis: 'Diktieren: 🎤-Taste (F5)', eigenesMikro: true }
    return { hinweis: '', eigenesMikro: true }
  }
  function abmelden() { api('/api/abmelden', { method: 'POST' }).then(function () { gid = null; nachrichten = []; laden() }) }
  // ---------- Chats: Liste, Suche, ⋯ mit Umbenennen und Löschen (0.1.37, wie in der App) ----------
  function listeLaden() {
    var q = $('#suche').value.trim()
    api('/api/gespraeche' + (q ? '?q=' + encodeURIComponent(q) : '')).then(function (r) { return r.json() }).then(function (d) {
      liste = d.gespraeche || []; listeZeichnen()
    }).catch(function () {})
  }
  function listeZeichnen() {
    var box = $('#eintraege'); box.innerHTML = ''
    if (!liste.length) { var p = document.createElement('p'); p.className = 'klein'; p.style.padding = '4px 10px'
      p.textContent = $('#suche').value.trim() ? 'Nichts gefunden.' : 'Noch keine Chats — sie erscheinen hier nach der ersten Antwort.'; box.appendChild(p); return }
    liste.forEach(function (g) {
      var z = document.createElement('div'); z.className = 'zeile' + (g.id === gid ? ' an' : '') + (g.id === menueOffen ? ' offen' : '')
      if (g.id === umbenenneId) {
        var f = document.createElement('input'); f.className = 'umbenennen'; f.value = g.titel; f.setAttribute('aria-label', 'Neuer Name')
        f.addEventListener('keydown', function (e) {
          if (e.key === 'Enter') { e.preventDefault(); umbenennen(g.id, f.value) }
          else if (e.key === 'Escape') { umbenenneId = null; listeZeichnen() }
        })
        f.addEventListener('blur', function () { if (umbenenneId === g.id) umbenennen(g.id, f.value) })
        z.appendChild(f); box.appendChild(z); setTimeout(function () { f.focus(); f.select() }, 0); return
      }
      var b = document.createElement('button'); b.type = 'button'; b.className = 'eintrag'
      b.textContent = g.titel; b.title = g.titel
      b.addEventListener('click', function () { oeffnen(g.id) })
      var m = document.createElement('button'); m.type = 'button'; m.className = 'mehr'; m.textContent = '⋯'
      m.setAttribute('aria-label', 'Mehr zu „' + g.titel + '“'); m.setAttribute('aria-haspopup', 'menu'); m.setAttribute('aria-expanded', g.id === menueOffen ? 'true' : 'false')
      m.addEventListener('click', function (e) { e.stopPropagation(); menueOffen = menueOffen === g.id ? null : g.id; listeZeichnen() })
      z.appendChild(b); z.appendChild(m)
      if (g.id === menueOffen) {
        var menu = document.createElement('div'); menu.className = 'menue'; menu.setAttribute('role', 'menu')
        var u = document.createElement('button'); u.type = 'button'; u.setAttribute('role', 'menuitem'); u.textContent = 'Umbenennen'
        u.addEventListener('click', function (e) { e.stopPropagation(); menueOffen = null; umbenenneId = g.id; listeZeichnen() })
        var l = document.createElement('button'); l.type = 'button'; l.setAttribute('role', 'menuitem'); l.className = 'rot'; l.textContent = 'Löschen'
        l.addEventListener('click', function (e) { e.stopPropagation(); menueOffen = null; listeZeichnen(); loeschenFrage(g) })
        menu.appendChild(u); menu.appendChild(l); z.appendChild(menu)
      }
      box.appendChild(z)
    })
  }
  document.addEventListener('click', function () { if (menueOffen) { menueOffen = null; listeZeichnen() } })
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && menueOffen) { menueOffen = null; listeZeichnen() } })
  $('#suche').addEventListener('input', function () { clearTimeout(suchTakt); suchTakt = setTimeout(listeLaden, 200) })
  function umbenennen(id, titel) {
    titel = (titel || '').trim(); umbenenneId = null
    if (!titel) return listeZeichnen()
    api('/api/gespraeche/' + encodeURIComponent(id) + '/umbenennen', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ titel: titel }) })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.fehler || 'Umbenennen ging nicht.'); return d }) })
      .then(function (d) { if (id === gid) $('#titel').textContent = d.titel; listeLaden() })
      .catch(function (err) { hinweis(err.message, true); listeLaden() })
  }
  function oeffnen(id) {
    if (laufend) return hinweis('Erst die laufende Antwort abwarten oder stoppen.')
    api('/api/gespraeche/' + encodeURIComponent(id)).then(function (r) { return r.json() }).then(function (g) {
      tonAus(); gid = g.id; nachrichten = g.nachrichten || []; $('#titel').textContent = g.titel || 'Chat'
      $('#chat').classList.remove('offen'); loeschenFrage(false); zeichnen(); listeLaden()
    }).catch(function () {})
  }
  $('#neu').addEventListener('click', function () {
    if (laufend) return hinweis('Erst die laufende Antwort abwarten oder stoppen.')
    gid = null; nachrichten = []; $('#titel').textContent = 'Neuer Chat'; $('#chat').classList.remove('offen'); loeschenFrage(false); zeichnen(); listeLaden(); $('#frage').focus()
  })
  // ---------- Chat löschen (über ⋯ in der Liste; Rückfrage auf der Seite, kein Browser-Dialog) ----------
  function loeschenFrage(g) {
    if (g && laufend && g.id === gid) return hinweis('Erst die laufende Antwort abwarten oder stoppen.')
    loeschId = g ? g.id : null
    $('#loeschen-frage').hidden = !g
    if (g) { $('#chat').classList.remove('offen'); $('#loeschen-text').textContent = 'Chat „' + g.titel + '“ löschen? Das lässt sich nicht rückgängig machen.'; $('#loeschen-nein').focus() }
  }
  $('#loeschen-nein').addEventListener('click', function () { loeschenFrage(null) })
  $('#loeschen-ja').addEventListener('click', function () {
    var id = loeschId
    if (!id) return loeschenFrage(null)
    $('#loeschen-ja').disabled = true
    api('/api/gespraeche/' + encodeURIComponent(id) + '/loeschen', { method: 'POST' })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.fehler || 'Löschen ging nicht.') }) })
      .then(function () {
        if (id === gid) { tonAus(); gid = null; nachrichten = []; $('#titel').textContent = 'Neuer Chat' }
        loeschenFrage(null); hinweis('Chat gelöscht.'); zeichnen(); listeLaden()
      })
      .catch(function (err) { hinweis(err.message, true) })
      .then(function () { $('#loeschen-ja').disabled = false })
  })
  $('#menue').addEventListener('click', function () { $('#chat').classList.toggle('offen') })

  function dauerText(s) { return s == null ? '' : (s < 60 ? Math.round(s) + ' s' : Math.round(s / 60) + ' min') }
  function zeichnen(laufText) {
    var v = $('#verlauf'), unten = v.scrollHeight - v.scrollTop - v.clientHeight < 40
    if (!nachrichten.length && laufText == null) {
      v.innerHTML = '<div class="leer"><h2>Wie kann ich helfen?</h2><p class="klein">Rechnet auf ' + esc(stand.rechner) + ' — nichts verlässt das Heimnetz.</p></div>'
      return
    }
    var html = ''
    nachrichten.forEach(function (m, i) {
      if (m.role === 'user') html += '<div class="frage">' + esc(m.content) + '</div>'
      else {
        var an = tonNr === i
        html += '<div class="antwort">' + md(m.content) + '</div><div class="antwortfuss">' + (stand.vorlesen ? '<button class="vor" type="button" data-nr="' + i + '">' +
          (an ? STOPP + '<span>wird gesprochen …</span>' : LAUTSPRECHER + '<span>Vorlesen</span>') + '</button>' : '') +
          (m.dauer_s != null ? '<span>' + esc((m.modell ? m.modell + ' · ' : '') + dauerText(m.dauer_s)) + '</span>' : '') + '</div>'
      }
    })
    if (laufText != null) html += '<div class="antwort">' + (laufText ? md(laufText + ' ▍') : '<span class="cursor">▍</span>') + '</div>'
    v.innerHTML = html
    if (unten || laufText != null) v.scrollTop = v.scrollHeight
  }
  $('#verlauf').addEventListener('click', function (e) { var b = e.target.closest('.vor'); if (b) vorlesen(+b.dataset.nr) })

  // ---------- Fragen ----------
  var feld = $('#frage')
  function hoehe() { feld.style.height = 'auto'; feld.style.height = Math.min(feld.scrollHeight, 160) + 'px'; $('#senden').disabled = !laufend && !feld.value.trim() }
  feld.addEventListener('input', hoehe)
  feld.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !('ontouchstart' in window)) { e.preventDefault(); senden() } })
  $('#senden').addEventListener('click', function () { if (laufend) laufend.abort(); else senden() })
  function sendenKnopf(stopp) { var b = $('#senden'); b.innerHTML = stopp ? STOPP : PFEIL; b.setAttribute('aria-label', stopp ? 'Antwort stoppen' : 'Senden'); b.disabled = !stopp && !feld.value.trim() }

  function senden() {
    var text = feld.value.trim()
    if (!text || laufend) return
    feld.value = ''; hoehe(); hinweis('')
    nachrichten.push({ role: 'user', content: text })
    var antwort = '', abbruch = new AbortController(); laufend = abbruch; sendenKnopf(true); zeichnen('')
    var takt = null
    function neuZeichnen() { if (!takt) takt = requestAnimationFrame(function () { takt = null; zeichnen(antwort) }) }
    api('/api/fragen', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ gid: gid, text: text }), signal: abbruch.signal })
      .then(function (r) {
        if (!r.ok) return r.json().then(function (d) { throw new Error(d.fehler || 'Fehler ' + r.status) })
        var leser = r.body.getReader(), dec = new TextDecoder(), puffer = ''
        function lesen() {
          return leser.read().then(function (x) {
            if (x.done) return
            puffer += dec.decode(x.value, { stream: true })
            var stuecke = puffer.split('\n\n'); puffer = stuecke.pop()
            stuecke.forEach(function (s) {
              if (s.indexOf('data: ') !== 0) return
              var d; try { d = JSON.parse(s.slice(6)) } catch (e) { return }
              if (d.art === 'start') { gid = d.gid; $('#titel').textContent = d.titel; listeLaden() }
              else if (d.art === 'wartet' || d.art === 'hinweis') hinweis(d.text)
              else if (d.art === 'stueck') { if ($('#hinweis').textContent) hinweis(''); antwort += d.t; neuZeichnen() }
              else if (d.art === 'fehler') hinweis('Fehler: ' + d.text, true)
              else if (d.art === 'fertig') {
                if (antwort.trim()) nachrichten.push({ role: 'assistant', content: antwort.trim(), dauer_s: d.dauer_s, modell: d.modell })
                if (d.titel) $('#titel').textContent = d.titel
              }
            })
            return lesen()
          })
        }
        return lesen()
      })
      .catch(function (err) {
        if (err.name === 'AbortError') { if (antwort.trim()) nachrichten.push({ role: 'assistant', content: antwort.trim() + ' …' }); hinweis('Gestoppt.') }
        else hinweis(err.message, true)
      })
      .then(function () { if (takt) cancelAnimationFrame(takt); laufend = null; sendenKnopf(false); zeichnen(); listeLaden(); feld.focus() })
  }

  // ---------- Vorlesen (feste Stimme, Ton vom Mac) ----------
  // Satz für Satz (0.1.37): Teil 0 holen und spielen; den nächsten Teil holt die Seite schon, während der vorige spielt. Anhalten bricht
  // die Anfrage ab und verwirft, was noch nicht gespielt ist.
  function tonAus() {
    if (tonAbbruch) { tonAbbruch.abort(); tonAbbruch = null }
    if (ton) { ton.pause(); URL.revokeObjectURL(ton.src); ton = null }
    tonNr = null
  }
  function vorlesen(nr) {
    if (tonNr === nr) { tonAus(); zeichnen(); return }
    tonAus(); tonNr = nr; zeichnen()
    var abbruch = new AbortController(); tonAbbruch = abbruch
    var g = gid, teile = null, naechster = null
    function holen(i) {
      return api('/api/vorlesen', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ gid: g, nr: nr, teil: i }), signal: abbruch.signal })
        .then(function (r) {
          if (!r.ok) return r.json().then(function (d) { throw new Error(d.fehler || 'Vorlesen ging nicht.') })
          teile = +(r.headers.get('X-Teile') || 1); return r.blob()
        })
    }
    function fertig() { if (tonNr === nr) { tonAus(); zeichnen() } }
    function spielen(i, b) {
      if (tonNr !== nr || abbruch.signal.aborted) return
      if (i + 1 < teile) { naechster = holen(i + 1); naechster.catch(function () {}) } else naechster = null
      if (ton) URL.revokeObjectURL(ton.src)
      ton = new Audio(URL.createObjectURL(b))
      ton.addEventListener('ended', function () {
        if (tonNr !== nr) return
        if (!naechster) return fertig()
        naechster.then(function (b2) { spielen(i + 1, b2) }).catch(fehler)
      })
      ton.play().catch(fehler)
    }
    function fehler(err) { if (err && err.name !== 'AbortError') { hinweis(err.message, true); fertig() } }
    holen(0).then(function (b) { spielen(0, b) }).catch(fehler)
  }

  // ---------- Mikrofon (nur mit HTTPS) — Ton wird auf dem Mac erkannt (Whisper) ----------
  function wav(samples, rate) {
    var n = samples.length, buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf)
    function s(o, t) { for (var i = 0; i < t.length; i++) v.setUint8(o + i, t.charCodeAt(i)) }
    s(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); s(8, 'WAVE'); s(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true)
    v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true)
    s(36, 'data'); v.setUint32(40, n * 2, true)
    for (var i = 0; i < n; i++) { var x = Math.max(-1, Math.min(1, samples[i])); v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true) }
    return new Uint8Array(buf)
  }
  function zuWav(blob) {
    var AC = window.AudioContext || window.webkitAudioContext
    return blob.arrayBuffer().then(function (roh) {
      var ctx = new AC()
      return new Promise(function (ok, err) { var p = ctx.decodeAudioData(roh, ok, err); if (p && p.then) p.then(ok, err) })
        .finally(function () { if (ctx.close) ctx.close() })
    }).then(function (audio) {
      var rate = 16000, off
      try { off = new OfflineAudioContext(1, Math.max(1, Math.ceil(audio.duration * rate)), rate) } catch (e) { rate = audio.sampleRate; off = new OfflineAudioContext(1, audio.length, rate) }
      var q = off.createBufferSource(); q.buffer = audio; q.connect(off.destination); q.start()
      return off.startRendering().then(function (g) { return wav(g.getChannelData(0), rate) })
    })
  }
  $('#mikro').addEventListener('click', function () {
    var knopf = $('#mikro')
    if (aufnahme) {
      var a = aufnahme; aufnahme = null; knopf.classList.remove('aufnahme'); hinweis('erkenne Sprache …')
      a.rec.addEventListener('stop', function () {
        a.stream.getTracks().forEach(function (t) { t.stop() })
        zuWav(new Blob(a.teile, { type: a.rec.mimeType || 'audio/webm' }))
          .then(function (daten) { return api('/api/hoeren', { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: daten }) })
          .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.fehler || 'Erkennen ging nicht.'); return d }) })
          .then(function (d) { hinweis(''); feld.value = (feld.value.trim() ? feld.value.trim() + ' ' : '') + (d.text || '').trim(); hoehe(); feld.focus() })
          .catch(function (err) { hinweis(err.message, true) })
      })
      a.rec.stop(); return
    }
    navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } }).then(function (stream) {
      var rec = new MediaRecorder(stream), teile = []
      rec.addEventListener('dataavailable', function (e) { if (e.data && e.data.size) teile.push(e.data) })
      rec.start(250); aufnahme = { rec: rec, stream: stream, teile: teile }
      knopf.classList.add('aufnahme'); hinweis('Aufnahme läuft — fertig gesprochen? Noch einmal auf das Mikrofon tippen.')
    }).catch(function (e) { hinweis(e && e.name === 'NotAllowedError' ? 'Das Mikrofon ist nicht freigegeben — im Browser erlauben.' : 'Aufnahme nicht möglich.', true) })
  })

  function laden() {
    fetch('/api/stand', { credentials: 'same-origin' }).then(function (r) { return r.json() }).then(function (d) {
      stand = d
      if (!d.angemeldet && d.anmeldung !== 'ohne') zeigeAnmelden(); else zeigeChat()
    }).catch(function () { document.body.textContent = 'Protokoll KI ist nicht erreichbar.' })
  }
  laden()
})()
</script>
</body></html>
"""


def seite(nonce: str) -> str:
    hell, dunkel = _farben_css()
    return (SEITE.replace("__NAVCSS__", NAV_CSS).replace("__NAV__", nav_html("chat")).replace("__NONCE__", nonce)
            .replace("__HELL__", hell).replace("__DUNKEL__", dunkel))


EINRICHTEN = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark"><title>Protokoll KI · Einrichten</title>
<style>
:root{__HELL__}@media (prefers-color-scheme: dark){:root{__DUNKEL__}}
body{background:var(--bg);color:var(--text);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;margin:0;padding:24px 16px}
.karte{max-width:560px;margin:0 auto;background:var(--flaeche);border:1px solid var(--linie);border-radius:14px;padding:22px 24px}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:18px 0 6px}.klein{font-size:13px;color:var(--leise)}
ol{padding-left:20px;margin:6px 0}li{margin:4px 0}
a.knopf{display:inline-block;background:var(--primaer);color:var(--primaer-text);border-radius:8px;padding:9px 16px;text-decoration:none;font-weight:600;margin:4px 0}
a{color:var(--primaer)}code{font-family:ui-monospace,Menlo,monospace;font-size:13px;overflow-wrap:anywhere}
</style></head><body><div class="karte">
<h1>Protokoll KI · Browser-Zugang einrichten</h1>
<p class="klein">Der Browser-Zugang auf __RECHNER__ ist verschlüsselt (HTTPS) — mit einem eigenen Zertifikat dieses Macs. Damit das Gerät ihr
vertraut (und Mikrofon und Kamera gehen), einmal das Zertifikat übernehmen.</p>
<h2>iPhone / iPad</h2>
<ol><li><a class="knopf" href="/profil.mobileconfig">Profil laden</a> — „Zulassen“ tippen.</li>
<li>Einstellungen → „Profil geladen“ → Installieren.</li>
<li>Einstellungen → Allgemein → Info → Zertifikatsvertrauenseinstellungen → „Protokoll KI“ einschalten.</li>
<li>Protokoll KI öffnen: <a href="__ZIEL__"><code>__ZIEL__</code></a></li></ol>
<h2>Mac / Windows / Android</h2>
<ol><li><a href="/zertifikat.cer">Zertifikat laden</a> und öffnen — Mac: in der Schlüsselbundverwaltung „Immer vertrauen“; Windows:
„Vertrauenswürdige Stammzertifizierungsstellen“; Android: Einstellungen → Sicherheit → Zertifikat installieren (CA).</li>
<li>Oder einfach die Warnung im Browser einmal bestätigen (dann geht das Mikrofon je nach Browser nicht).</li>
<li>Protokoll KI öffnen: <a href="__ZIEL__"><code>__ZIEL__</code></a></li></ol>
<p class="klein">Das Zertifikat gilt nur für Namen auf „.local“ und Adressen im eigenen Netz — fremde Seiten kann es nicht bestätigen.</p>
</div></body></html>
"""


def einrichten_seite(ziel: str, rechner: str) -> str:
    import html
    hell, dunkel = _farben_css()
    return (EINRICHTEN.replace("__HELL__", hell).replace("__DUNKEL__", dunkel).replace("__ZIEL__", html.escape(ziel))
            .replace("__RECHNER__", html.escape(rechner)))


# ---------- Handy-Scan (nachgebildet nach dem Beleg-Scanner AmDocScan.vue in KAI) ----------
GEMEINSAM_CSS = r"""
:root{__HELL__;--schrift:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Roboto,Arial,sans-serif}
@media (prefers-color-scheme: dark){:root{__DUNKEL__}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 var(--schrift)}
a{color:var(--primaer)}.klein{font-size:12.5px;color:var(--leise)}[hidden]{display:none!important}
.rahmen{display:grid;grid-template-columns:214px minmax(0,1fr);min-height:100vh;min-height:100dvh}
.seitenleiste{background:var(--leiste);border-right:1px solid var(--linie);padding:18px 8px 10px}
.inhalt{min-width:0}
@media (max-width:700px){.rahmen{grid-template-columns:1fr}
 .seitenleiste{border-right:0;border-bottom:1px solid var(--linie);padding:10px max(8px,env(safe-area-inset-left)) 8px;display:flex;align-items:center;gap:6px;flex-wrap:wrap}
 .seitenleiste .marke-zeile{padding:0 8px 0 4px}.seitenleiste .nav{flex-direction:row;flex-wrap:wrap}}
__NAVCSS__
.knopf{border:1px solid var(--linie-stark);background:var(--flaeche);border-radius:9px;padding:9px 14px;font:inherit;color:inherit;cursor:pointer}
.knopf.prim{background:var(--primaer);border-color:var(--primaer);color:var(--primaer-text);font-weight:600}
.knopf:disabled{opacity:.5}.fehler{color:var(--rot)}
input,select,textarea{font:inherit;color:var(--text);background:var(--flaeche);border:1px solid var(--linie-stark);border-radius:8px;padding:8px 10px;width:100%}
"""

SCAN = r"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="color-scheme" content="light dark">
<title>Protokoll KI · Scannen</title><style>__CSS__
.wrap{max-width:720px;margin:0 auto;padding:12px}
.cam{position:relative;background:#000;border-radius:12px;overflow:hidden}
.cam video,.cam img{display:block;width:100%;height:auto}
.cam svg{position:absolute;inset:0;width:100%;height:100%}
.cam polygon{fill:rgba(31,110,92,.18);stroke:#f0b429;stroke-width:3}.cam polygon.gut{stroke:#2ecc71}
.status{position:absolute;left:10px;top:10px;right:10px;width:fit-content;background:rgba(0,0,0,.6);color:#fff;border-radius:20px;padding:4px 12px;font-size:13px}
.ecke{fill:#fff;stroke:var(--primaer);stroke-width:3}
.leiste{display:flex;gap:10px;align-items:center;justify-content:center;flex-wrap:wrap;margin:12px 0}
.ausl{width:72px;height:72px;border-radius:50%;border:5px solid var(--primaer);background:#fff;cursor:pointer}
.seiten{display:flex;gap:6px;overflow-x:auto;padding:6px 0}.seiten img{height:70px;border:1px solid var(--linie);border-radius:4px}
.regler label{display:block;font-size:13px;margin:6px 0}.regler input[type=range]{width:100%;padding:0}
canvas{max-width:100%;display:block;margin:0 auto;border-radius:8px}
.lupe{position:absolute;width:110px;height:110px;border-radius:50%;border:3px solid #fff;box-shadow:0 2px 10px rgba(0,0,0,.5);background-repeat:no-repeat;pointer-events:none}
</style></head><body>
<div class="rahmen"><aside class="seitenleiste">__NAV_SCAN__</aside><main class="inhalt">
<div class="wrap">
<p id="anmelden" class="fehler" hidden>Bitte zuerst <a href="/">anmelden</a>.</p>
<div id="kamera">
  <div class="cam"><video id="video" playsinline muted></video><svg id="ov" preserveAspectRatio="none"><polygon id="poly"></polygon></svg>
  <span class="status" id="status">Suche Blatt …</span></div>
  <div class="leiste"><label class="klein"><input type="checkbox" id="auto" checked style="width:auto"> Automatisch auslösen</label>
  <button class="ausl" id="ausloesen" aria-label="Seite aufnehmen"></button>
  <button class="knopf prim" id="senden" disabled>Fertig – senden (0)</button></div>
  <div class="leiste"><label class="knopf" id="dateiKnopf">Foto mit der Kamera-App<input type="file" id="datei" accept="image/*" capture="environment" hidden></label></div>
</div>
<div id="zuschnitt" hidden>
  <p class="klein">Ecken ziehen, bis der Rahmen am Blatt sitzt.</p>
  <div class="cam" id="zwrap"><img id="foto" alt="Aufnahme"><svg id="zov"></svg><div class="lupe" id="lupe" hidden></div></div>
  <div class="leiste"><button class="knopf" id="nochmal">Neu aufnehmen</button><button class="knopf prim" id="zuschneiden">Zuschneiden</button></div>
</div>
<div id="bearbeiten" hidden>
  <canvas id="vorschau"></canvas>
  <div class="regler"><label>Helligkeit <input type="range" id="hell" min="-50" max="50" value="0"></label>
  <label>Kontrast <input type="range" id="kontrast" min="-50" max="80" value="0"></label>
  <label><input type="checkbox" id="sw" style="width:auto"> Schwarz-Weiß</label></div>
  <div class="leiste"><button class="knopf" id="drehen">Drehen ↻</button><button class="knopf" id="zurueck">Zurück zum Zuschnitt</button>
  <button class="knopf prim" id="uebernehmen">Seite übernehmen</button></div>
</div>
<div id="fertig" hidden><p><b>✓ Gesendet</b></p><p id="fertigtext"></p><button class="knopf prim" id="naechstes">Nächstes Dokument</button></div>
<div class="seiten" id="seiten"></div>
<p class="klein">„Fertig – senden“: alle Seiten werden <b>ein</b> PDF und kommen auf dem Mac in den Eingang „Handy-Scans“ (Ordner „handy-scans“ im App-Ordner, zu sehen unter <i>Ablage</i>). Die Texterkennung macht der Mac.</p>
<p class="fehler" id="fehler"></p>
</div>
</main></div>
<script nonce="__NONCE__">window.Module={onRuntimeInitialized:function(){window.__cvBereit=true}}</script>
<script nonce="__NONCE__">
// OpenCV laden wie in KAI (opencv-laden.js): die Fassung meldet Bereitschaft je nach Browser über Module.onRuntimeInitialized, cv.Mat
// oder cv.then – alle Wege abdecken (Peter 17.12.: am iPhone blieb es bei „Suche Blatt …“, nichts wurde gefunden).
window.__cvStand='laedt';window.Module=window.Module||{};(function(){var vorher=window.Module.onRuntimeInitialized
 function ok(){window.__cvStand='bereit'}window.Module.onRuntimeInitialized=function(){try{vorher&&vorher()}catch(e){}ok()}
 var s=document.createElement('script');s.nonce='__NONCE__';s.src='/opencv.js';s.async=true;s.onerror=function(){window.__cvStand='fehler'};document.head.appendChild(s)
 var t0=Date.now();(function poll(){if(window.__cvStand!=='laedt')return;if(window.cv&&window.cv.Mat)return ok()
  if(window.cv&&typeof window.cv.then==='function'){window.cv.then(function(m){if(m&&m.Mat)window.cv=m;ok()},function(){});return}
  if(Date.now()-t0>45000){window.__cvStand='fehler';return}setTimeout(poll,250)})()})()
</script>
<script nonce="__NONCE__">
(function(){
var ohne=0, $=function(i){return document.getElementById(i)}, seiten=[], stream=null, timer=null, stabil=0, quad=null, gut=false, aw=400, ah=300
var bildW=0, bildH=0, ecken=[], drehung=0, ziehe=-1, zbild=null, zw=0, zh=0, versatz={x:0,y:0}
function zeige(id){['kamera','zuschnitt','bearbeiten','fertig'].forEach(function(x){$(x).hidden=(x!==id)})}
function api(pfad,daten){return fetch(pfad,{method:'POST',headers:{'Content-Type':'application/json','X-KAI-KI':'1'},body:JSON.stringify(daten),credentials:'same-origin'}).then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.fehler||r.status);return j})})}
function cvDa(){return !!(window.cv&&window.cv.Mat)}
// Größtes Viereck (Grundlage findDocumentQuad in KAI). Zwei Stufen (Peter 17.12.: am iPhone wurde nichts gefunden): 1) wie KAI
// (Canny 50/150), 2) feinere Kanten (25/75) + Lücken schließen. Je Kontur die konvexe Hülle, Ecken mit wachsender Toleranz, bis es 4 sind.
function finde(canvas){var cv=window.cv,src=cv.imread(canvas),g=new cv.Mat();cv.cvtColor(src,g,cv.COLOR_RGBA2GRAY);cv.GaussianBlur(g,g,new cv.Size(5,5),0)
 var fl=src.rows*src.cols,best=null,bestA=0
 function pruefe(bin){var c=new cv.MatVector(),h=new cv.Mat();cv.findContours(bin,c,h,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)
  for(var i=0;i<c.size();i++){var cnt=c.get(i);if(Math.abs(cv.contourArea(cnt))<fl*0.12){cnt.delete();continue}
   var hull=new cv.Mat();cv.convexHull(cnt,hull,false,true);var peri=cv.arcLength(hull,true)
   for(var eps=0.02;eps<=0.081;eps+=0.01){var ap=new cv.Mat();cv.approxPolyDP(hull,ap,eps*peri,true)
    if(ap.rows===4){var a=Math.abs(cv.contourArea(ap));if(a>fl*0.2&&a<fl*0.97&&a>bestA){if(best)best.delete();best=ap;bestA=a}else ap.delete();break}ap.delete()}
   hull.delete();cnt.delete()}c.delete();h.delete()}
 var k5=cv.Mat.ones(5,5,cv.CV_8U),k9=cv.Mat.ones(9,9,cv.CV_8U),e=new cv.Mat()
 cv.Canny(g,e,50,150);cv.dilate(e,e,k5);pruefe(e)
 if(!best){cv.Canny(g,e,25,75);cv.morphologyEx(e,e,cv.MORPH_CLOSE,k9);cv.dilate(e,e,k5);pruefe(e)}
 e.delete();k5.delete();k9.delete();g.delete();src.delete();if(!best)return null
 var p=[];for(var j=0;j<4;j++)p.push({x:best.data32S[j*2],y:best.data32S[j*2+1]});best.delete()
 var s=function(q){return q.x+q.y},d=function(q){return q.y-q.x},mi=function(f){return p.reduce(function(a,b){return f(b)<f(a)?b:a})},ma=function(f){return p.reduce(function(a,b){return f(b)>f(a)?b:a})}
 return{tl:mi(s),br:ma(s),tr:mi(d),bl:ma(d),anteil:bestA/fl}}
function start(){$('fehler').textContent='';zeige('kamera')
 navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'},width:{ideal:1920},height:{ideal:1080}},audio:false}).then(function(s){stream=s;$('video').srcObject=s;return $('video').play()}).then(function(){passen();timer=setInterval(analyse,200)})
 .catch(function(e){$('fehler').textContent='Live-Kamera nicht verfügbar ('+(e.message||e.name)+') – dafür muss die Seite über HTTPS geöffnet sein. Einfach „Foto mit der Kamera-App“ nehmen, das geht immer.';$('dateiKnopf').classList.add('prim')})}
// Rückfall ohne HTTPS (Protokoll KI 0.1.2): Foto über die Kamera-App des Handys, danach derselbe Zuschnitt
$('datei').onchange=function(){var f=this.files&&this.files[0];this.value='';if(!f)return;stopp();$('fehler').textContent=''
 var img=new Image();img.onload=function(){var s=Math.min(1,2400/Math.max(img.naturalWidth,img.naturalHeight)),c=document.createElement('canvas')
  c.width=Math.round(img.naturalWidth*s);c.height=Math.round(img.naturalHeight*s);c.getContext('2d').drawImage(img,0,0,c.width,c.height);bildW=c.width;bildH=c.height;URL.revokeObjectURL(img.src)
  var q=null;if(cvDa()){var k=document.createElement('canvas');k.width=400;k.height=Math.round(bildH*400/bildW);k.getContext('2d').drawImage(c,0,0,k.width,k.height);try{q=finde(k)}catch(e){q=null}}
  var fk=bildW/400,mx=bildW*0.08,my=bildH*0.08
  ecken=q?['tl','tr','br','bl'].map(function(n){return{x:q[n].x*fk,y:q[n].y*fk}}):[{x:mx,y:my},{x:bildW-mx,y:my},{x:bildW-mx,y:bildH-my},{x:mx,y:bildH-my}]
  zeige('zuschnitt');$('foto').onload=zeichneEcken;$('foto').src=c.toDataURL('image/jpeg',0.92)}
 img.onerror=function(){$('fehler').textContent='Das Foto ließ sich nicht lesen.'};img.src=URL.createObjectURL(f)}
// Kamerabild so groß, dass Auslöser und „Fertig – senden“ ohne Scrollen darunter passen (Peter 17.12.: keine Knöpfe zu sehen)
function passen(){var v=$('video'),cam=v.parentNode;if(!v.videoWidth)return;var frei=Math.max(220,(window.visualViewport?visualViewport.height:innerHeight)-cam.getBoundingClientRect().top-window.scrollY*0-190)
 cam.style.maxWidth=Math.round(frei*v.videoWidth/v.videoHeight)+'px';cam.style.margin='0 auto'}
window.addEventListener('resize',passen)
function stopp(){if(timer){clearInterval(timer);timer=null}if(stream){stream.getTracks().forEach(function(t){t.stop()});stream=null}}
var ac=document.createElement('canvas')
function analyse(){var v=$('video');if(!v.videoWidth)return;if(!cvDa()){$('status').textContent=window.__cvStand==='fehler'?'Keine Kantenerkennung – mit dem runden Knopf aufnehmen':'Kantenerkennung lädt …';return}aw=400;ah=Math.round(v.videoHeight*aw/v.videoWidth);ac.width=aw;ac.height=ah
 ac.getContext('2d').drawImage(v,0,0,aw,ah);try{quad=finde(ac)}catch(e){quad=null}gut=!!quad&&quad.anteil>0.3
 $('ov').setAttribute('viewBox','0 0 '+aw+' '+ah);$('poly').setAttribute('points',quad?[quad.tl,quad.tr,quad.br,quad.bl].map(function(p){return p.x+','+p.y}).join(' '):'')
 if(!gut)ohne++;else ohne=0
 $('poly').setAttribute('class',gut?'gut':'');$('status').textContent=gut?'Blatt erkannt – ruhig halten':ohne>20?'Kein Rand erkannt – dunkle Unterlage hilft. Oder mit dem runden Knopf aufnehmen und die Ecken ziehen.':'Suche Blatt …'
 if($('auto').checked&&gut){stabil++;if(stabil>=2)aufnehmen()}else if(!gut)stabil=Math.max(0,stabil-1)}
function aufnehmen(){var v=$('video');if(!v.videoWidth)return;var live=quad&&gut?{q:quad,w:aw}:null;stopp();stabil=0
 bildW=v.videoWidth;bildH=v.videoHeight;var c=document.createElement('canvas');c.width=bildW;c.height=bildH;c.getContext('2d').drawImage(v,0,0)
 $('foto').src=c.toDataURL('image/jpeg',0.92)
 if(live){var f=bildW/live.w;ecken=['tl','tr','br','bl'].map(function(n){return{x:live.q[n].x*f,y:live.q[n].y*f}})}
 else{var mx=bildW*0.08,my=bildH*0.08;ecken=[{x:mx,y:my},{x:bildW-mx,y:my},{x:bildW-mx,y:bildH-my},{x:mx,y:bildH-my}]}
 zeige('zuschnitt');$('foto').onload=zeichneEcken}
function anz(p){var r=$('foto').getBoundingClientRect();return{x:p.x*r.width/bildW,y:p.y*r.height/bildH}}
function zeichneEcken(){var r=$('foto').getBoundingClientRect(),o=$('zov');o.setAttribute('viewBox','0 0 '+r.width+' '+r.height)
 var pts=ecken.map(anz);o.innerHTML='<polygon class="gut" points="'+pts.map(function(p){return p.x+','+p.y}).join(' ')+'" style="fill:rgba(31,110,92,.15);stroke:#2ecc71;stroke-width:2"></polygon>'+pts.map(function(p){return '<circle class="ecke" cx="'+p.x+'" cy="'+p.y+'" r="13"></circle>'}).join('')}
$('zwrap').addEventListener('pointerdown',function(ev){var r=$('foto').getBoundingClientRect(),px=ev.clientX-r.left,py=ev.clientY-r.top,best=-1,bd=60
 ecken.forEach(function(p,i){var a=anz(p),d=Math.hypot(a.x-px,a.y-py);if(d<bd){bd=d;best=i}});if(best<0)return;var a=anz(ecken[best]);versatz={x:a.x-px,y:a.y-py};ziehe=best
 ev.currentTarget.setPointerCapture(ev.pointerId);ev.preventDefault()})
$('zwrap').addEventListener('pointermove',function(ev){if(ziehe<0)return;var r=$('foto').getBoundingClientRect()
 var ax=Math.min(Math.max(ev.clientX-r.left+versatz.x,0),r.width),ay=Math.min(Math.max(ev.clientY-r.top+versatz.y,0),r.height)
 ecken[ziehe]={x:ax*bildW/r.width,y:ay*bildH/r.height};zeichneEcken();var l=$('lupe');l.hidden=false
 l.style.left=Math.min(Math.max(ax-55,0),r.width-110)+'px';l.style.top=(ay-140>=0?ay-140:ay+30)+'px';l.style.backgroundImage='url('+$('foto').src+')'
 l.style.backgroundSize=(r.width*2.5)+'px '+(r.height*2.5)+'px';l.style.backgroundPosition=(-(ax*2.5-55))+'px '+(-(ay*2.5-55))+'px'})
function los(){ziehe=-1;$('lupe').hidden=true}
$('zwrap').addEventListener('pointerup',los);$('zwrap').addEventListener('pointercancel',los)
// Perspektivische Entzerrung (Heckbert) — wie zuschneiden() in KAI
function zuschneiden(){var P0=ecken[0],P1=ecken[1],P2=ecken[2],P3=ecken[3],k=function(a,b){return Math.hypot(a.x-b.x,a.y-b.y)}
 var oW=Math.round((k(P0,P1)+k(P3,P2))/2),oH=Math.round((k(P0,P3)+k(P1,P2))/2),sk=Math.min(1,2000/Math.max(oW,oH));oW=Math.max(8,Math.round(oW*sk));oH=Math.max(8,Math.round(oH*sk))
 var x0=P0.x,y0=P0.y,x1=P1.x,y1=P1.y,x2=P2.x,y2=P2.y,x3=P3.x,y3=P3.y,dx1=x1-x2,dx2=x3-x2,dx3=x0-x1+x2-x3,dy1=y1-y2,dy2=y3-y2,dy3=y0-y1+y2-y3
 var n=dx1*dy2-dx2*dy1||1e-9,g=(dx3*dy2-dx2*dy3)/n,h=(dx1*dy3-dx3*dy1)/n,a=x1-x0+g*x1,b=x3-x0+h*x3,c=x0,d=y1-y0+g*y1,e=y3-y0+h*y3,f=y0
 var q=document.createElement('canvas');q.width=bildW;q.height=bildH;var qc=q.getContext('2d');qc.drawImage($('foto'),0,0,bildW,bildH);var sd=qc.getImageData(0,0,bildW,bildH).data
 var o=document.createElement('canvas');o.width=oW;o.height=oH;var oc=o.getContext('2d'),zi=oc.createImageData(oW,oH),zd=zi.data
 for(var oy=0;oy<oH;oy++){var vv=(oy+.5)/oH;for(var ox=0;ox<oW;ox++){var uu=(ox+.5)/oW,ww=g*uu+h*vv+1,sx=Math.min(Math.max((a*uu+b*vv+c)/ww,0),bildW-1),sy=Math.min(Math.max((d*uu+e*vv+f)/ww,0),bildH-1)
  var xi=Math.floor(sx),yi=Math.floor(sy),xj=Math.min(xi+1,bildW-1),yj=Math.min(yi+1,bildH-1),fx=sx-xi,fy=sy-yi,oi=(oy*oW+ox)*4
  for(var t=0;t<3;t++){var p00=sd[(yi*bildW+xi)*4+t],p10=sd[(yi*bildW+xj)*4+t],p01=sd[(yj*bildW+xi)*4+t],p11=sd[(yj*bildW+xj)*4+t];zd[oi+t]=(p00*(1-fx)+p10*fx)*(1-fy)+(p01*(1-fx)+p11*fx)*fy}zd[oi+3]=255}}
 oc.putImageData(zi,0,0);zw=oW;zh=oH;drehung=0;$('hell').value=0;$('kontrast').value=0;$('sw').checked=false
 zbild=new Image();zbild.onload=vorschau;zbild.src=o.toDataURL('image/jpeg',0.95);zeige('bearbeiten')}
function vorschau(){var cv=$('vorschau'),r=((drehung%360)+360)%360,quer=r===90||r===270;cv.width=quer?zh:zw;cv.height=quer?zw:zh;var x=cv.getContext('2d')
 x.save();x.filter='brightness('+(100+ +$('hell').value)+'%) contrast('+(100+ +$('kontrast').value)+'%)'+($('sw').checked?' grayscale(100%)':'')
 x.translate(cv.width/2,cv.height/2);x.rotate(r*Math.PI/180);x.drawImage(zbild,-zw/2,-zh/2,zw,zh);x.restore()}
['hell','kontrast','sw'].forEach(function(i){$(i).addEventListener('input',vorschau)})
function seitenZeigen(){$('seiten').innerHTML=seiten.map(function(s){return '<img src="'+s+'" alt="Seite">'}).join('');$('senden').disabled=!seiten.length;$('senden').textContent='Fertig – senden ('+seiten.length+')'}
$('ausloesen').onclick=aufnehmen;$('nochmal').onclick=start;$('zuschneiden').onclick=zuschneiden;$('zurueck').onclick=function(){zeige('zuschnitt');zeichneEcken()}
$('drehen').onclick=function(){drehung=(drehung+90)%360;vorschau()}
$('uebernehmen').onclick=function(){seiten.push($('vorschau').toDataURL('image/jpeg',0.88));seitenZeigen();start()}
$('senden').onclick=function(){stopp();$('senden').disabled=true;$('senden').textContent='Wird gesendet …'
 api('/api/scan',{seiten:seiten}).then(function(j){$('fertigtext').textContent=j.seiten+' Seiten an „Handy-Scans“. Die App liest sie jetzt – danach steht der Vorschlag unter Ablage.';seiten=[];seitenZeigen();zeige('fertig')})
 .catch(function(e){$('fehler').textContent='Senden ging nicht: '+e.message;$('senden').disabled=false;seitenZeigen()})}
$('naechstes').onclick=start
fetch('/api/stand',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(d){if(!d.angemeldet&&d.anmeldung!=='ohne'){$('anmelden').hidden=false;$('kamera').hidden=true}else start()})
})()
</script></body></html>
"""

PROTOKOLLE = r"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark">
<title>Protokoll KI · Protokolle</title><style>__CSS__
.wrap{max-width:900px;margin:0 auto;padding:14px}.karte{background:var(--flaeche);border:1px solid var(--linie);border-radius:12px;padding:14px;margin:12px 0}
table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:6px;border-bottom:1px solid var(--linie);font-size:14px}
tr.klick{cursor:pointer}.pill{border-radius:20px;padding:1px 9px;font-size:12px}.frei{background:#d9f2e6;color:#0b6e4f}.ent{background:#fff3b0;color:#7a5512}
.raster{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}label{font-size:13px}
.blatt{background:#fff;color:#222;border-radius:8px;padding:16px;overflow-x:auto}
</style></head><body>
<div class="rahmen"><aside class="seitenleiste">__NAV_PROTOKOLLE__</aside><main class="inhalt">
<div class="wrap">
<p id="anmelden" class="fehler" hidden>Bitte zuerst <a href="/">anmelden</a>.</p>
<div id="liste"><div class="karte"><b>Neues Protokoll</b>
 <div class="raster" style="margin-top:8px"><label>Vorlage<select id="vorlage"></select></label><label>Datum<input type="date" id="datum"></label>
 <label>Titel<input id="titel" placeholder="z. B. Begehung Steg 3"></label><label>Art / Ort<input id="ort" placeholder="Teams, Vor Ort, Telefon"></label></div>
 <label>Teilnehmer (Komma getrennt)<input id="teil"></label>
 <div class="karte" id="aufn" hidden style="margin:10px 0"><b>Besprechung aufnehmen</b>
  <p class="klein">Mit dem Mikrofon dieses Geräts. Der Mac schreibt den Ton danach ab (Whisper), dann wird der Ton gelöscht.
   <span id="aufohnepc">Den Ton anderer Programme (z. B. Teams auf diesem Gerät) nimmt der Browser nicht mit – dafür die App am Mac nehmen.</span>
   <span id="aufmitpc" hidden>Teams-Gespräch an diesem PC: „Mikrofon + Ton dieses PCs“ – beim Freigeben den ganzen Bildschirm wählen und „Systemaudio teilen“ anhaken.</span></p>
  <label style="display:flex;gap:8px;align-items:flex-start"><input type="checkbox" id="zust" style="width:auto;margin-top:3px">
   <span>Alle Teilnehmer wurden informiert und sind mit der Aufnahme einverstanden (§ 201 StGB).</span></label>
  <p><button class="knopf prim" id="aufstart" type="button" disabled>● Aufnahme starten</button>
   <button class="knopf" id="aufpc" type="button" disabled hidden title="Nimmt zusätzlich den Ton dieses PCs auf (z. B. die anderen in Teams). Beim Freigeben „Systemaudio teilen“ anhaken.">● Mikrofon + Ton dieses PCs</button>
   <button class="knopf" id="aufstopp" type="button" hidden>■ Beenden und abschreiben</button>
   <button class="knopf" id="aufweg" type="button" hidden>Verwerfen</button>
   <span class="klein" id="aufzeit"></span></p>
  <p class="klein" id="aufhinweis"></p></div>
 <label>Notizen / Abschrift<textarea id="text" rows="7" placeholder="Notizen eintippen oder diktieren (iPhone: 🎤 auf der Tastatur · Windows: Windows-Taste + H · Mac: 🎤-Taste F5)"></textarea></label>
 <p><button class="knopf prim" id="erstellen">Entwurf erstellen</button> <span class="klein" id="kis"></span></p></div>
 <div class="karte"><b>Meine Protokolle</b><table><thead><tr><th>Datum</th><th>Titel</th><th>Vorlage</th><th>Stand</th></tr></thead><tbody id="tab"></tbody></table></div></div>
<div id="detail" hidden><p><button class="knopf" id="zurliste">← Zur Liste</button></p>
 <div class="karte" id="luecken"></div><div class="blatt" id="blatt"></div></div>
<p class="fehler" id="fehler"></p></div>
</main></div>
<script nonce="__NONCE__">
(function(){var $=function(i){return document.getElementById(i)},aktuell=null
function api(p,d){return fetch(p,d?{method:'POST',headers:{'Content-Type':'application/json','X-KAI-KI':'1'},body:JSON.stringify(d),credentials:'same-origin'}:{credentials:'same-origin'}).then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.fehler||r.status);return j})})}
function esc(t){return String(t||'').replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function liste(){$('liste').hidden=false;$('detail').hidden=true;api('/api/protokolle').then(function(d){$('tab').innerHTML=d.protokolle.map(function(p){return '<tr class="klick" data-id="'+p.id+'"><td>'+esc(p.datum)+'</td><td>'+esc(p.titel)+'</td><td>'+esc(p.vorlage)+'</td><td><span class="pill '+(p.stand==='freigegeben'?'frei':'ent')+'">'+(p.stand==='freigegeben'?'Freigegeben':'Entwurf')+'</span></td></tr>'}).join('')||'<tr><td colspan="4" class="klein">Noch keine Protokolle.</td></tr>'
 Array.prototype.forEach.call(document.querySelectorAll('tr.klick'),function(r){r.onclick=function(){oeffnen(r.dataset.id)}})})}
function oeffnen(id){aktuell=id;api('/api/protokolle/'+id).then(function(d){$('liste').hidden=true;$('detail').hidden=false;$('blatt').innerHTML=d.html
 var p=d.protokoll,l=d.luecken;if(p.stand==='freigegeben'){$('luecken').innerHTML='<b>Freigegeben · '+esc(p.stempel)+'</b><p class="klein">Das Protokoll ist gesperrt.</p>'+(p.pdf?'<a class="knopf prim" href="/api/protokolle/'+id+'/pdf">PDF laden</a>':'')+d.versand.map(function(v){return '<div class="klein">✓ '+esc(v)+'</div>'}).join('');return}
 $('luecken').innerHTML='<b>Entwurf prüfen</b><p class="klein">Gelb = fehlt, bitte ergänzen. Freigeben geht erst, wenn alles ausgefüllt ist.</p>'+l.map(function(x,i){return '<label>'+esc(x.titel)+(x.feld?' – '+esc(x.feld):'')+(x.zeile!=null?' (Zeile '+(x.zeile+1)+')':'')+'<input data-i="'+i+'"></label>'}).join('')+'<p><button class="knopf prim" id="frei" '+(l.length?'disabled':'')+'>Freigeben und speichern</button></p>'
 Array.prototype.forEach.call(document.querySelectorAll('[data-i]'),function(inp){inp.onchange=function(){var x=l[+inp.dataset.i];api('/api/protokolle/'+id+'/setzen',{abschnitt:x.abschnitt,zeile:x.zeile,feld:x.feld,wert:inp.value}).then(function(){oeffnen(id)}).catch(function(e){$('fehler').textContent=e.message})}})
 var fr=$('frei');if(fr)fr.onclick=function(){api('/api/protokolle/'+id+'/freigeben',{}).then(function(){oeffnen(id)}).catch(function(e){$('fehler').textContent=e.message})}})}
$('zurliste').onclick=liste
$('erstellen').onclick=function(){$('erstellen').disabled=true;$('kis').textContent='Die KI auf dem Mac schreibt den Entwurf …'
 api('/api/protokolle',{vorlage:$('vorlage').value,datum:$('datum').value,titel:$('titel').value,art_ort:$('ort').value,teilnehmer:$('teil').value.split(',').map(function(x){return x.trim()}).filter(Boolean),text:$('text').value})
 .then(function(d){$('kis').textContent='';$('erstellen').disabled=false;oeffnen(d.id)}).catch(function(e){$('kis').textContent='';$('erstellen').disabled=false;$('fehler').textContent=e.message})}
// ---------- Besprechung aufnehmen (0.1.8): Ton als Int16 16 kHz mono, alle 20 s ein Stück an den Mac ----------
var A=null
function aufHinweis(t,f){$('aufhinweis').textContent=t||'';$('aufhinweis').className=f?'fehler':'klein'}
function zeit(s){s=Math.floor(s);return Math.floor(s/60)+':'+('0'+s%60).slice(-2)}
// Ton des PCs (Windows, Chrome/Edge): nur dort gibt der Browser beim „Bildschirm teilen“ den Systemton mit (iPhone/iPad/Mac nicht)
var PC_TON=/Windows/.test(navigator.userAgent)&&/Chrome\/|Edg\//.test(navigator.userAgent)&&!!(navigator.mediaDevices&&navigator.mediaDevices.getDisplayMedia)
if(PC_TON){$('aufpc').hidden=false;$('aufohnepc').hidden=true;$('aufmitpc').hidden=false}
function aufKnoepfe(){var l=!!(A&&A.laeuft);$('aufstart').hidden=l;$('aufpc').hidden=l||!PC_TON;$('aufpc').disabled=l||!$('zust').checked;$('aufstopp').hidden=!l;$('aufweg').hidden=!l;$('zust').disabled=l;$('aufstart').disabled=l||!$('zust').checked}
$('zust').onchange=aufKnoepfe
function rohPost(p,daten){return fetch(p,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-KAI-KI':'1'},body:daten,credentials:'same-origin'}).then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.fehler||r.status);return j})})}
function stueckSenden(){if(!A||A.sendet||!A.puffer.length)return Promise.resolve()
 var n=0;A.puffer.forEach(function(b){n+=b.length});var alles=new Int16Array(n),o=0;A.puffer.forEach(function(b){alles.set(b,o);o+=b.length})
 A.puffer=[];A.sendet=true
 return rohPost('/api/aufnahme/'+A.id+'/teil',alles.buffer).then(function(){A.sendet=false;A.fehlversuche=0},function(e){A.sendet=false;A.puffer.unshift(alles);A.fehlversuche=(A.fehlversuche||0)+1
  aufHinweis('Verbindung zum Mac gestört – die Aufnahme läuft weiter, der Ton wird nachgeschickt. ('+e.message+')',true)})}
function pcTonHolen(){return navigator.mediaDevices.getDisplayMedia({video:true,audio:{echoCancellation:false,noiseSuppression:false},systemAudio:'include'})
 .then(function(s){if(!s.getAudioTracks().length){s.getTracks().forEach(function(t){t.stop()});throw new Error('Kein Ton des PCs – beim Freigeben den ganzen Bildschirm wählen und „Systemaudio teilen“ anhaken.')}return s})}
function aufStarten(mitPc){aufHinweis('');var pc=null;
 (mitPc?pcTonHolen().then(function(s){pc=s}):Promise.resolve()).then(function(){
 return navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}})}).then(function(stream){
  return api('/api/aufnahme',{zustimmung:true}).then(function(d){
   var Ctx=window.AudioContext||window.webkitAudioContext,ctx=new Ctx(),quelle=ctx.createMediaStreamSource(stream),proz=ctx.createScriptProcessor(4096,1,1)
   var pcQuelle=pc?ctx.createMediaStreamSource(new MediaStream(pc.getAudioTracks())):null
   var faktor=ctx.sampleRate/16000,rest=0
   A={id:d.id,stream:stream,pc:pc,ctx:ctx,proz:proz,quelle:quelle,pcQuelle:pcQuelle,puffer:[],laeuft:true,start:Date.now(),sendet:false,sperre:null}
   proz.onaudioprocess=function(ev){if(!A||!A.laeuft)return;var x=ev.inputBuffer.getChannelData(0),n=Math.floor((x.length-rest)/faktor),out=new Int16Array(Math.max(0,n)),i
    for(i=0;i<n;i++){var v=x[Math.floor(rest+i*faktor)];v=v<-1?-1:v>1?1:v;out[i]=v<0?v*32768:v*32767}
    rest=rest+n*faktor-x.length;if(rest<0)rest=0;A.puffer.push(out)}
   quelle.connect(proz);if(pcQuelle)pcQuelle.connect(proz);proz.connect(ctx.destination)   // beide Quellen werden am Eingang zusammengemischt
   if(pc)pc.getTracks().forEach(function(t){t.addEventListener('ended',function(){if(A&&A.laeuft&&A.pc)aufHinweis('Die Freigabe des PCs wurde beendet – ab jetzt nur noch das Mikrofon.',true)})})
   A.takt=setInterval(function(){$('aufzeit').textContent='● '+zeit((Date.now()-A.start)/1000)},1000)
   A.senden=setInterval(stueckSenden,20000)
   if(navigator.wakeLock)navigator.wakeLock.request('screen').then(function(s){if(A)A.sperre=s}).catch(function(){})
   aufHinweis(pc?'Aufnahme läuft – Mikrofon und Ton dieses PCs. Die Seite offen lassen.':'Aufnahme läuft – den Bildschirm anlassen und die Seite offen lassen (gesperrt hört das Handy auf aufzunehmen).');aufKnoepfe()})
   .catch(function(e){stream.getTracks().forEach(function(t){t.stop()});throw e})
 }).catch(function(e){if(pc)pc.getTracks().forEach(function(t){t.stop()})
  if(mitPc&&e&&e.name==='NotAllowedError'&&!pc){aufHinweis('Die Freigabe wurde abgebrochen – keine Aufnahme gestartet.',true);return}
  aufHinweis(e&&e.name==='NotAllowedError'?'Das Mikrofon ist nicht freigegeben – im Browser erlauben.':(e.message||'Aufnahme nicht möglich.'),true)})}
function aufAufhoeren(){if(!A)return;A.laeuft=false;clearInterval(A.takt);clearInterval(A.senden);try{A.quelle.disconnect();if(A.pcQuelle)A.pcQuelle.disconnect();A.proz.disconnect();A.ctx.close()}catch(e){}
 A.stream.getTracks().forEach(function(t){t.stop()});if(A.pc)A.pc.getTracks().forEach(function(t){t.stop()});if(A.sperre)A.sperre.release().catch(function(){})}
function abwarten(id){api('/api/aufnahme/'+id).then(function(d){
  if(d.stand==='fertig'){var t=$('text');t.value=(t.value.trim()?t.value.trim()+'\n\n':'')+(d.text||'').trim();A=null;aufKnoepfe();$('aufzeit').textContent=''
   aufHinweis('Abschrift fertig ('+zeit(d.sekunden)+') – sie steht unten in den Notizen. Jetzt Titel und Teilnehmer ergänzen und „Entwurf erstellen“.');api('/api/aufnahme/'+id).catch(function(){});return}
  if(d.stand==='fehler'){A=null;aufKnoepfe();$('aufzeit').textContent='';aufHinweis(d.fehler+' Der Ton liegt noch auf dem Mac – dort unter Protokolle „Abschrift nachholen“.',true);return}
  aufHinweis((d.info||'Der Mac schreibt ab …')+' ('+zeit(d.sekunden)+' Ton) – die Seite kann offen bleiben.');setTimeout(function(){abwarten(id)},3000)})
 .catch(function(e){aufHinweis('Stand nicht abrufbar ('+e.message+') – erneuter Versuch …',true);setTimeout(function(){abwarten(id)},5000)})}
$('aufstart').onclick=function(){aufStarten(false)};$('aufpc').onclick=function(){aufStarten(true)}
$('aufstopp').onclick=function(){if(!A)return;var id=A.id;aufAufhoeren();$('aufstopp').disabled=true;aufHinweis('Letztes Stück wird geschickt …')
 var versuch=function(n){return stueckSenden().then(function(){if(A.puffer.length&&n<5)return new Promise(function(ok){setTimeout(ok,2000)}).then(function(){return versuch(n+1)})})}
 versuch(0).then(function(){return api('/api/aufnahme/'+id+'/ende',{})}).then(function(){$('aufstopp').disabled=false;$('aufstopp').hidden=true;$('aufweg').hidden=true;abwarten(id)})
 .catch(function(e){$('aufstopp').disabled=false;aufHinweis(e.message,true)})}
$('aufweg').onclick=function(){if(!A)return;if($('aufweg').dataset.sicher!=='1'){$('aufweg').dataset.sicher='1';$('aufweg').textContent='Wirklich verwerfen?';return}
 var id=A.id;aufAufhoeren();A=null;$('aufweg').dataset.sicher='';$('aufweg').textContent='Verwerfen';aufKnoepfe();$('aufzeit').textContent=''
 api('/api/aufnahme/'+id+'/verwerfen',{}).then(function(){aufHinweis('Aufnahme verworfen – nichts gespeichert.')}).catch(function(e){aufHinweis(e.message,true)})}
window.addEventListener('beforeunload',function(e){if(A&&A.laeuft){e.preventDefault();e.returnValue=''}})
$('datum').value=new Date().toISOString().slice(0,10)
fetch('/api/stand',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(d){$('aufn').hidden=!d.mikro;if(!d.angemeldet&&d.anmeldung!=='ohne'){$('anmelden').hidden=false;$('liste').hidden=true;return}
 api('/api/vorlagen').then(function(v){$('vorlage').innerHTML=v.vorlagen.map(function(x){return '<option value="'+x.id+'">'+esc(x.name)+'</option>'}).join('')});liste()})
})()
</script></body></html>
"""


def _mit_css(vorlage: str, nonce: str) -> str:
    hell, dunkel = _farben_css()
    return vorlage.replace("__CSS__", GEMEINSAM_CSS).replace("__NAVCSS__", NAV_CSS).replace("__HELL__", hell).replace("__DUNKEL__", dunkel).replace("__NONCE__", nonce)


def scan_seite(nonce: str) -> str:
    return _mit_css(SCAN.replace("__NAV_SCAN__", nav_html("scan")), nonce)


def protokolle_seite(nonce: str) -> str:
    return _mit_css(PROTOKOLLE.replace("__NAV_PROTOKOLLE__", nav_html("protokolle")), nonce)
