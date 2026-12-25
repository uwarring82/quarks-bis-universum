# Textformat

Eine JSON-Datei je Eintrag: `quelle/texte/<id>.json`. `<id>` ist die id einer Größenstufe, einer Station der Zeitreise oder eines Erzählers aus `quelle/aufbau.json`, oder `start`.

```json
{
 "id": "m15",
 "text": [ {"satz": "Ein deutscher Satz.", "quellen": [{"name": "CERN", "url": "https://…"}]} ],
 "videos": {
  "D3TActz4wf0": {
   "inhalt": [ {"satz": "Was das Video zeigt.", "quellen": []} ],
   "heute":  [ {"satz": "Was davon heute gilt, überholt oder neu ist.", "quellen": [{"name": "…", "url": "https://…"}]} ]
  }
 }
}
```

- `text`: 3 bis 6 Sätze zur Stufe, Station oder Person.
- `videos`: ein Eintrag je Video, das `aufbau.json` dort unter `videos` nennt. `inhalt` 1 bis 3 Sätze, `heute` 1 bis 3 Sätze.
- Reiner Text ohne HTML und ohne Markdown. Hochzahlen als Unicode (10⁻¹⁵ m).
- Sätze der Redaktion ohne Sachaussage tragen `"eigen": true` und dürfen ohne Quelle sein.
- Jede Sachaussage hat mindestens eine Quelle, die beim Schreiben geöffnet wurde. Wikipedia nie allein.
- `inhalt` darf ohne Quelle sein, wenn der Satz aus der Beschreibung oder den Untertiteln des Videos stammt.
