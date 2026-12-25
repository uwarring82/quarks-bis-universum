#!/usr/bin/env python3
"""Deterministischer Offline-Generator mit der Python-Standardbibliothek."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
TITLE = 'Von den Quarks bis an den Rand des Universums'
CSP = "default-src 'none'; img-src 'self'; style-src 'self'; script-src 'self'; frame-src https://www.youtube-nocookie.com; base-uri 'none'; form-action 'none'"
VIDEO_ID = re.compile(r'^[A-Za-z0-9_-]{11}$')

def esc(s):
    return html.escape(str(s), quote=True)

def secure_url(url):
    p = urlsplit(url)
    if p.scheme != 'https' or not p.hostname or p.username or p.password or any(c.isspace() for c in url):
        raise ValueError(f'Unzulässige URL: {url}')
    return url

def external(url, label):
    return f'<a href="{esc(secure_url(url))}" rel="noopener noreferrer">{esc(label)}</a>'

def power(n):
    return '10' + str(n).translate(str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'))

def factor(delta):
    n = abs(delta)
    if n < 6: word = f'{10**n:,}'.replace(',', '.')
    elif n == 6: word = '1 Million'
    elif n < 9: word = f'{10**(n-6)} Millionen'
    elif n == 9: word = '1 Milliarde'
    elif n < 12: word = f'{10**(n-9)} Milliarden'
    else: word = power(n)
    return f'{word}-mal {"größer" if delta > 0 else "kleiner"} ({power(n)})'

def entries(a):
    return [{'id':'start', 'videos':[a['rahmen']['start'], *a['rahmen']['weitere']]}] + a['skalen'] + a['zeitreise'] + a['erzaehler']

def validate_sentences(items, low, high, sources=True):
    if not isinstance(items, list) or not low <= len(items) <= high:
        raise ValueError('Falsche Anzahl Sätze')
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get('satz'), str) or not item['satz'].strip():
            raise ValueError('Satz fehlt')
        refs = item.get('quellen')
        if not isinstance(refs, list) or (sources and not refs and item.get('eigen') is not True):
            raise ValueError('Quellen fehlen')
        for ref in refs:
            if not isinstance(ref.get('name'), str) or not ref['name'].strip():
                raise ValueError('Quellenname fehlt')
            secure_url(ref['url'])
        if sources and refs and all('wikipedia.org' in urlsplit(r['url']).netloc for r in refs):
            raise ValueError('Wikipedia darf nicht allein stehen')

def validate_text(data, entry):
    if data.get('id') != entry['id']: raise ValueError('Text-id stimmt nicht überein')
    validate_sentences(data.get('text'), 3, 6)
    videos = data.get('videos')
    if not isinstance(videos, dict) or set(videos) != set(entry.get('videos', [])):
        raise ValueError('Video-Texte stimmen nicht überein')
    for vid, parts in videos.items():
        if not VIDEO_ID.fullmatch(vid): raise ValueError('Ungültige Video-id')
        validate_sentences(parts.get('inhalt'), 1, 3, False)
        validate_sentences(parts.get('heute'), 1, 3)

def short(name):
    """Kurzer Quellenname für den Fließtext; der volle Name steht im title-Attribut."""
    m = re.fullmatch(r'(?:Video\w+|Upload-Datum) \((.+)\)', name)
    return m.group(1) if m else re.split(r'[,:(]', name)[0].strip() or name

def sources(refs):
    """Quellen eines Satzes; gleiche Kurznamen werden nummeriert."""
    out, seen = [], {}
    for ref in refs:
        label = short(ref['name'])
        seen[label] = seen.get(label, 0)+1
        if seen[label] > 1: label += f' {seen[label]}'
        out.append(f'<a href="{esc(secure_url(ref["url"]))}" title="{esc(ref["name"])}" rel="noopener noreferrer">{esc(label)}</a>')
    return ', '.join(out)

def sentences(items):
    return '<p>'+' '.join(esc(i['satz'])+(' <small class="sources">('+sources(i['quellen'])+')</small>' if i['quellen'] else '') for i in items)+'</p>'

def strip(scales, current=None):
    """Schmale Übersicht aller Zehnerpotenzen; reiner Schmuck, deshalb für Vorleseprogramme verborgen."""
    index = {s['exponent']:i for i,s in enumerate(scales)}
    return '<div class="strip" aria-hidden="true">'+''.join('<span class="'+(f'accent-{index[e]} stop' if e in index else 'gap')+(' here' if e == current else '')+'"></span>' for e in range(-18, 28))+'</div>'

def language(v):
    label = {'de':'Deutsch', 'en':'Englisch', 'ohne':'ohne Sprache', None:'Sprache nicht geprüft'}[v['sprache']]
    subs = []
    for lang, name in [('de','deutsche'), ('en','englische')]:
        value = v['untertitel'].get(lang)
        if value: subs.append(('automatische ' if value == 'automatisch' else '')+name+' Untertitel')
    return label+' · '+(', '.join(subs) if subs else 'keine Untertitel verzeichnet')

def metadata(v):
    return f"{v['kanal']} · {v['laenge_s']//60}:{v['laenge_s']%60:02d} min · {language(v)}"

def title_html(v):
    return f'<span lang="en">{esc(v["titel"])}</span>' if v['titel_sprache'] == 'en' else esc(v['titel'])

ENGLISCHE_WERKE = re.compile('Cosmic View|Cosmic Zoom|A Rough Sketch|Powers of Ten|Cosmic Voyage|The Known Universe')

def work_html(text):
    return ENGLISCHE_WERKE.sub(lambda m: f'<span lang="en">{m.group(0)}</span>', esc(text))

def video(v, parts=None, level=3):
    year = v['jahr'] if v['jahr'] is not None else 'hochgeladen '+v['hochgeladen'][:4]
    cc = '1' if v['sprache'] != 'de' and v['untertitel']['de'] is not None else '0'
    body = f'<article class="video" data-video="{esc(v["id"])}" data-cc="{cc}"><p class="eyebrow">FILM · {esc(year)}</p><h{level} id="titel-{esc(v["id"])}">{title_html(v)}</h{level}><p>{esc(metadata(v))}</p>'
    if v.get('lizenz'): body += '<p>Lizenz: '+esc(v['lizenz'])+'</p>'
    body += f'<div class="video-stage"><div class="placeholder"><span class="play-symbol" aria-hidden="true">▷</span><button hidden class="load-video" id="start-{esc(v["id"])}" aria-labelledby="start-{esc(v["id"])} titel-{esc(v["id"])}" aria-describedby="hinweis-{esc(v["id"])}" data-title="{esc(v["titel"])}">Video laden und abspielen</button><p class="privacy" id="hinweis-{esc(v["id"])}">Beim Abspielen wird das Video von YouTube geladen. Dabei erhält Google deine IP-Adresse und kann Daten auf deinem Gerät speichern.</p></div></div><button hidden class="close-video">Video schließen</button><p>'+external('https://www.youtube.com/watch?v='+v['id'], 'Bei YouTube ansehen')+'</p>'
    if parts: body += sentences(parts['inhalt'])+f'<h{level+1}>Aus heutiger Sicht</h{level+1}>'+sentences(parts['heute'])
    else: body += f'<p>Text folgt.</p><h{level+1}>Aus heutiger Sicht</h{level+1}><p>Text folgt.</p>'
    return body+'</article>'

def page(title, body, description, cls='', aktiv=None):
    nav = [('index.html','Start'), ('skalen.html','Größenreise'), ('zeitreise.html','Zeitreise'), ('erzaehler.html','Erzähler')]
    return f'''<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="{esc(CSP)}"><title>{esc(title)} · {esc(TITLE)}</title><meta name="description" content="{esc(description)}"><link rel="icon" href="bilder/zeichen.svg" type="image/svg+xml"><link rel="stylesheet" href="stil.css"><script src="js/video.js" defer></script></head><body class="{esc(cls)}"><a class="skip" href="#inhalt">Zum Inhalt</a><header><a class="brand" href="index.html">{esc(TITLE)}</a><nav aria-label="Hauptnavigation">{''.join(f'<a href="{url}"'+(' aria-current="page"' if url == aktiv else '')+f'>{label}</a>' for url,label in nav)}</nav></header><main id="inhalt">{body}</main><footer><p>Eine Reise durch die Größenordnungen der Physik.</p><a href="ueber.html">Über das Projekt</a><a href="ueber.html#datenschutz">Datenschutz</a></footer></body></html>
'''

def build(root=ROOT, strict=False):
    src, out = root/'quelle', root/'docs'
    a = json.loads((src/'aufbau.json').read_text(encoding='utf-8'))
    videos = json.loads((src/'videos.json').read_text(encoding='utf-8'))
    for vid, v in videos.items():
        if not VIDEO_ID.fullmatch(vid) or v['id'] != vid: raise ValueError(f'Ungültige Video-id: {vid}')
        secure_url(v['kanal_url'])
        if v.get('titel_sprache') not in ('de', 'en'): raise ValueError(f'Titelsprache fehlt: {vid}')
    ids = [e['id'] for e in entries(a)]
    if len(ids) != len(set(ids)): raise ValueError('Doppelte Seiten-id')
    exponents = [s['exponent'] for s in a['skalen']]
    if any(type(e) is not int for e in exponents) or exponents != sorted(set(exponents)) or not -18 <= exponents[0] <= exponents[-1] <= 27:
        raise ValueError('Exponenten müssen ganzzahlig, eindeutig und aufsteigend zwischen -18 und 27 sein')
    for entry in entries(a):
        if not re.fullmatch('[a-z0-9]+', entry['id']): raise ValueError('Ungültige Seiten-id')
        for vid in entry.get('videos', [])+entry.get('weitere', []):
            if not VIDEO_ID.fullmatch(vid) or vid not in videos: raise ValueError(f'Ungültiger Videoverweis: {vid}')
    texts, missing, invalid = {}, [], []
    for entry in entries(a):
        ident = entry['id']
        path = src/'texte'/f'{ident}.json'
        if not path.exists(): missing.append(ident); continue
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            validate_text(data, entry)
            texts[ident] = data
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            invalid.append(f'{ident}: {exc}')
    if missing: print('Fehlende Texte: '+', '.join(missing))
    if invalid: print('Ungültige Texte: '+'; '.join(invalid))
    if strict and (missing or invalid): raise ValueError('Strenger Build: Texte fehlen oder sind ungültig')
    def prose(ident): return sentences(texts[ident]['text']) if ident in texts else '<p>Text folgt.</p>'
    def films(entry, level=3): return ''.join(video(videos[v], texts.get(entry['id'], {}).get('videos', {}).get(v), level) for v in entry.get('videos', []))
    scales, pages = a['skalen'], {}
    body = f'<p class="eyebrow">VOM KLEINSTEN ZUM GRÖSSTEN</p><h1>{TITLE}</h1>'+prose('start')
    body += f'<a class="primary" href="skala-{scales[0]["id"]}.html">Reise beginnen →</a>'+strip(scales)+'<ul class="ways"><li><a href="skalen.html">Alle Größen</a></li><li><a href="zeitreise.html">Zeitreise: die Zoomfilme seit 1957</a></li><li><a href="erzaehler.html">Erzähler</a></li></ul><h2>Der Film, der den Rahmen gibt</h2>'+video(videos[a['rahmen']['start']], texts.get('start', {}).get('videos', {}).get(a['rahmen']['start']))
    body += '<h2>Weitere Zoomfilme</h2>'+''.join(video(videos[v], texts.get('start', {}).get('videos', {}).get(v)) for v in a['rahmen']['weitere'])
    pages['index.html'] = page('Start', body, 'Mit Videos vom Allerkleinsten bis zum beobachtbaren Universum.', aktiv='index.html')
    by_exp = {s['exponent']:s for s in scales}
    ruler = '<h1>Die Größenreise</h1><p>Jeder Schritt auf dem Maßstab entspricht einem Faktor zehn. Wähle eine Station.</p><ol class="ruler">'
    for exp in range(-18, 28):
        s = by_exp.get(exp)
        if s:
            ruler += f'<li class="accent-{scales.index(s)}"><a href="skala-{s["id"]}.html"><strong>{power(exp)} m</strong> <span>{esc(s["name"])}</span>'+(' <small>noch kein Video</small>' if not s['videos'] else '')+'</a></li>'
        else: ruler += '<li class="tick" aria-hidden="true"></li>'
    pages['skalen.html'] = page('Größenreise', ruler+'</ol>', 'Alle Zehnerpotenzen von 10⁻¹⁸ bis 10²⁷ Metern.', aktiv='skalen.html')
    for i, s in enumerate(scales):
        body = f'<p class="eyebrow">STATION {i+1} VON {len(scales)}</p>{strip(scales, s["exponent"])}<p class="magnitude">{power(s["exponent"])} <span>m</span></p><h1>{esc(s["name"])}</h1>'+prose(s['id'])
        body += films(s, 2) if s['videos'] else '<p class="no-video">Zu dieser Größe haben wir noch kein gutes offizielles Video gefunden.</p>'
        if s['weitere']:
            body += '<h2>Weitere Videos bei YouTube</h2><ul>'+''.join(f'<li lang="{videos[v]["titel_sprache"]}">'+external('https://www.youtube.com/watch?v='+v, videos[v]['titel'])+' <span lang="de">· '+esc(metadata(videos[v]))+'</span></li>' for v in s['weitere'])+'</ul>'
        body += '<nav class="neighbors" aria-label="Nächste Stationen">'
        for j, richtung in [(i-1, '← '), (i+1, '→ ')]:
            if 0 <= j < len(scales):
                t = scales[j]
                body += f'<a class="accent-{j}" href="skala-{t["id"]}.html"><span>{esc(factor(t["exponent"]-s["exponent"]))}</span><strong>{richtung}{esc(t["name"])}</strong></a>'
        body += '<a href="skalen.html"><span>Übersicht</span><strong>Alle Größen</strong></a>'
        pages[f'skala-{s["id"]}.html'] = page(s['name'], body+'</nav>', s['name']+' auf der Größenreise durch die Physik.', f'accent-{i}')
    body = '<h1>Eine Zeitreise der Perspektiven</h1>'
    for s in a['zeitreise']:
        body += f'<section id="{s["id"]}"><p class="eyebrow">{s["jahr"]}</p><h2>{work_html(s["werk"])}</h2>'+prose(s['id'])+(films(s) if s['videos'] else '<p>Kein offizielles Video gefunden.</p>')+'</section>'
    pages['zeitreise.html'] = page('Zeitreise', body, 'Sieben Stationen der Reise durch die Größenordnungen.', aktiv='zeitreise.html')
    body = '<h1>Menschen, die erklären</h1>'
    for s in a['erzaehler']:
        body += f'<section id="{s["id"]}"><h2>{esc(s["name"])}</h2>'+prose(s['id'])+films(s)
        if s.get('links'): body += '<h3>Mehr bei den Anbietern</h3><ul>'+''.join('<li>'+external(l['url'], l['text'])+'</li>' for l in s['links'])+'</ul>'
        if s['id'] == 'lesch': body += '<h3>Videos mit „Terra X Lesch &amp; Co“ auf der Größenreise</h3><ul>'+''.join(f'<li><a href="skala-{t["id"]}.html">{esc(t["name"])}</a></li>' for t in scales if any(videos[v]['kanal']=='Terra X Lesch & Co' for v in t['videos']+t['weitere']))+'</ul>'
        body += '</section>'
    pages['erzaehler.html'] = page('Erzähler', body, 'Richard Feynman, Harald Lesch sowie Ray und Charles Eames.', aktiv='erzaehler.html')
    fragment = (src/'seiten/ueber.html').read_text(encoding='utf-8').replace('{{geprueft_am}}', esc(max(v['geprueft_am'] for v in videos.values())))
    pages['ueber.html'] = page('Über das Projekt', fragment, 'Auswahl, Quellen, Lizenzen und Datenschutz dieses privaten Projekts.')
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob('skala-*.html'):
        if old.name not in pages: old.unlink()
    for name, content in pages.items(): (out/name).write_text(content, encoding='utf-8')
    print(f'{len(pages)} Seiten gebaut.')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--streng', action='store_true')
    parser.add_argument('--wurzel', type=Path, default=ROOT)
    args = parser.parse_args()
    try: build(args.wurzel, args.streng)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f'Fehler: {exc}', file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__': sys.exit(main())
