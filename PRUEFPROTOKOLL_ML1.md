# Prüfprotokoll ML1-v1: ein einfaches Lernmodell gegen A1, A2, A3 und einfache Regeln

Festgelegt am 29.12.2026 (Claude, Opus 5.6), vor der ersten Rechnung. Verbesserungsplan 2, Punkt 8.
Nach der Rechnung wird hier nichts mehr geändert. Nachträge kommen nur unter „Änderungsprotokoll“.

## 1. Frage

Findet ein Modell, das aus der Vergangenheit lernt, mit denselben elf Faktoren bessere Paare als die
Ampel A1, die alle Faktoren gleich zählt?

## 2. Was schon bekannt ist

- Ein lineares Lernmodell (Ridge) wurde in Z3 und Z3-v2 schon geprüft. Es war nicht besser als die
  Gleichgewichtung. ML1 wiederholt das nicht, sondern prüft Schwellen und Kombinationen von zwei
  Faktoren. Das kann ein lineares Modell nicht abbilden.
- Der Zeitraum 2011 bis 2025 wurde schon oft untersucht (Z3, T2, A2, A3, P5, P6, P9). Er ist nicht mehr
  unberührt. Auch ein gutes Ergebnis wäre deshalb nur ein Hinweis und kein Beweis.
- Das archivierte Forex-ML-Projekt bleibt archiviert. Es wird nichts daraus übernommen.

## 3. Daten

- Faktoren: strenge Rückrechnung aus Punkt 9 (`datenbasis_p9.historie`), Freitage ab 03.07.2009.
- ML1 bekommt die elf Ränge ohne Rechenreste (`datenbasis_p9.gleichstaende`). Fehlende Werte zählen als 0.
- A1, A2, A3 und die einfachen Regeln laufen auf derselben strengen Rückrechnung mit ihren eigenen
  Regeln, unverändert.
- Nur vorhandene, kostenlose Quellen. Kein neuer Abruf.

## 4. Modell

- Zeile: eine Währung an einem Freitag. Eingabe: elf Ränge. Keine Währung und kein Datum als Eingabe.
- Lernziel: Rendite der Währung über 4 Wochen (Einstieg Montag, Kurs plus Zinsdifferenz) minus
  Durchschnitt der acht Währungen (`pruefung_score.ziel`, 4 Wochen nach Kalender).
- Verfahren: 100 kleine Entscheidungsbäume nacheinander (Gradient Boosting, quadratischer Fehler).
  Tiefe 2, Lernrate 0,05, mindestens 5 % der Trainingszeilen je Blatt. Kein Zufall im Verfahren.
- Diese Werte sind fest. Es wird nichts ausprobiert und nichts nachgestellt.

## 5. Zeitliche Trennung

- Testjahre 2014 bis 2025, 626 Freitage. Für jedes Testjahr wird das Modell einmal neu gelernt.
- Gelernt wird nur aus Wochen, deren Ausstieg vor dem 1. Januar des Testjahres liegt.
- Das erste Modell hat damit rund viereinhalb Jahre Lernzeit, danach wächst sie jedes Jahr.

## 6. Handel

- Aus den acht Vorhersagen: 3 stärkste gegen 3 schwächste Währungen, davon die 3 Paare mit dem größten
  Abstand (`pruefung_t2.variante_auswahl`), wie bei den einfachen Regeln in T2.
- Einstieg, 4 Wochen Haltedauer, Spread und Swap-Aufschlag genau wie in T2.
- Jeder Freitag zählt. Hat eine Regel kein Paar, zählt die Woche für sie als 0 %.

## 7. Auswertung

**Hauptfrage:** ML1 minus A1 je Woche nach Kosten. Block-Bootstrap wie T2 (13 Wochen, 9.999 Ziehungen,
Startwert 20261213). Belegt besser nur, wenn die einseitige 95-%-Untergrenze über 0 liegt.

**Nebenfragen** (Holm-Korrektur über alle acht): ML1 größer 0; ML1 minus A2, A3, Carry, Momentum, Makro,
gleich gewichteter Score, Ridge. Ridge ist das alte lineare Modell mit derselben Strafe, gelernt und
gehandelt wie ML1. Es dient nur als Bezug.

**Beschreibend, ohne Test:** 2014 bis 2019 und 2020 bis 2025, hohe Kosten aus T2, Jahreswerte, Anteil der
Wochen mit gleichen Paaren wie A1, Nutzung der Faktoren in den Bäumen.

**Folge:** Ein eigener Vorwärtstest wird nur vorgeschlagen, wenn alle drei Punkte erfüllt sind:
1. Hauptfrage belegt.
2. ML1 auch bei hohen Kosten im Plus.
3. ML1 in beiden Teilzeiträumen besser als A1.

Sonst bleibt es bei diesem Ergebnis. Es gibt keine ML-Ampel auf der Seite und keinen Einfluss auf A1.

## 8. Kontrollen

- **Zeittest:** Werden alle Daten ab einem Testjahr verfälscht, darf sich das Modell für dieses Jahr nicht ändern.
- **Zufallsprobe:** 20 Läufe, bei denen die Lernziele der Wochen vertauscht sind. Im Mittel darf kein
  Gewinn herauskommen. Liegt das Mittel nach Kosten über +0,05 % je Woche, gilt der Lauf als fehlerhaft.
- **Gegenprobe:** Ein künstlich eingebauter Zusammenhang muss gefunden werden.
- Ein zweiter, getrennt geschriebener Rechenweg muss die Wochenwerte treffen.

## 9. Grenzen

- Die Spanne im T2-Rückblick reicht grob 0,2 Prozentpunkte je Woche nach oben und unten. Kleinere
  Unterschiede kann diese Prüfung nicht erkennen. „Nicht belegt“ heißt daher nicht „gleich gut“.
- Vor Dezember 2026 fehlen die Erstwerte der Wirtschaftszahlen. Spätere Korrekturen können alle
  Ergebnisse schönen, ein lernendes Modell womöglich stärker.

## Änderungsprotokoll

**29.12.2026, nach dem Lauf, vor der Nachprüfung.** Die Abschnitte 1 bis 9 sind unverändert (SHA-256 der
Fassung vor diesem Eintrag: `af0dc20c43b58ceba5a01ad09f2ba518b942574fb9ebec5ffeada5f96620a2cd`).

Die Zufallsprobe hat die Grenze verletzt: +0,0663 % je Woche statt höchstens +0,05 %. Der Lauf gilt damit
vorerst als fehlerhaft. Vermutung: Beim Vertauschen ganzer Wochen behält jede Währung ihre eigenen
Renditen. Ein dauerhafter Trend einer Währung bleibt so erhalten und ist lernbar, ganz ohne Blick in die
Zukunft. Vor der Nachprüfung festgelegt:

1. **Volle Zufallsprobe:** 20 Läufe, zusätzlich werden die acht Werte innerhalb jeder Woche vertauscht. Damit
   ist jeder Zusammenhang weg. Gleiche Grenze: Mittel nach Kosten höchstens +0,05 %.
2. **Zeittest mit echten Daten:** Alle Lernziele ab jedem Testjahr werden verfälscht. Keine Prognose dieses
   Jahres darf sich ändern.
3. **Erklärung:** Eine Auswahl nur nach der bisherigen Durchschnittsrendite jeder Währung, ohne Faktoren.
   Nur beschreibend.
4. **Zweiter Rechenweg** wie in Abschnitt 8.

Verletzt 1, 2 oder 4 die Vorgabe, wird kein ML1-Ergebnis auf der Seite gezeigt. Die Hauptzahlen werden nicht
neu gerechnet und die Bewertung aus Abschnitt 7 ändert sich nicht.
