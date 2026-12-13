# Prüfprotokoll A2: bereinigte Ampel (eingefroren 13.12.2026)

Verbesserungsplan Punkt 3b. Fynn hat am 13.12.2026 den Weg „Bereinigen“ gewählt. Dieses Protokoll legt die Regeln **vor**
jeder Rechnung mit A2 fest. Nach dem Einfrieren (Commit mit Fynns Freigabe) gilt jede Änderung als neue Version oder steht
mit Datum und Grund im Änderungsprotokoll.

Unverändert bleiben: die Ampel A1-v1 auf der Seite, ihre Fotos, das Faktor-Archiv, der Vorwärtstest A1-v1 und T2.
A2 läuft als eigene Version **daneben** und ersetzt A1 nicht automatisch.

## 1. Warum

Die Analyse 3a (`analyse_gewichtung.py`, 2011 bis 2025) zeigt genau eine echte Doppelung: Zentralbank-Bias und
Zinsrichtung stimmen in 78 % der Fälle gleich (Rangkorrelation +0,36). Beide beruhen auf der Richtung der Zinsen. Heute
zählen sie als zwei Stimmen. A2 zählt diese Information nur einmal.

Der Rückblick in 3a liefert **kein** Argument für bestimmte Gewichte. A2 ist deshalb bewusst die kleinste Änderung, die das
gemessene Problem behebt, und nicht aus Renditen abgeleitet.

## 2. Regeln A2-v1

- **Faktoren:** 10 statt 11. Neu ist der Faktor **Zinsausblick** (`zinsausblick`): Durchschnitt der skalierten Ränge von
  Zentralbank-Bias und Zinsrichtung, danach neu über die 8 Währungen gerangt (genauso wie heute beim Momentum aus 3 und 12
  Monaten). Damit hat auch der Zinsausblick je Woche 3 Währungen long, 3 short und 2 neutral, wie jeder andere Faktor.
- **Fehlende Werte:** Fehlt einer der beiden Ränge, zählt der andere allein. Fehlen beide, fehlt der Zinsausblick. Es gilt
  wie heute: ein Faktor zählt nur, wenn mindestens 6 Währungen einen Wert haben.
- **Alle anderen 9 Faktoren** unverändert (Leitzins, Momentum, Bewertung, Inflation, Arbeitsmarkt, BIP, Leistungsbilanz,
  COT, Saisonalität).
- **Stimme:** long ab Rang +0,43, short bis −0,43 (unverändert).
- **Ampel:** Long oder Short bei mindestens **2 Stimmen** Vorsprung (unverändert, jetzt von 10).
- **Paare und Top-Auswahl:** wie bei A1 (`fundamental_seite.paar` und `.paare`).
- **Gewicht danach:** Geldpolitik 2 von 10 (20 %), Wachstum, Bewertung und Leistungsbilanz, Momentum und Saisonalität je
  20 %, Inflation und COT je 10 %.

## 3. Gegenspieler sichtbar machen (nur Anzeige, ändert keine Ampel)

In 3a stimmen manche Faktoren meist gegeneinander, weil sie wirtschaftlich zusammenhängen. Geben beide Faktoren eines
dieser Paare bei einer Währung gegensätzliche Stimmen ab, zeigt die Seite bei dieser Währung den Hinweis
„hebt sich auf“:

| Faktoren | Rangkorrelation | gleiche Stimmen | Grund |
|---|---:|---:|---|
| Leitzins und Leistungsbilanz | −0,78 | 0 % | Hochzinswährungen haben meist Defizite |
| Inflation und Leistungsbilanz | −0,48 | 19 % | Hohe Inflation geht oft mit Defiziten einher |
| Momentum und COT | −0,42 | 23 % | Commercials handeln meist gegen den Trend |

Die Liste ist fest (Grenze: Rangkorrelation −0,40 oder stärker). Gilt für A1 und A2 gleich.

## 4. Wo A2 erscheint

- Übersicht und Paare zeigen weiter **A1**. Bei jeder Währung steht im aufgeklappten Teil zusätzlich, was A2 sagt, wenn es
  von A1 abweicht.
- Das Faktor-Archiv hält ab dem Einfrieren auch die Stimmen von A2 fest (Spalte `regel` = `A2-v1`).
- Der Vorwärtsteil von T2 (Top-Auswahl, 1, 2 und 4 Wochen, mit Kosten) läuft für A2 genauso wie für A1, Start am ersten
  Wochenende nach dem Einfrieren.
- Die Anzeige wird vor dem Hochladen als Entwurf gezeigt.

## 5. Prüfung (Punkt 3c)

- **Rückblick 2009 bis 2025** mit der T2-Rechnung wird nach dem Einfrieren **einmal** gerechnet und berichtet, als
  Einordnung. Dieser Zeitraum ist benutzt; das Ergebnis entscheidet nichts.
- **Entscheidend ist der Vorwärtsteil.** Verglichen wird je Woche die Top-Auswahl A2 mit A1 nach Kosten, 4 Wochen
  (Unterschied je Woche, Block-Bootstrap 13 Wochen, 9.999 Ziehungen, Startwert 20261213).
- **Zwischenstände** nach 26 und 52 Signalwochen, nur als Bericht.
- **Wechsel:** A2 ersetzt A1 nie automatisch. Frühestens nach 52 Signalwochen entscheidet Fynn mit den Zahlen. Vorschlag zum
  Wechsel nur, wenn A2 nach Kosten im Schnitt vor A1 liegt **und** die einseitige 95-%-Untergrenze des Unterschieds über
  −0,05 % je Woche liegt (A2 also nicht belegt schlechter ist).
- Ehrlich vorab: Nach einem Jahr ist ein kleiner Unterschied statistisch kaum erkennbar. Das Ergebnis wird in jedem Fall
  berichtet, auch wenn es schlecht ist.

## 6. Ergebnis Rückblick (einmal gerechnet 13.12.2026, `pruefung_a2.py`, `daten/pruefung_a2.json`)

Nur Einordnung, der Zeitraum ist benutzt. Top-Auswahl, 4 Wochen, nach Kosten, je Signalwoche:

| | A2-v1 | A1-v1 |
|---|---:|---:|
| 2011 bis 2025 (781 Wochen) | +0,143 % (p = 0,125) | +0,083 % (p = 0,237) |
| 07/2009 bis 12/2010 (79 Wochen) | +1,048 % | +0,977 % |

- A2 minus A1 je gemeinsamer Woche 2011 bis 2025: +0,060 %, 95-%-Spanne −0,007 % bis +0,130 %, p einseitig 0,043.
  In 437 von 780 Wochen waren die Paare gleich.
- A2 zeigt in 7 % der Währungswochen eine andere Ampel als A1 und in 44 % der Wochen eine andere Top-Auswahl.
- Der Zinsausblick hatte an jedem Freitag Werte für alle 8 Währungen.
- Lesart: ein Hinweis zugunsten von A2, kein Nachweis. A2 allein hat auch im Rückblick keinen belegten Vorsprung
  (Untergrenze −0,059 %). Die Entscheidung bleibt beim Vorwärtsteil (Abschnitt 5).
- Code-Stand `d7362ce18449+lokal`: gerechnet mit dem A2-Code vor seinem Commit; der Commit danach enthält genau diesen Code.

## Änderungsprotokoll

- 13.12.2026 (Claude): Entwurf nach Fynns Wahl „Bereinigen“. Noch keine Rechnung mit A2.
- 13.12.2026 (Claude): Mit Fynns Freigabe eingefroren. Bis hierhin keine Rechnung mit A2.
- 13.12.2026 (Claude), Umsetzung 3c, vor jeder Rechnung festgelegt: Vorwärtsteil A2 ab Signal-Freitag 18.12.2026 (erstes
  Wochenende nach dem Einfrieren). Der Unterschied A2 minus A1 zählt nur Wochen, in denen beide Regeln abgeschlossene Paare
  haben (wie der Variantenvergleich in T2, Abschnitt 13). Spanne und p werden erst ab 26 gemeinsamen Wochen berechnet.
  Das Faktor-Archiv vergleicht jede Regel nur mit ihrem eigenen letzten Stand.
