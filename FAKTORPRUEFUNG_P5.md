# P5 · Was trägt ein einzelner Faktor zur Paarwahl bei?

Explorative Prüfung, am 29.12.2026 vor der Rechnung festgelegt. Diese Jahre sind bereits
ausgewertet worden. Keine Optimierung von Gewichten, Schwellen oder Signalen. Alle
Ergebnisse bleiben getrennt von den Prüfungen und Wochenfotos für A1, A2 und A3.

## Einheit und Daten

Alle Signal-Freitage 2011 bis 2025, je vier Wochen Haltedauer, T2-Einstieg und
Standardkosten. Gleichgewichtete Paare je Woche. Eine gültige Pause zählt als 0 %,
fehlende Daten sind keine Pause. Abbruch bei unvollständigem Wochenraster, zu wenig
Währungen für die Grundrechnung oder unvollständigen Trades. Die gemittelten
Wochenwerte sind keine Kontorendite. Zwei Pausen bei A1 erklären die Abweichung
von der T2-Auswertung über aktive Wochen. T2 auf aktiven Wochen zur Kontrolle.

Hauptrechnung mit faktoren.historie (H2). Keine vollständige Historie der Erstwerte
vor dem Aufbau des Revisionsarchivs. Zur Empfindlichkeitsprüfung dieselbe Rechnung
mit der laufenden, rückwirkend aktualisierten Faktor-CSV. Unterschiede können auch
durch Verfügbarkeitsfristen und Rundung entstehen. Keine Daten aus 2026 für Signale.

## Drei Fragen

1. Elfmal A1 vollständig minus A1 ohne genau einen Faktor. Sonstige Regeln einschließlich
   der Schwelle von zwei Stimmen unverändert. Wie oft ändert sich der Korb einschließlich
   Handelsrichtung, abgesehen von der Reihenfolge? Wie oft wechselt die Währungsampel?
2. Viermal A1 minus die bestehende einfache T2-Auswahl aus Carry, Momentum, Makro
   oder Z3-Score. Anders als bei T2 werden Pausen mitgerechnet.
3. Neunmal eine einfache Vergleichsregel mit Zusatzfaktor minus dieselbe Regel ohne ihn.
   Grundlage ist der Mittelwert der skalierten Ränge für Carry und Momentum. Jeweils
   einen der übrigen neun Ränge gleichgewichtet dazu nehmen. Wenn der Zusatzwert fehlt,
   bleibt der Basiswert. Beide Grundwerte erforderlich, mindestens sechs Währungen.
   Die Paare werden wie bei den T2-Vergleichsregeln ausgewählt. Dies misst eine
   konkrete Ergänzung und keine kausale Wirkung.

## Unsicherheit

Differenzen in Prozentpunkten pro Signalwoche. Für alle 24 Hauptvergleiche gemeinsam
zweiseitige Holm-Korrektur bei 5 %. Kreis-Blockbootstrap mit T2-Parametern (13 Wochen,
9.999 Ziehungen, Startwert 20261213), zweiseitiger p-Wert aus dem Betrag der unter
der Nullhypothese zentrierten Mittelwerte mit Plus-eins-Korrektur. Einfache zentrale
95-%-Spannen je Vergleich ohne Mehrfachkorrektur. 2011 bis 2017, 2018 bis 2025 und
der aktualisierte Datenstand dienen nur als Gegenproben. Positive Werte begünstigen
die erstgenannte Variante. Ein fehlender Nachweis bedeutet keine Wertlosigkeit.
Keine automatische Übernahme in die Hauptampel.
