# Marktphasen und Währungsampeln von 2011 bis 2025

**Auswertung vom 13.12.2026 · Punkt 6c · U1-v1 · Stand cc94a89**

Das Marktumfeld eignet sich nach diesem Rückblick zur Einordnung. Es gibt keinen hinreichend stabilen Grund, die Ampel umzuschalten, ihre Stimmen anders zu gewichten oder bestimmte Phasen auszuschließen. Bei beiden Ampeln schließen die 95-%-Spannen der einzelnen Phasen null ein. Es handelt sich um bereits untersuchte Jahre und mehrere überlappende Vergleiche.

## Abdeckung vor der Auswertung

782 Freitage vom 07.01.2011 bis 26.12.2025. Vier fehlende WTI-Werte an den Stichtagen und vier bei den Vierwochenvergleichen. WTI dient nur als Kontext. Alle übrigen Reihen waren im Rahmen der angenommenen Verzögerungen verfügbar. Es gab 113 vorläufige Risikoeinstufungen und keine unbekannte. Vorläufige Wochen zählen ausschließlich in der Gesamtbetrachtung und bei unabhängig davon ermittelten Zusatzhinweisen.

| Risikostimmung | Wochen | Zusammenhängende Phasen | Wochen bei späterer Zuordnung | Phasen bei späterer Zuordnung |
|---|---:|---:|---:|---:|
| Risk-on | 182 | 62 | 183 | 62 |
| Risk-off | 47 | 12 | 47 | 12 |
| Neutral | 440 | 115 | 439 | 114 |

## Ergebnisse nach Kosten

Jede Signalwoche hat dasselbe Gewicht. Das Ergebnis ist der Durchschnitt der bis zu drei ausgewählten Paare über **vier Wochen** vom ersten EZB-Fixing ab Montag an, einschließlich Zinsdifferenz, Spread und Swap-Aufschlag nach T2. Die Positionen benachbarter Wochen überlappen sich. Die Werte sind keine Kalenderwochenrenditen eines Kontos. Positiv bezeichnet den Anteil der Signalwochen mit einem Nettoergebnis über null.

| Umfeld | Ampel | Wochen mit Auswahl | Mittel | 95-%-Spanne | Positiv |
|---|---|---:|---:|---:|---:|
| Risk-on | A1 | 182 | −0,048 % | −0,390 bis +0,296 % | 48,90 % |
| Risk-on | A2 | 182 | −0,008 % | −0,348 bis +0,339 % | 48,35 % |
| Risk-off | A1 | 46 | −0,145 % | −1,158 bis +0,965 % | 52,17 % |
| Risk-off | A2 | 47 | +0,313 % | −0,824 bis +1,615 % | 59,57 % |
| Neutral | A1 | 439 | +0,155 % | −0,100 bis +0,411 % | 51,94 % |
| Neutral | A2 | 439 | +0,181 % | −0,082 bis +0,457 % | 51,48 % |

Der Rechenabgleich mit den Eingaben von T2 reproduziert die früheren Gesamtmittel von +0,0826 % für A1 (780 Wochen) und +0,1435 % für A2 (781). Am 05.06.2015 gab es für beide keine Auswahl, am 17.04.2020 nur für A2. Diese Wochen wurden jeweils ausgelassen. Die Differenz im Gesamtvergleich über die 780 gemeinsamen Wochen beträgt +0,0599 Prozentpunkte.

## Kontrolle mit einer Woche Verzögerung

Nur die Zuordnung der Phase wird um eine Woche verschoben. Signale und Handel bleiben identisch. Die Differenzen beziehen sich jeweils nur auf die gemeinsamen Wochen, in Prozentpunkten (Pp). Deswegen ergibt die Subtraktion der beiden separat ausgewiesenen Risk-off-Mittel nicht exakt die Vergleichszahl.

| Umfeld | A2 minus A1 | 95-%-Spanne in Pp | A1 später | A2 später | A2 minus A1 später | 95-%-Spanne später in Pp |
|---|---:|---:|---:|---:|---:|---:|
| Risk-on | +0,040 Pp | −0,076 bis +0,184 | −0,036 % | −0,024 % | +0,012 Pp | −0,067 bis +0,093 |
| Risk-off | +0,443 Pp | +0,091 bis +0,851 | −0,292 % | −0,023 % | +0,246 Pp | −0,011 bis +0,570 |
| Neutral | +0,026 Pp | −0,055 bis +0,109 | +0,164 % | +0,207 % | +0,043 Pp | −0,040 bis +0,126 |

Risk-off zeigt den größten Abstand zwischen den Ampeln. Schon eine Woche Verzögerung lässt die Spanne des Unterschieds null einschließen und den Mittelwert von A2 leicht negativ werden. Neutrale Wochen zeigen in beiden Varianten positive Mittelwerte, bei breiten Spannen. Die Risk-on-Mittel liegen nahe null.

## Zusätzliche Hinweise

| Hinweis | Bestätigte Wochen | Episoden | Vorläufig | Inaktiv | Bestätigt bei Verzögerung |
|---|---:|---:|---:|---:|---:|
| Inflationsdruck | 7 | 5 | 15 | 760 | 8 |
| Rezessionssorgen | 4 | 1 | 2 | 776 | 4 |
| Finanzmarktstress | 26 | 4 | 0 | 756 | 26 |

Kein bestätigter Hinweis erreicht 30 Wochen und fünf Episoden. Daher gibt es keinen Vergleich der aktiven mit den inaktiven Wochen. Hinweise können sich überschneiden.

## Methode und Nachprüfung

- [Freigegebene Regeln](PRUEFPROTOKOLL_U1.md) und [Handelsrechnung](PRUEFPROTOKOLL_T2.md). Die nachgeladene Historie erlaubt nur angenommene Veröffentlichungszeiten. Die Kontrolle verzögert die gesamte Klassifikation.
- 9.999 gemeinsame Ziehungen von zirkulären 13-Wochen-Blöcken, Startwert 20261213. Die Zeitachse wird vor dem Filtern gezogen. Für die berichteten Gruppen gab es keine leere Ziehung. Die Spannen sind deskriptiv, ohne Korrektur für Mehrfachvergleiche.
- Bei der ersten Kontrolle nachgeschärft und erneut gerechnet. Die fünf Episoden müssen sowohl im ursprünglichen Marktverlauf als auch nach Auslassen fehlender Auswahlen vorliegen. So erzeugen fehlende Trades keine künstliche Zulassung. Das unterdrückt nur Kennzahlen der inaktiven Rezessionsgruppe. Die Hauptergebnisse bleiben identisch. Keine Änderung der U1-Schwellen.
- [Skript](pruefung_u1.py), [vollständige Zahlen und Prüfsummen](daten/pruefung_u1.json), [Tests](tests/test_pruefung_u1.py). Zur Reproduktion die Eingabedateien des Commits cc94a89 mit dem 6c-Skript in einer separaten Kopie ohne vorhandene Ergebnisdatei verwenden.
