#!/usr/bin/env python3
"""Linkprüfung; Netzwerkzugriffe sind für Tests vollständig austauschbar."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import errno
import html
import json
from pathlib import Path
import re
import socket
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
try:
    from .seiten import secure_url, VIDEO_ID
except ImportError:
    from seiten import secure_url, VIDEO_ID

BLOCKED = ('br.de', 'ardalpha.de', 'ardmediathek.de', 'ard.de')

def blocked(url):
    host = (urlsplit(url).hostname or '').lower().rstrip('.')
    return any(host == h or host.endswith('.'+h) for h in BLOCKED)

class ManualCheck(Exception):
    pass

class HostPacer:
    """Abstand zwischen Anfragen; gilt auch für jeden Redirect-Hop."""
    def __init__(self):
        self.lock = threading.Lock()
        self.last = {}

    def wait(self, url):
        host = urlsplit(url).hostname
        with self.lock:
            now = time.monotonic()
            at = max(now, self.last.get(host, now-.5)+.5)
            self.last[host] = at
        time.sleep(max(0, at-now))

class SafeRedirect(HTTPRedirectHandler):
    def __init__(self, pacer):
        super().__init__()
        self.pacer = pacer

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        secure_url(newurl)
        if blocked(newurl): raise ManualCheck(newurl)
        self.pacer.wait(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def make_network():
    pacer = HostPacer()
    def network(url):
        secure_url(url)
        if blocked(url): raise ManualCheck(url)
        pacer.wait(url)
        opener = build_opener(SafeRedirect(pacer))
        try:
            with opener.open(Request(url, headers={'User-Agent':'Mozilla/5.0'}), timeout=20) as response:
                return response.status
        except HTTPError as exc:
            return exc.code
    return network

def source_urls(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == 'quellen' and isinstance(child, list):
                for ref in child:
                    yield ref['url']
            else: yield from source_urls(child)
    elif isinstance(value, list):
        for child in value: yield from source_urls(child)

def check(root, network=None, nur=None):
    network = network or make_network()
    data = json.loads((root/'quelle/videos.json').read_text(encoding='utf-8'))
    tasks = []
    for vid, info in data.items():
        if not VIDEO_ID.fullmatch(vid) or info['id'] != vid: raise ValueError(f'Ungültige Video-id: {vid}')
        tasks.append(('video', 'https://www.youtube.com/oembed?'+urlencode({'format':'json','url':'https://www.youtube.com/watch?v='+vid})))
    urls = set()
    for path in sorted((root/'quelle/texte').glob('*.json')):
        urls.update(source_urls(json.loads(path.read_text(encoding='utf-8'))))
    for path in sorted((root/'docs').glob('*.html')):
        urls.update(html.unescape(u) for u in re.findall(r'href="(https://[^"]+)"', path.read_text(encoding='utf-8')))
    urls = {u for u in urls if not re.match(r'https://www\.youtube\.com/watch\?v=', u) or u.rsplit('=', 1)[1] not in data}
    tasks += [('quelle', url) for url in sorted(urls)]
    if nur: tasks = [t for t in tasks if t[0] == nur]
    def one(task):
        kind, url = task
        item = {'art':kind, 'url':url, 'status':None, 'ergebnis':'ok', 'meldung':'ok', 'netzfehler':False}
        try:
            secure_url(url)
            if blocked(url): raise ManualCheck(url)
            status = network(url)
            item['status'] = status
            if kind == 'video' and status != 200:
                item.update(ergebnis='fehler', meldung='Video nicht mehr öffentlich oder einbettbar' if status in (401,403,404) else f'Video: HTTP {status}')
            elif kind == 'quelle' and status in (403,429):
                item.update(ergebnis='warnung', meldung=f'nicht prüfbar (HTTP {status})')
            elif kind == 'quelle' and status in (500,502,503,504,520):
                item.update(ergebnis='warnung', meldung=f'Server zurzeit gestört, später erneut prüfen (HTTP {status})')
            elif not 200 <= status < 300:
                item.update(ergebnis='fehler', meldung=f'HTTP {status}')
        except ManualCheck:
            item.update(ergebnis='manuell', meldung='von Hand prüfen')
        except (OSError, URLError, ValueError) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            unreachable = isinstance(reason, (socket.gaierror, TimeoutError)) or getattr(reason, 'errno', None) in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN)
            item.update(ergebnis='fehler', meldung=f'{type(reason).__name__}: {reason}', netzfehler=unreachable)
        return item
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(one, tasks))
    counts = {key:sum(r['ergebnis']==key for r in results) for key in ('ok','warnung','manuell','fehler')}
    attempted = [r for r in results if r['ergebnis'] != 'manuell']
    offline = bool(attempted) and all(r['netzfehler'] for r in attempted)
    code = 2 if offline else (1 if counts['fehler'] else 0)
    report = {'datum':datetime.now(timezone.utc).isoformat(), 'zaehler':counts, 'ergebnisse':results, 'exit':code}
    for r in results:
        if r['ergebnis'] != 'ok': print(f"{r['ergebnis']}: {r['url']} — {r['meldung']}")
    print('Zusammenfassung: '+', '.join(f'{v} {k}' for k,v in counts.items()))
    if offline: print('Netzwerk nicht erreichbar.')
    return report, code

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bericht', type=Path)
    parser.add_argument('--wurzel', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--nur', choices=('video', 'quelle'), help='nur einen Teil prüfen; beide Teile können gleichzeitig laufen')
    args = parser.parse_args()
    try:
        report, code = check(args.wurzel, nur=args.nur)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'Fehler beim Einlesen: {exc}')
        report, code = {'datum':datetime.now(timezone.utc).isoformat(), 'fehler':str(exc)}, 1
    if args.bericht:
        args.bericht.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return code

if __name__ == '__main__':
    raise SystemExit(main())
