# Prüfprotokoll T2: Ampel und stärkste Paare regelgetreu testen (festgelegt 13.12.2026, Claude)

Verbesserungsplan Punkt 8b. Dieses Protokoll wird **vor** jeder Rechnung mit Renditen festgelegt und mit Git-Zeitstempel
gespeichert. Bis dahin wurde für T2 keine Rendite gerechnet. Was nach dem Blick auf Ergebnisse geändert wird, zählt als
Forschung und steht unten im Änderungsprotokoll mit Datum und Grund.

Unverändert bleiben: das Prüfprotokoll Z0 mit dem Ergebnis Z3 (`PRUEFPROTOKOLL.md`), die Ampel A1-v1, die Ampel-Fotos, das
Faktor-Archiv und der laufende Vorwärtstest A1-v1. Die Korrektur des Rangtests Z3 (Feiertage, Verzögerungen) ist Punkt 8c und
bekommt dort eine eigene Version.

## 1. Frage

Hätte es sich nach Kosten gelohnt, den Paaren zu folgen, die die Seite am Wochenende zeigt, so wie sie sie zeigt?
Getestet wird die Regel der Seite, nicht der Score aus Z3.

## 2. Was ehrlich vorab gesagt werden muss

- **2011 bis 2025 ist kein unberührter Zeitraum.** Z3 hat dort den Score geprüft, die Gegenprüfung vom 13.12.2026 hat dort
  die klaren Paare ohne Kosten gemessen (+0,150 % je Signalwoche nach 4 Wochen, 95-%-Spanne −0,069 % bis +0,377 %).
  T2 misst dort regelgetreu und mit Kosten, ist aber kein neuer, unabhängiger Nachweis.
- **Unbenutzt ist nur Juli 2009 bis Dezember 2010** (rund 78 Freitage, Faktoren vollständig). Früher geht es mit den
  gespeicherten Daten nicht: Leitzinsen und Renditen liegen erst ab 2009 vor, BIP und Leistungsbilanz ab 2005, reale
  Wechselkurse ab 2000. Eine Verlängerung nach hinten ist nur erlaubt, wenn sie **vor** jeder Rendite-Rechnung gebaut und
  ihre Abdeckung festgehalten wird (siehe Abschnitt 9).
- **Die historischen Daten sind heutige, teils revidierte Stände.** Eine vollständige Rekonstruktion früherer Stände ist
  nicht Teil des Plans. Abschnitt 7 enthält deshalb eine Variante nur mit Marktdaten, die nicht revidiert werden.
- **Die Trennschärfe ist begrenzt** (Prüfprotokoll Z0, Abschnitt 7): Bei 15 Jahren braucht es eine Sharpe-Ratio von etwa
  0,64, um einen echten Effekt mit 80 % Wahrscheinlichkeit zu erkennen. „Nicht bestanden“ heißt nur: kein Nachweis.

## 3. Signale (so, wie die Seite sie zeigt)

- **Stichtag:** jeder Freitag, mit allen Werten, die bis Freitag 23:59 UTC als verfügbar gelten (Abschnitt 5).
- **Faktoren und Ampel:** genau die Regel A1-v1 (`faktoren.py`, `fundamental_seite.stimmung`): 11 Faktoren als Rang,
  Stimme long ab +0,43, short bis −0,43, Ampel Long oder Short bei mindestens 2 Stimmen Mehrheit.
- **Paare:** alle 28 Paare in Marktschreibweise, Einstufung wie `fundamental_seite.paar` (klar, eher, neutral),
  Reihenfolge wie `fundamental_seite.paare` (klar vor eher, größerer Abstand zuerst, dann Alphabet).
- **Drei Gruppen, getrennt ausgewertet:**
  - **T Top-Auswahl:** die bis zu 3 ersten Paare der Reihenfolge ohne neutrale, nur Paare, bei denen beide Währungen
    Faktorwerte haben. Genau das, was unter „Stärkste Paare der Woche“ steht.
  - **K Klare Paare:** alle klaren Paare der Woche.
  - **E Eher-Paare:** alle „eher“-Paare der Woche.
- Wochen ohne Paar in einer Gruppe zählen in dieser Gruppe nicht mit (nicht als 0). Ihre Zahl wird berichtet.

## 4. Handel und Rendite

- **Kurse:** EZB-Referenzkurse (`daten/fx_kurse.csv`, Fixing gegen 14:15 Uhr deutscher Zeit), Paarkurs aus zwei EZB-Kursen.
  Das sind Vergleichswerte, keine ausführbaren Handelspreise. Die Kosten in Abschnitt 6 decken den Abstand zum handelbaren
  Kurs pauschal ab.
- **Einstieg:** erstes Fixing ab Montag nach dem Signal-Freitag. Im Vorwärtsteil (Abschnitt 10) zusätzlich nie vor dem
  Zeitpunkt, an dem das Signal festgehalten wurde: Liegt die Erfassung nach dem Montagsfixing, gilt das nächste Fixing.
  Kein Einstieg in der Vergangenheit.
- **Ausstieg:** nach 1, 2 und 4 Wochen mit dem ersten Fixing ab Montag + 7, 14 und 28 Tagen. Jede Haltedauer wird
  getrennt ausgewertet. **Haupthorizont 4 Wochen** (Fynn hält 1 bis 4 Wochen).
- **Rendite je Trade:** Log-Kursänderung in Signalrichtung, plus Zinsertrag, minus Kosten (Abschnitt 6), in Prozent.
- **Je Woche:** Durchschnitt aller Trades der Gruppe in dieser Woche, jede Woche gleich gewichtet. Paare einer Woche hängen
  zusammen (gemeinsame Währungen, siehe Gleichlauf auf der Seite), deshalb ist die Woche die Einheit, nicht der Trade.

## 5. Veröffentlichungs- und Abrufverzögerungen

- Grundlage ist die geschützte Rückrechnung H2 (`faktoren.historie()` über `rueckblick.py`): Jeder Wert zählt erst ab
  seinem belegten Veröffentlichungstag. Wo kein belegter Tag vorliegt, gilt die übliche Verzögerung plus 7 Tage
  Sicherheitsabstand. Tägliche Renditen ab dem Folgetag (Australien 3 Tage), Leitzinsen ab Wirksamkeit + 2 Tage,
  COT bis 27.11.2026 ab Dienstag + 6 Tage.
- **Abrufverzögerung:** Der reguläre Lauf startet täglich 06:15 UTC. Ein Freitagssignal beruht damit auf dem Lauf vom
  Samstagmorgen. Werte, die erst nach Freitag 23:59 UTC erscheinen, zählen für diesen Freitag nicht.
- **Prüfvariante „später bekannt“:** alle Makrowerte und COT 7 Tage später als oben (Nebenauswertung, Abschnitt 7).

## 6. Kosten (vorab festgelegt)

Kosten je Trade, einmal für Einstieg und Ausstieg zusammen:

| Paarklasse | Paare | Spread | 
|---|---|---:|
| Hauptpaare eng | EUR/USD, USD/JPY | 1,0 Pip |
| Hauptpaare | GBP/USD, AUD/USD, NZD/USD, USD/CAD, USD/CHF, EUR/GBP, EUR/JPY | 1,5 Pips |
| Kreuzpaare | alle übrigen 19 Paare | 3,0 Pips |

- **Gebühr:** keine eigene Gebühr (gestrichen am 13.12.2026, siehe Änderungsprotokoll).
- **Umrechnung:** Pips in Prozent mit dem Kurs beim Einstieg (JPY-Paare 0,01, sonst 0,0001).
- **Swap:** Zinsdifferenz der Leitzinsen (gekaufte minus verkaufte Währung, Stand am Einstieg) × Kalendertage / 360,
  abzüglich 0,5 % pro Jahr Aufschlag des Brokers. Die Zinsdifferenz zählt nur hier, einmal. Kursbewegung und Zins werden
  nicht doppelt gerechnet.
- **Höhere Kosten (Nebenauswertung):** Spreads doppelt, Swap-Aufschlag 1,5 % pro Jahr.
- Berichtet wird immer **vor und nach Kosten**.
- Bezug: Fynn handelt über MetaTrader 5 auf einem Funded Account bei FTMO. Die Werte oben sind bewusst vorsichtige,
  übliche Annahmen und wurden nicht mit der aktuellen Preisliste von FTMO abgeglichen. Die Variante mit höheren Kosten
  fängt Abweichungen ab.

## 7. Haupthypothese (genau eine) und Nebenauswertungen

**Haupthypothese:** Die Top-Auswahl (Gruppe T) bringt bei 4 Wochen Haltedauer nach Standardkosten im Zeitraum
**2011 bis 2025** im Durchschnitt je Signalwoche eine positive Rendite.

- **Test:** kreisförmiger Block-Bootstrap über ganze Wochen, Blöcke von 13 Wochen (ein Quartal; deckt die überlappenden
  4-Wochen-Haltezeiten und den Zusammenhang der Paare einer Woche ab), 9.999 Ziehungen, Startwert 20261213.
  **Bestanden**, wenn die einseitige 95-%-Untergrenze des Wochendurchschnitts über 0 liegt.
- **Berichtet:** Zahl der Wochen und Trades, Ø Rendite je Woche vor und nach Kosten, Trefferquote der Wochen, 95-%-Spanne,
  p-Wert, Ergebnis je Jahr.

**Nebenauswertungen** (entscheiden nicht über „bestanden“, p-Werte nach Holm korrigiert):

1. Gruppen K und E bei 4 Wochen.
2. Alle drei Gruppen bei 1 und 2 Wochen.
3. Höhere Kosten (Abschnitt 6).
4. Teilzeiträume 2011 bis 2017 und 2018 bis 2025.
5. Variante „später bekannt“ (Abschnitt 5).
6. Variante nur mit Marktdaten, die nicht revidiert werden: Carry, Zentralbank-Bias, Zinsrichtung, Momentum, COT,
   Saisonalität (gleiche Stimm- und Paarregel).
7. **Unbenutzter Zeitraum** Juli 2009 bis Dezember 2010, Gruppe T, 4 Wochen, nach Kosten.

## 8. Vergleich mit einfachen Varianten (Ausführung in 8e)

Gleicher Zeitraum, gleiche Kurse, Einstiege, Haltedauern und Kosten. Jede Variante bildet je Freitag einen Wert je Währung:

- **Carry:** Rang des Leitzinses.
- **Momentum:** Rang des Faktors Momentum (3 und 12 Monate ohne letzten Monat).
- **Makro:** Durchschnitt der Ränge Inflation, Arbeitsmarkt, BIP, Leistungsbilanz.
- **Score Z3:** gleichgewichteter Durchschnitt aller 11 Ränge.

Aus jedem Wert dieselbe Top-Auswahl: die 3 stärksten gegen die 3 schwächsten Währungen (9 Paare), davon die 3 mit dem größten
Abstand, bei Gleichstand das Alphabet, Richtung stark gegen schwach. Verglichen wird je Woche die Rendite der Ampel-Auswahl T
mit der jeweiligen Variante (Differenz, gleicher Bootstrap, Holm). Das ist Einordnung, kein Ersatz für die Haupthypothese.

## 9. Datenabdeckung vor 2011

Vor jeder Rendite-Rechnung wird festgehalten, ab welchem Freitag alle 11 Faktoren für mindestens 6 Währungen vorliegen
(Stand 13.12.2026: ab 03.07.2009 durchgehend). Werden Leitzinsen und Renditen nach hinten verlängert, kommt die zusätzliche
Zeit zum unbenutzten Zeitraum (Nebenauswertung 7), aber nur, wenn die Abdeckung vorher dokumentiert ist und die Quelle frei
und erlaubt ist. Fehlen Faktoren, wird nicht geschätzt.

## 10. Vorwärtsteil ab dem 11.12.2026

Grundlage sind die Wochenendstände aus `daten/ampel_faktoren.csv` (Faktor-Archiv, Punkt 8a) und `daten/ampel_fotos.csv`.
Die Top-Auswahl wird aus dem jüngsten Stand vor dem Einstieg gebildet. Einstieg und Ausstieg wie Abschnitt 4, mit der Regel
„kein Einstieg vor der Erfassung“. Auswertung wie oben, zuerst als Funktionsprüfung (Prüfprotokoll Z0, Abschnitt 7).
Der Vorwärtstest A1-v1 läuft unverändert daneben.

## 11. Was das Ergebnis auf der Seite bedeutet

- Anzeige aufklappbar im Reiter „Vorwärtstest“, in einfachen Worten, vor und nach Kosten. Keine Gewinnwahrscheinlichkeiten.
- **„Historisch gestützt“** nur, wenn die Haupthypothese bestanden ist **und** der unbenutzte Zeitraum nach Kosten im
  Durchschnitt positiv ist. Sonst bleibt der Hinweis „keine Vorhersagekraft belegt“.
- Ergebnisse werden in jedem Fall berichtet, auch wenn sie schlecht sind.

## 12. Ergebnis (Verbesserungsplan 8d, 13.12.2026, Claude)

Gerechnet mit `pruefung_t2.py`, Ergebnis in `daten/pruefung_t2.json`, zweiter Lauf identisch. Alle Werte je Signalwoche,
Durchschnitt der Trades einer Woche, in Prozent.

**Haupthypothese: nicht bestanden.** Top-Auswahl, 4 Wochen, 2011 bis 2025: 780 Wochen (2 ohne Paar), 2.340 Trades.
Vor Kosten +0,146 %, nach Kosten +0,083 % je Woche (Kurs +0,143 %, Zins +0,003 %, Kosten 0,064 % je Trade). 95-%-Spanne
−0,141 % bis +0,310 %, einseitige Untergrenze −0,103 %, p = 0,237. Positive Wochen 50 %, positive Trades 51 %.
Jahre nach Kosten: 2011 −0,41, 2012 −0,63, 2013 +0,12, 2014 +0,00, 2015 +0,29, 2016 +0,94, 2017 +0,16, 2018 −0,14,
2019 −0,03, 2020 +1,00, 2021 −0,03, 2022 +0,43, 2023 −0,17, 2024 +0,12, 2025 −0,42.

Nebenauswertungen (nach Kosten, p einseitig, nach Holm):

| Auswertung | Wochen | vor Kosten | nach Kosten | p | p Holm |
|---|---:|---:|---:|---:|---:|
| Klare Paare, 4 Wochen | 747 | +0,153 % | +0,091 % | 0,213 | 1,000 |
| Eher-Paare, 4 Wochen | 777 | +0,103 % | +0,040 % | 0,236 | 1,000 |
| Top-Auswahl, 1 Woche | 780 | +0,038 % | +0,003 % | 0,469 | 1,000 |
| Klare Paare, 1 Woche | 747 | +0,062 % | +0,028 % | 0,230 | 1,000 |
| Eher-Paare, 1 Woche | 777 | +0,043 % | +0,010 % | 0,313 | 1,000 |
| Top-Auswahl, 2 Wochen | 780 | +0,089 % | +0,044 % | 0,247 | 1,000 |
| Klare Paare, 2 Wochen | 747 | +0,103 % | +0,060 % | 0,176 | 1,000 |
| Eher-Paare, 2 Wochen | 777 | +0,064 % | +0,021 % | 0,267 | 1,000 |
| Top, 4 Wochen, höhere Kosten | 780 | +0,146 % | −0,020 % | 0,571 | 1,000 |
| Top, 4 Wochen, 2011 bis 2017 | 364 | +0,135 % | +0,071 % | 0,328 | 1,000 |
| Top, 4 Wochen, 2018 bis 2025 | 416 | +0,157 % | +0,092 % | 0,291 | 1,000 |
| Top, 4 Wochen, Makro und COT 7 Tage später | 781 | +0,124 % | +0,060 % | 0,299 | 1,000 |
| Top, 4 Wochen, nur Marktdaten | 771 | +0,086 % | +0,023 % | 0,425 | 1,000 |
| Top, 4 Wochen, unbenutzt 07/2009 bis 12/2010 | 79 | +1,039 % | +0,977 % | 0,000 | 0,000 |

Einordnung:
- Die klaren Paare vor Kosten (+0,153 %) treffen die Gegenprüfung vom 13.12.2026 (+0,150 %). Die Rechnung passt zusammen.
- Alles liegt leicht im Plus, aber nie belastbar. Die Kosten nehmen gut 40 % des Ertrags, mit doppelten Spreads ist er weg.
- Der unbenutzte Zeitraum ist deutlich positiv (2009 +1,46 %, 2010 +0,74 % je Woche, 65 % positive Wochen). Getragen wird
  das vor allem von starken Australischen und Neuseeland-Dollars gegen Euro und Yen nach der Finanzkrise. 79 Wochen sind
  eine einzige Marktphase, und die Makrodaten sind heutige, revidierte Stände. Das ist ein Hinweis, kein Nachweis.
- **Seite:** Die Haupthypothese ist nicht bestanden, deshalb bleibt nach Abschnitt 11 „keine Vorhersagekraft belegt“.
- **Vorwärtsteil:** Funktionsprüfung läuft. Erster Stand 11.12.2026 (erfasst 13.12. 14:19 UTC): AUD/USD short,
  AUD/CAD short, GBP/AUD long, Einstieg 14.12.2026. Noch kein Trade abgeschlossen.

## 13. Vergleich mit einfachen Varianten (Verbesserungsplan 8e, 13.12.2026, Claude)

Gleiche Kurse, Einstiege, 4 Wochen und Standardkosten, Signale 2011 bis 2025, je Variante die Top-3-Bildung aus Abschnitt 8.
„Ampel minus Variante“ ist der Wochen-Unterschied nach Kosten, gleicher Bootstrap, p nach Holm über die 4 Vergleiche.

| Variante | Wochen | vor Kosten | nach Kosten | Wochen im Plus | Ampel minus Variante | p Holm |
|---|---:|---:|---:|---:|---:|---:|
| Ampel (Gruppe T) | 780 | +0,146 % | +0,083 % | 50 % | – | – |
| Carry (Leitzins) | 782 | +0,215 % | +0,146 % | 56 % | −0,067 % | 1,000 |
| Momentum | 782 | −0,069 % | −0,132 % | 47 % | +0,211 % | 0,410 |
| Makro | 782 | +0,075 % | +0,012 % | 50 % | +0,072 % | 0,745 |
| Score Z3 | 782 | +0,142 % | +0,079 % | 52 % | −0,000 % | 1,000 |

Einordnung: Die Ampel ist gegen keine Variante belegt besser. Die reine Zinsauswahl lag vorn, ist für sich aber auch nicht
belastbar (p = 0,133 ohne Korrektur). Das ist Einordnung, kein neuer Test (Abschnitt 8). Die Seite zeigt Rückblick, Vergleich
und den Vorwärtsteil seit 8e aufklappbar im Reiter „Vorwärtstest“; der Vorwärtsteil wird bei jedem Lauf frisch gerechnet.

## Änderungsprotokoll

- 13.12.2026 (Claude): Mit Fynns Freigabe eingefroren mit dem ersten Commit dieser Datei. Vorher keine Rendite für T2 gerechnet.
- 13.12.2026 (Claude, auf Fynns Wunsch, weiterhin vor jeder Rendite-Rechnung): Gebühr von 0,005 % je Trade gestrichen. Fynn
  kennt bei seinem Konto keine Gebühr von etwa 5 US-Dollar je Lot. Die Variante mit höheren Kosten verdoppelt nur noch die
  Spreads und erhöht den Swap-Aufschlag.
- 13.12.2026 (Claude, Verbesserungsplan 8d, **vor** jeder Rendite-Rechnung): Abdeckung nach Abschnitt 9 festgehalten. Mit
  der Rückrechnung H2 liegen alle 11 Faktoren an allen 861 Freitagen vom 03.07.2009 bis 26.12.2025 vor, je Faktor für
  mindestens 7 der 8 Währungen. H2 weicht in diesem Zeitraum bei keinem der 75.768 Faktorränge von A1 ab. Leitzinsen und
  Renditen werden nicht nach hinten verlängert, der unbenutzte Zeitraum bleibt 03.07.2009 bis 25.12.2010.
  Auslegung ohne Regeländerung: „Später bekannt“ (Abschnitt 5) verschiebt Inflation, Arbeitsmarkt, BIP, Leistungsbilanz,
  reale Wechselkurse und COT um 7 Tage; Leitzinsen, Renditen und Kurse sind Tageswerte des Marktes und bleiben. Der
  Leitzins für den Swap ist der am Einstiegstag gültige Satz. Im Vorwärtsteil gilt als Fixing 14:15 Uhr deutscher Zeit.
  Hinweis zur Ehrlichkeit: Der ML-Herausforderer in Z3 hat 2009 und 2010 als Trainingsdaten für seine Gewichte genutzt.
  Die Ampel und ihre Paare wurden dort nie mit Renditen gemessen.
- 13.12.2026 (Claude, Verbesserungsplan 8e, **vor** der Rechnung der Vergleichsvarianten): Auslegung ohne Regeländerung.
  Haben Währungen bei einer Variante denselben Wert (etwa gleiche Leitzinsen), entscheidet bei der Wahl der 3 stärksten und
  3 schwächsten das Alphabet der Währung. Fehlt einer Währung der Wert, nimmt sie nicht teil; unter 6 Währungen mit Wert gibt
  es in dieser Woche keine Auswahl. Makro ist der Durchschnitt der vorhandenen der vier Ränge.
- 20.12.2026 (Claude, Umsetzungsfehler, keine Regeländerung): Abschnitt 8 verlangt Holm über die vier Vergleiche. Der Code
  setzte „Ampel besser“ bisher schon bei unkorrigierter Untergrenze über 0. Jetzt nur noch bei p nach Holm unter 0,05. Am
  gespeicherten Ergebnis ändert das nichts (alle vier p nach Holm 0,41 bis 1,0, „Ampel besser“ war und bleibt überall nein).
