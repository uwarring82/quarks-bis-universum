# Von den Quarks bis an den Rand des Universums

Statische deutsche Videoreise durch 29 Größenstufen, mit Zeitreise und Erzählern. Keine externen Ressourcen vor dem bewussten Laden eines Videos. Systemschriften, heller und dunkler Modus, keine Cookies oder Besuchszählung.

Python 3.9 oder neuer genügt; der Build und die Unit-Tests benötigen kein Netzwerk und keine Pakete:

```sh
python3 -B werkzeuge/seiten.py
python3 -B -m unittest discover -s tests -v
python3 -B werkzeuge/seiten.py --streng
```

Texte gemäß `quelle/texte/FORMAT.md` ablegen. Fehlende oder ungültige Texte werden gemeldet und durch „Text folgt.“ ersetzt; `--streng` beendet sich dabei mit Status 1. Testtexte liegen ausschließlich in `tests/`. Alle HTML-Seiten werden in `docs/` erzeugt; CSS, JavaScript, SVG und `.nojekyll` sind handgepflegte Dateien dort. Alte generierte Skalenseiten werden entfernt. Das Projektfragment liegt unter `quelle/seiten/ueber.html`.

Linkprüfung (nur bei ausdrücklich erlaubtem Netzwerkzugriff ausführen):

```sh
python3 -B werkzeuge/linkpruefung.py --bericht bericht.json
```

Mit `--nur video` und `--nur quelle` lassen sich beide Teile gleichzeitig prüfen.

Status 0: keine Fehler, 1: Fehler, 2: alle angefragten Ziele wegen Netzwerkproblemen unerreichbar. Einzelne DNS-Fehler und Zeitüberschreitungen zählen als Fehler. Gesperrte Rundfunkhosts werden auch bei Weiterleitungen nicht abgerufen. oEmbed prüft die aktuelle öffentliche Einbettbarkeit, nicht eigenständig die Deutschland-Freigabe; der dokumentierte Prüftermin stammt aus den gelieferten Videodaten.

Browserprüfung mit bereits installiertem Playwright (keine Installation durch dieses Projekt):

```sh
python3 -B -m http.server 8000 --directory docs --bind 127.0.0.1
# In einem zweiten Terminal:
node tests/browser.mjs http://127.0.0.1:8000/
```

Optional `PLAYWRIGHT_BASIS` als absoluten Pfad einer Datei für die Modulauflösung setzen; `CHROMIUM` kann den Browserpfad angeben. Der Test blockiert fremde Anfragen und ersetzt YouTube durch einen lokalen Testinhalt.

Programmcode: MIT (siehe `LICENSE`). Eigene Texte und das eigene Zeichen: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de). Videos verbleiben bei ihren Rechteinhabern und unter deren Bedingungen. Es werden keine Videos oder Vorschaubilder mitgeliefert.
