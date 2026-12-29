# P9 · Prüfung der Datenbasis vor dem Modellvergleich

Am 29.12.2026 vor der Rechnung festgelegt (Claude). Nur lesend. A1, A2, A3, deren Archive,
T2 und alle Protokolle bleiben unverändert. Es wird keine Regel nach Renditen ausgesucht.

## Drei Fragen

1. **Rechnet der Code nur mit bekannten Daten?** Für jeden achten Freitag 2011 bis 2025 alle
   Eingangsdaten entfernen, die laut Dashboard erst später verfügbar waren, neu rechnen und alle
   elf Faktoren mit der normalen Rechnung vergleichen. Jede Abweichung ist ein Fehler im Code.
2. **Stimmen die angenommenen Veröffentlichungstage?** Bekannte Ausnahmen getrennt nachstellen
   („strenge Fassung“, unten). Gezählt werden geänderte Faktorränge, Ampeln und Wochenkörbe.
   Zusätzlich das T2-Ergebnis mit denselben Regeln und Kosten, nur als Empfindlichkeit.
3. **Wie vollständig und wie alt sind die Werte?** Je Faktor Anteil der Währungswochen mit Wert
   sowie mittleres und größtes Alter der letzten Beobachtung am Freitag.

## Strenge Fassung

Ausgangspunkt ist die Rückrechnung H2 (`faktoren.historie`). Termine werden nur nach hinten
verschoben, nie nach vorn.

| Reihe | bisher | streng | Grund |
| --- | --- | --- | --- |
| GBP Arbeitslosenquote | 57 Tage | 85 Tage nach dem mittleren Monat | ONS meldet Dreimonatswerte, belegt 78 und 76 Tage |
| NZD BIP | 67 Tage | 85 Tage nach Quartalsende | Stats NZ meldet nach 78 bis 83 Tagen |
| USD Arbeitslosenquote 09/2013, 09/2025 | 14 Tage | 22.10.2013, 20.11.2025 | Stillstand der US-Behörden |
| USD Inflation 09/2013 | 21 Tage | 30.10.2013 | Stillstand der US-Behörden |
| USD BIP Q3/2025 | 67 Tage | 23.12.2025 | Stillstand der US-Behörden |
| COT 10/2013, 12/2018 bis 3/2019, 1 bis 3/2023, 9 bis 12/2025 | Dienstag + 6 Tage | Nachholtermine der CFTC | Stillstand, 2023 Cyberangriff bei ION |

COT-Termine 2023 und 2025 nennt die CFTC einzeln. Für 2013 und 2018/19 nennt sie nur Beginn,
Takt und Ende. Dazwischen zählt der aus dem Takt abgeleitete, für 2013 jeweils späteste Tag.

## Nachträglich ergänzt: Gleichstände

Beim Bau der Wechselgründe fiel auf, dass zwei Währungen mit exakt gleichem Wert verschiedene Plätze
bekommen können. Der Computer rechnet zum Beispiel 4,74 − 4,76 mit einem Rest hinter der 15. Stelle.
Dieser Rest entscheidet dann den Rang. Vierte Frage daher: Wie oft ändert sich etwas, wenn Werte, die
bis zur achten Nachkommastelle gleich sind, denselben Platz teilen? Nur Diagnose. A1 bleibt, wie sie ist.

## Grenze

Vor Dezember 2026 gibt es kein Archiv der Erstmeldungen. Makrowerte, reale Wechselkurse und
Leistungsbilanzen stehen in ihrer heutigen, teils korrigierten Fassung in den Daten. Das kann
Ergebnisse aus der Vergangenheit schönen und lässt sich hier nicht beheben, nur benennen.
