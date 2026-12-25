import contextlib
import colorsys
import io
import json
import re
from html.parser import HTMLParser
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit, unquote
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from werkzeuge import seiten as s
from werkzeuge import linkpruefung as links

class Document(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.feed(text)
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

class SiteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT/'quelle', self.root/'quelle')
        shutil.copytree(ROOT/'docs', self.root/'docs')
        self.a = json.loads((self.root/'quelle/aufbau.json').read_text())
        example = json.loads((ROOT/'tests/beispiel.json').read_text())
        for e in s.entries(self.a):
            data = {'id':e['id'], 'text':[example]*3, 'videos':{v:{'inhalt':[example], 'heute':[example]} for v in e.get('videos',[])}}
            (self.root/'quelle/texte'/f'{e["id"]}.json').write_text(json.dumps(data))

    def build(self, strict=True):
        with contextlib.redirect_stdout(io.StringIO()): s.build(self.root, strict)

    def test_determinism_and_stale(self):
        self.build()
        before = {p.name:p.read_bytes() for p in (self.root/'docs').glob('*.html')}
        (self.root/'docs/skala-alt.html').write_text('alt')
        self.build()
        self.assertEqual(before, {p.name:p.read_bytes() for p in (self.root/'docs').glob('*.html')})

    def strict_cli(self):
        return subprocess.run([sys.executable, '-B', str(ROOT/'werkzeuge/seiten.py'), '--wurzel', str(self.root), '--streng'], capture_output=True, text=True)

    def test_missing_and_invalid(self):
        p = self.root/'quelle/texte/start.json'
        p.unlink()
        self.assertEqual(self.strict_cli().returncode, 1)
        self.build(False)
        self.assertIn('Text folgt.', (self.root/'docs/index.html').read_text())
        p.write_text('{broken')
        result = self.strict_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn('start', result.stdout)

    def test_escaping_privacy_and_internal_links(self):
        self.build()
        docs = self.root/'docs'
        pages = {p.name:Document(p.read_text()) for p in docs.glob('*.html')}
        for name, doc in pages.items():
            content = (docs/name).read_text()
            self.assertNotIn('<script>alert', content)
            if name not in ('ueber.html', 'skalen.html'): self.assertIn('&lt;script&gt;', content)
            for forbidden in ('<iframe', 'i.ytimg.com', 'style='): self.assertNotIn(forbidden, content)
            csp = [a['content'] for t,a in doc.tags if t=='meta' and a.get('http-equiv')=='Content-Security-Policy']
            self.assertEqual(csp, ["default-src 'none'; img-src 'self'; style-src 'self'; script-src 'self'; frame-src https://www.youtube-nocookie.com; base-uri 'none'; form-action 'none'"])
            levels = [int(t[1]) for t,a in doc.tags if re.fullmatch('h[1-6]', t)]
            self.assertEqual((levels[0], levels.count(1)), (1, 1), name)
            self.assertTrue(all(b <= a+1 for a,b in zip(levels, levels[1:])), (name, levels))
            ids = [a['id'] for t,a in doc.tags if 'id' in a]
            self.assertEqual(len(ids), len(set(ids)), name)
            for tag, attrs in doc.tags:
                for key in ('aria-labelledby', 'aria-describedby'):
                    for ref in attrs.get(key, '').split(): self.assertIn(ref, ids)
                if attrs.get('class') == 'load-video': self.assertIn('hinweis-', attrs['aria-describedby'])
            for tag, attrs in doc.tags:
                if 'src' in attrs: self.assertFalse(urlsplit(attrs['src']).netloc)
                if tag == 'script': self.assertIn('src', attrs)
                for key in ('href','src'):
                    if key not in attrs: continue
                    url = urlsplit(attrs[key])
                    if url.scheme:
                        self.assertEqual(url.scheme, 'https')
                        self.assertEqual(attrs.get('rel'), 'noopener noreferrer')
                        continue
                    target = unquote(url.path) or name
                    self.assertTrue((docs/target).exists(), (name,target))
                    if url.fragment:
                        self.assertIn(unquote(url.fragment), [a.get('id') for t,a in pages[target].tags])

    def test_published_pages_match_real_texts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT/'quelle', root/'quelle')
            with contextlib.redirect_stdout(io.StringIO()): s.build(root, True)
            built = {p.name:p.read_bytes() for p in (root/'docs').glob('*.html')}
            published = {p.name:p.read_bytes() for p in (ROOT/'docs').glob('*.html')}
            self.assertEqual(built.keys(), published.keys())
            for name in built: self.assertEqual(built[name], published[name], f'{name} ist nicht neu gebaut')
            self.assertNotIn(b'Text folgt.', b''.join(built.values()))

    def test_duplicate_ids_and_exponents(self):
        for change in (lambda a: a['skalen'][1].update(id=a['skalen'][0]['id']), lambda a: a['skalen'][1].update(exponent=a['skalen'][0]['exponent']), lambda a: a['skalen'].reverse()):
            data = json.loads(json.dumps(self.a)); change(data)
            (self.root/'quelle/aufbau.json').write_text(json.dumps(data))
            with self.assertRaises(ValueError): self.build(False)

    def test_blocked_host_with_dot(self):
        for url in ('https://br.de./', 'https://www.ARD.de/x', 'https://ardmediathek.de'): self.assertTrue(links.blocked(url))
        self.assertFalse(links.blocked('https://nabr.de/'))

    def test_all_scales_and_factors(self):
        self.build()
        scales = self.a['skalen']
        for i, scale in enumerate(scales):
            path = self.root/'docs'/f'skala-{scale["id"]}.html'
            self.assertTrue(path.exists())
            for j in (i-1,i+1):
                if 0 <= j < len(scales):
                    delta = scales[j]['exponent']-scale['exponent']
                    expected = f'{10**abs(delta):,}'.replace(',', '.')+'-mal '+('größer' if delta>0 else 'kleiner')
                    self.assertIn(expected, path.read_text())
                    self.assertIn(s.power(abs(delta)), path.read_text())
        for n, word in [(4,'10.000'),(6,'1 Million'),(7,'10 Millionen'),(9,'1 Milliarde'),(10,'10 Milliarden'),(12,'10¹²')]:
            self.assertIn(word+'-mal größer', s.factor(n))
            self.assertIn(word+'-mal kleiner', s.factor(-n))
        ruler = Document((self.root/'docs/skalen.html').read_text())
        self.assertEqual(sum(t=='li' for t,a in ruler.tags),46)

    def test_bad_sources_and_ids(self):
        for url in ('http://example.org', 'javascript:alert(1)'):
            with self.assertRaises(ValueError): s.secure_url(url)
            path = self.root/'quelle/texte/start.json'
            data = json.loads(path.read_text()); data['text'][0]['quellen'][0]['url']=url
            path.write_text(json.dumps(data))
            self.assertEqual(self.strict_cli().returncode,1)
        path = self.root/'quelle/videos.json'
        data = json.loads(path.read_text()); data['bad-id'] = {'id':'bad-id'}
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError): self.build(False)

    def test_text_validation(self):
        entry = s.entries(self.a)[0]
        data = json.loads((self.root/'quelle/texte/start.json').read_text())
        data['text'][0]['quellen'] = []
        with self.assertRaises(ValueError): s.validate_text(data, entry)

    def test_video_metadata(self):
        videos = json.loads((self.root/'quelle/videos.json').read_text())
        v = dict(next(iter(videos.values())))
        v.update(jahr=None, hochgeladen='2020-04-14', laenge_s=414, sprache='en', untertitel={'de':'redaktionell','en':None})
        markup = s.video(v)
        for value in ('Englisch', 'deutsche Untertitel', 'hochgeladen 2020', '6:54 min', 'data-cc="1"'):
            self.assertIn(value, markup)
        v['untertitel']['de']='automatisch'
        self.assertIn('automatische deutsche Untertitel', s.video(v))
        for language, label in [(None,'Sprache nicht geprüft'), ('ohne','ohne Sprache'), ('de','Deutsch')]:
            v['sprache']=language
            self.assertIn(label, s.video(v))
        self.assertIn('data-cc="0"', s.video(v))

    def test_palette_contrast(self):
        def rgb(h): return tuple(int(h[i:i+2],16)/255 for i in (0,2,4))
        def luminance(values):
            return sum(w*(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),values))
        def contrast(a,b):
            x,y=sorted((luminance(a),luminance(b)))
            return (y+.05)/(x+.05)
        css=(ROOT/'docs/stil.css').read_text()
        # Helligkeit und Sättigung stammen aus der CSS-Datei: erst hell, dann dunkel
        accents = [(int(l)/100, int(sat)/100) for sat,l in re.findall(r'\[class\*="accent-"\] \{ --accent:hsl\(var\(--hue\) (\d+)% (\d+)%\); \}', css)]
        self.assertEqual(len(accents), 2)
        for backgrounds, foregrounds, (lightness, saturation) in [
            (('f6f5f0','e9e9e2'),('202c31','4b5a60','126363'),accents[0]),
            (('121d24','1c2b33'),('edf1ee','b4c3c7','8ed6cc'),accents[1]),
        ]:
            for bg in backgrounds:
                self.assertIn('#'+bg,css)
                for fg in foregrounds:
                    self.assertIn('#'+fg,css)
                    self.assertGreaterEqual(contrast(rgb(bg),rgb(fg)),4.5)
                for i in range(29):
                    hue=175+i*3
                    self.assertIn(f'.accent-{i} {{ --hue:{hue}; }}',css)
                    self.assertGreaterEqual(contrast(rgb(bg),colorsys.hls_to_rgb(hue/360,lightness,saturation)),4.5)

    def test_link_logic(self):
        # Isolierte Quelle mit allen relevanten Statusfällen.
        for p in (self.root/'quelle/texte').glob('*.json'): p.unlink()
        urls = ['https://example.org/'+x for x in ('ok','gone','forbidden','limited','timeout','dns')]+['https://sub.br.de/a']
        (self.root/'quelle/texte/probe.json').write_text(json.dumps({'quellen':[{'url':u} for u in urls]}))
        called=[]
        def fake(url):
            called.append(url)
            if url.endswith('/timeout'): raise TimeoutError('Zeitüberschreitung')
            if url.endswith('/dns'): raise URLError(socket.gaierror('DNS'))
            return {'gone':404,'forbidden':403,'limited':429}.get(url.rsplit('/',1)[-1],200)
        with contextlib.redirect_stdout(io.StringIO()): report,code=links.check(self.root,fake)
        self.assertEqual(code,1)
        self.assertEqual(report['zaehler']['warnung'],2)
        self.assertEqual(report['zaehler']['manuell'],1)
        self.assertEqual(report['zaehler']['fehler'],3)
        self.assertFalse(any('br.de' in u for u in called))
        def offline(url): raise TimeoutError('offline')
        with contextlib.redirect_stdout(io.StringIO()): report,code=links.check(self.root,offline)
        self.assertEqual(code,2)
        for status in (401,403,404):
            with contextlib.redirect_stdout(io.StringIO()): report,code=links.check(self.root,lambda url:status)
            self.assertEqual(code,1)
            self.assertTrue(all(r['ergebnis']=='fehler' for r in report['ergebnisse'] if r['art']=='video'))

    def test_link_server_error_and_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'quelle/texte').mkdir(parents=True)
            vid = 'AAAAAAAAAAA'
            (root/'quelle/videos.json').write_text(json.dumps({vid:{'id':vid}}))
            (root/'quelle/texte/a.json').write_text(json.dumps({'quellen':[{'name':'x','url':'https://example.org/'}]}))
            report, code = links.check(root, lambda url: 503, nur='quelle')
            self.assertEqual((code, report['zaehler']['warnung'], len(report['ergebnisse'])), (0, 1, 1))
            report, code = links.check(root, lambda url: 503, nur='video')
            self.assertEqual((code, report['zaehler']['fehler'], len(report['ergebnisse'])), (1, 1, 1))

    def test_redirect_safety(self):
        redirect=links.SafeRedirect(links.HostPacer())
        with self.assertRaises(ValueError): redirect.redirect_request(None,None,302,'',{},'http://example.org')
        with self.assertRaises(links.ManualCheck): redirect.redirect_request(None,None,302,'',{},'https://ard.de/a')

if __name__ == '__main__': unittest.main()
