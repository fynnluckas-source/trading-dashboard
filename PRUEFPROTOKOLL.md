# Prüfprotokoll Fundamental-Score (Etappe Z0, festgelegt 09.12.2026)

Dieses Protokoll wird **vor** jeder Auswertung festgelegt und mit Git-Zeitstempel gespeichert. Was nach dem Blick auf Ergebnisse
geändert wird, zählt als Forschung, nicht als Nachweis, und wird unten im Änderungsprotokoll mit Datum und Grund vermerkt.

## 1. Frage

Hilft der Fundamental-Score, unter den 8 Währungen (USD, EUR, GBP, JPY, CHF, AUD, NZD, CAD) die in den nächsten Wochen
stärkeren von den schwächeren zu trennen? Gemessen wird das, was Fynn tatsächlich handeln würde: stark gegen schwach,
Haltedauer 1 bis 4 Wochen, Vorbereitung am Wochenende.

## 2. Zielgröße

- **Rendite je Währung gegen USD inklusive Carry:** Kursveränderung plus Zinsdifferenz zum USD × Tage / 360.
  Carry aus den Leitzinsen (später, falls verlässlich verfügbar, aus 3-Monats-Sätzen). Von der Carry werden 0,5 % pro Jahr
  als Abschlag für Broker-Swaps abgezogen. USD selbst hat Rendite 0.
- **Querschnitt:** Von jeder Währungsrendite wird der Durchschnitt aller 8 abgezogen. Damit zählt nur, ob eine Währung
  besser oder schlechter als die anderen lief, nicht ob „der Markt“ steigt.
- **Haupthorizont 20 Handelstage (4 Wochen).** 5 und 10 Handelstage nur als Nebenauswertung.
- **Kurse:** EZB-Referenzkurse (aus dem Forex-Tool übernommen). Alle 28 Paare lassen sich daraus synchron rechnen.

## 3. Zeitpunkte

- **Signal:** Freitag, mit allen Daten, die bis Freitag 23:59 UTC veröffentlicht waren.
- **Einstieg:** EZB-Referenzkurs am folgenden Montag (bei Feiertag nächster Kurstag). Damit liegt zwischen Signal und
  Einstieg immer ein echter Abstand, wie im echten Handel.
- **Ausstieg:** 20 Handelstage nach dem Einstieg.
- **Veröffentlichungszeitpunkte:** Jeder Wert gilt erst ab seiner Veröffentlichung. Wo das genaue Datum fehlt, gilt die
  übliche Verzögerung plus 7 Tage Sicherheitsabstand (Regel aus `pruefung_makro.py`). COT gilt ab dem Montag nach der
  Freitags-Veröffentlichung. Leitzinsen ab Wirksamkeit + 2 Tage (Regel aus dem Forex-Tool).

## 4. Faktoren

Alle Faktoren werden je Woche als **Rang 1 bis 8** über die 8 Währungen gerechnet und auf −1 bis +1 skaliert. Ränge statt
Rohwerte, damit Nullzins-Jahre und Hochzins-Jahre vergleichbar sind.

| Faktor | Vorzeichen vorab | Herkunft |
|---|---|---|
| Carry (Leitzinsdifferenz) | hoch = stark | Dein Modell „Zinsdifferenz“ |
| Zentralbank-Bias (Zinspfad 3 und 6 Monate) | straffend = stark | Dein Modell |
| Zinsrichtung (Änderung 2-jährige Rendite über 3 Monate) | steigend = stark | neu, Forex-Tool-Daten |
| Momentum 3 und 12 Monate (ohne letzten Monat) | gestiegen = stark | neu |
| Bewertung (Abweichung vom 5-Jahres-Schnitt des realen Kurses) | unterbewertet = stark | neu |
| Inflation zum Ziel | hoch = stark | Dein Modell |
| Arbeitsmarkt (Änderung 6 Monate) | sinkend = stark | Dein Modell |
| BIP (zum Trend und Richtung) | stark = stark | Dein Modell |
| Leistungsbilanz | Überschuss = stark | Dein Modell |
| COT Commercials (Index und 4-Wochen-Trend) | wie Dein Modell | Dein Modell |
| Saisonalität (Fynns Regel) | wie Dein Modell | Dein Modell |

DXY-Stärke entfällt als eigener Faktor: Im Querschnitt ist sie dasselbe wie das USD-Momentum.
Die Technik-Eingabe entfällt (Fynns Entscheidung 09.12.2026).

## 5. Haupthypothese (genau eine)

**Der gleichgewichtete Score (Durchschnitt aller Faktoren aus Abschnitt 4) bringt nach Kosten eine positive Rendite.**

- **Portfolio:** Jede Woche die 3 stärksten Währungen long, die 3 schwächsten short, gleich gewichtet. Vier überlappende
  Tranchen (jede Woche wird ein Viertel neu gesetzt und 4 Wochen gehalten).
- **Kosten:** 0,03 % je Währungsseite und Umschichtung (grob 3 Pips bei EUR/USD, für Nebenwährungen vorsichtig).
- **Zeitraum:** 2011 bis 2025, Woche für Woche nur mit Daten, die damals bekannt waren. Der gleichgewichtete Score
  braucht kein Training, also gibt es nichts, was auf die Testjahre angepasst werden kann.
- **Test:** Block-Bootstrap mit 3-Monats-Blöcken (überlappende Haltezeiten und gemeinsame Bewegungen bleiben erhalten),
  einseitig, 5 %. Bestanden, wenn die Untergrenze der Rendite nach Kosten über 0 liegt.

**Nebenauswertungen** (entscheiden nicht über „bestanden“): Rangkorrelation zwischen Score und späterer Rendite,
Horizonte 5 und 10 Tage, jeder Faktor einzeln (Holm-korrigiert, nur zur Einordnung), Teilzeiträume 2011 bis 2017 und 2018 bis 2025.

## 6. Rolle von Machine Learning

Ein ML-Herausforderer (gewichtete Kombination der Faktor-Ränge, Gewichte jedes Jahr neu nur aus den Jahren davor,
Ridge-Regression, Training ab dem ersten Jahr mit vollständigen Faktordaten, Auswertung wie oben 2011 bis 2025) muss den gleichgewichteten Score auf denselben Wochen schlagen.
Erst dann ersetzen seine Gewichte die Gleichgewichtung auf der Seite. Sonst bleibt die Gleichgewichtung vorne.

## 7. Trennschärfe: Was lässt sich überhaupt nachweisen?

Mindest-Sharpe-Ratio (Rendite pro Risiko, pro Jahr), die nötig ist, um einen Effekt mit 80 % Wahrscheinlichkeit zu
erkennen (einseitig 5 %):

| Datenlänge | nötige Sharpe (80 %) | nötige Sharpe (50 %) |
|---:|---:|---:|
| 1,5 Jahre | 2,03 | 1,34 |
| 3 Jahre | 1,44 | 0,95 |
| 5 Jahre | 1,11 | 0,74 |
| 10 Jahre | 0,79 | 0,52 |
| 15 Jahre | 0,64 | 0,42 |

Realistische Devisen-Faktoren liegen laut Forschung eher bei 0,3 bis 0,6, kombiniert etwas darüber. Folgen:

- **Nur die lange Historie kann einen Effekt belegen.** Eine Vorwärtsphase von 1 bis 2 Jahren kann das nie, auch wenn
  der Effekt echt ist. Das gilt auch für die bisherigen Vorwärtstests im Dashboard und für den Termin 01.07.2027 im Forex-Tool.
- **Vorwärtsphase ab 2026 dient als Funktionsprüfung:** Läuft der Score ohne Datenfehler, verhält er sich wie im Test,
  bricht er nicht völlig ein (Rendite nicht unter der 5-%-Spanne der historischen Verteilung für denselben Zeitraum).
- Auch „nicht bestanden“ heißt nur: kein Nachweis, nicht „wirkt sicher nicht“.

## 8. Was das Ergebnis auf der Seite bedeutet

- **Bestanden:** Score und Shortlist erscheinen als „historisch geprüft“, mit der gemessenen Rendite und Spanne.
- **Nicht bestanden:** Score und Shortlist bleiben als Ordnungshilfe sichtbar, klar markiert „keine Vorhersagekraft
  belegt“. Es werden nie Wahrscheinlichkeiten oder Prozentzahlen gezeigt, die mehr Sicherheit vortäuschen.

## 9. Was aus dem Forex-ML-Tool übernommen wird

Übernommen: EZB-Kurse für 28 Paare (`connectors.py`), 2- und 10-jährige Renditen aus Originalquellen (`extended_data.py`),
Ergänzung der Leitzinsen nach Ende der BIS-Reihen (Fed, Bank of Canada, RBA), Zeitstempel-Logik `asof_rows`
(`features.py`), Block-Bootstrap (`validation.py`). Datenquellen wie im Forex-Tool aus Originalquellen statt FRED, wo möglich.

Nicht übernommen: Streamlit-Oberfläche, Drei-Klassen-Modelle (Random Forest, XGBoost), Schattenprüfung und
Windows-Aufgabe. Das Forex-Tool läuft bis Etappe Z5 unverändert weiter.

## Ergebnis (09.12.2026, Claude, `pruefung_score.py`, Details in `daten/pruefung_score.json`)

**Haupthypothese nicht bestanden.** Gleichgewichteter Score 2011 bis 2025 (782 Freitage): +0,61 % pro Jahr nach Kosten
(brutto +1,70 %, Kosten 1,08 %), Sharpe 0,13, einseitige Untergrenze −1,11 %, p = 0,28. Der Score bleibt auf der Seite als
Ordnungshilfe, markiert „keine Vorhersagekraft belegt“ (Abschnitt 8).

ML-Herausforderer (Ridge): −0,10 % pro Jahr, schlägt die Gleichgewichtung nicht. Kein Einzelfaktor nach Holm signifikant positiv.

Nur zur Einordnung, nicht als Nachweis (nach dem Blick auf die Ergebnisse, deshalb Forschung): Zentralbank-Bias (−3,3 % p. a.),
Zinsrichtung (−2,2 %) und Momentum (−2,2 %) liefen in die Gegenrichtung des vorab festgelegten Vorzeichens. Diese Beobachtung darf
nur mit Daten geprüft werden, die hier nicht verwendet wurden (z. B. 1999 bis 2010), und nur mit vorher festgelegtem Protokoll.

## Änderungsprotokoll

- 09.12.2026: Erste Fassung (Claude), von Fynn am 09.12.2026 ohne Änderungen freigegeben. Gilt ab diesem Commit als festgelegt.
- 09.12.2026 (Claude, von Fynn freigegeben, vor jeder Auswertung): Faktor Zinsrichtung bei NZD mit dem 3-Monats-Zins
  (OECD, monatlich) statt der 2-jährigen Rendite. Grund: Die RBNZ sperrt automatische Abrufe, eine andere freie Quelle für
  die 2-jährige NZD-Rendite gibt es nicht. Reine Datenfrage, keine Ergebnisse gesehen. Außerdem gilt beim Euro als Leitzins
  der EZB-Einlagesatz (der seit Jahren maßgebliche Geldmarktzins), sonst überall der BIS-Leitzins.
- 09.12.2026 (Claude, Etappe Z3, vor jeder Renditeauswertung, keine Ergebnisse gesehen): Präzisierungen der Umsetzung,
  festgeschrieben im Code `pruefung_score.py` desselben Commits.
  - Rendite: Summe der Log-Tagesrenditen gegen USD plus Leitzinsdifferenz des Vortags × Kalendertage / 360.
  - Kosten: 0,03 % auf jede gehandelte Währungsseite, gerechnet auf die Gewichtsänderung beim Tranchenwechsel (Öffnen,
    Schließen, Drehen). Swap-Abschlag 0,5 % pro Jahr auf das gehaltene Volumen einer Seite (entspricht den gehaltenen Paaren).
  - Test: Kreis-Block-Bootstrap des Tagesmittels nach Kosten, Blocklänge 63 Kurstage, 9.999 Ziehungen, Startwert 20261209.
    Bestanden, wenn das 5-%-Quantil über 0 liegt. Rangkorrelation: Wochenwerte, Blocklänge 13 Wochen.
  - Fehlender Faktorwert einer Währung zählt als 0 (Mitte). Bei Gleichstand im Score entscheidet die feste Reihenfolge der Währungen.
  - ML-Herausforderer: Ridge ohne Achsenabschnitt auf den 11 skalierten Rängen, Strafe 0,1 × Zahl der Trainingszeilen (keine
    Abstimmung), Zielgröße die bereinigte 20-Tage-Rendite. Training ab Juli 2009 nur mit Wochen, deren Ausstieg vor dem 1. Januar
    des Testjahres lag. „Schlägt die Gleichgewichtung“ heißt: einseitige 95-%-Untergrenze der täglichen Renditedifferenz
    (Ridge minus Gleichgewichtung, beide nach Kosten) über 0.
- 09.12.2026 (Claude, auf Fynns Wunsch, nach dem Z3-Ergebnis): COT in der Live-Anzeige so aktuell wie möglich. Ab dem
  Freitag 27.11.2026 zählt ein COT-Bericht schon am Freitag seiner Veröffentlichung (Stichtag Dienstag + 3 Tage), sobald er
  geladen ist (`faktoren.COT_LAG_LIVE`, `LIVE_AB`). Fehlt er noch (CFTC noch nicht veröffentlicht oder verspätet), gilt
  automatisch der vorige, und die Seite zeigt einen Hinweis. Alle Freitage davor, also der ganze Z3-Prüfzeitraum, bleiben bei der
  vorsichtigen Regel (Dienstag + 6 Tage). Das Z3-Ergebnis ist davon nicht berührt. Grund: Die Seite dient der Wochenplanung am
  Wochenende, der Freitagsbericht ist dann bekannt.
- 11.12.2026 (Claude, auf Fynns Wunsch nach einer Gegenprüfung durch Codex, vor dem ersten Signal des Vorwärtstests):
  - Ampel-Foto (`ampel_foto.py`, `daten/ampel_fotos.csv`): Jeder Lauf von Samstag bis Montag hält die Ampel des letzten
    Freitags so fest, wie die Seite sie zeigt, mit Uhrzeit (UTC) und Regelversion. Ein weiteres Foto nur, wenn die Seite
    danach etwas anderes zeigt. Fotos werden nie geändert. Der Abgleich „mit/gegen die Ampel“ im Journal nutzt ab dem
    12.12.2026 diese Fotos (bei zwei Fotos das jüngste bis zum Einstiegstag). Ältere Trades bleiben aus den heutigen Daten
    nachgerechnet und sind auf der Seite so gekennzeichnet. Grund: Nachträglich korrigierte Daten konnten die Ampel alter
    Freitage verschieben.
  - Vorwärtstest Ampel (Regel bleibt A1-v1): Ø Ergebnis, Trefferquote und Summe jetzt aus den Wochenwerten, so wie im
    Regeltext unter „Auswertung“ festgelegt und auf derselben Grundlage wie der Zufallstest (vorher je Signal). Neue Spalte
    `erfasst_um` mit der Uhrzeit der Erfassung. Noch kein Signal erfasst, also keine Ergebnisse gesehen.
- 13.12.2026 (Claude, Verbesserungsplan 8a): Faktor-Archiv (`ampel_foto.py`, `daten/ampel_faktoren.csv`). Jeder Lauf von
  Samstag bis Montag hält je Währung und Faktor Stimme, skalierten Rang und Rohwert des letzten Freitags fest, mit Uhrzeit
  (UTC), Regelversion und Code-Stand. Ein weiterer Stand nur, wenn sich eine Stimme, ein Wert oder die Regelversion ändert.
  Nur anhängen. An A1-v1, den Ampel-Fotos und dem Vorwärtstest ändert sich nichts.
- 13.12.2026 (Claude, Verbesserungsplan 8c, **vor** der Rechnung festgelegt): Neue Version **Z3-v2** neben dem Ergebnis Z3.
  Haupthypothese, Zeitraum 2011 bis 2025, Kosten, Bootstrap und Bestehensregel bleiben wie in Abschnitt 5. Geändert wird nur:
  1. **Kapitalgrenze:** Eine Tranche endet nicht mehr nach 20 EZB-Kurstagen, sondern mit dem ersten Fixing ab Montag + 28 Tage,
     also genau dann, wenn die Tranche desselben Platzes neu startet. So sind nie mehr als vier Viertel aktiv (vorher an
     Feiertagen fünf). Nebenhorizonte entsprechend 1 und 2 Wochen statt 5 und 10 Kurstage, ebenso Rangkorrelation und
     ML-Herausforderer.
  2. **Verzögerungen:** Faktoren über die geschützte Rückrechnung H2 (`faktoren.historie()`). Belegte Veröffentlichungstage
     gibt es erst seit Dezember 2026, für 2011 bis 2025 ändert das voraussichtlich wenig; die Zahl der abweichenden Werte wird
     berichtet.
  3. **Neue Nebenauswertung „später bekannt“:** alle Makrowerte (Inflation, Arbeitsmarkt, BIP, Leistungsbilanz) 30 Tage
     später verfügbar als bisher (größte dokumentierte Lücke bisher 21 Tage).
  Ergebnis in `daten/pruefung_score_z3v2.json`, wird in jedem Fall berichtet. Z3 und `daten/pruefung_score.json` bleiben
  unverändert, die Seite zeigt bis auf Weiteres das Z3-Urteil.
- 13.12.2026 (Claude): **Ergebnis Z3-v2** (`pruefung_score.py v2`, `daten/pruefung_score_z3v2.json`): **Haupthypothese
  nicht bestanden.** +0,50 % pro Jahr nach Kosten (brutto +1,57 %, Kosten 1,07 %), Sharpe 0,10, einseitige Untergrenze
  −1,20 %, p = 0,317. Kapital: Z3 lag an 290 Kurstagen über dem vollen Einsatz (bis 125 %), Z3-v2 an keinem. H2 ändert für
  2011 bis 2025 keinen der 68.816 Faktorränge. Makro 30 Tage später: +0,40 % pro Jahr, p = 0,352. Kein Einzelfaktor nach
  Holm signifikant, Ridge schlägt die Gleichgewichtung nicht. Das Urteil von Z3 bleibt damit gleich: keine Vorhersagekraft
  belegt. Z3 selbst ließ sich mit dem geänderten Code unverändert nachrechnen.
