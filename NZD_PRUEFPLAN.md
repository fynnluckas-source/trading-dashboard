# NZD-N1: Datenanbindung und Forschungsvergleich (20.12.2026)

Vor der Auswertung festgelegt. NZD-3M in A1/W1 bleibt unverÃ¤ndert.
Keine Neuberechnung bestehender Fotos, VorwÃ¤rtstests oder PrÃ¼fdateien.

## Quellen und Nutzung

RBNZ (Reserve Bank of New Zealand, Quelle und Copyright-Inhaber), Tabelle B2.
Abruf Ã¼ber die frei zugÃ¤nglichen CSV-Endpunkte von NZ Economic Data:
- 2J: INM.DG102.NZZCF
- 10J: INM.DG110.NZZCF
- OCR: INM.DP1.N

https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/wholesale-interest-rates
https://www.rbnz.govt.nz/about-our-site/terms-of-use
https://www.nzecon.co.nz/series/INM.DG102.NZZCF

B2 erlaubt Kopieren, Verteilen und Bearbeiten nach den verlinkten Bedingungen.
RBNZ verlangt korrekte Wiedergabe und Quellen-/Copyright-Nennung; Drittmaterial
ist ausgenommen. Die drei ausgewÃ¤hlten Reihen werden bei NZ Economic Data als
RBNZ (source and copyright owner) gefÃ¼hrt. Keine RBNZ-Logos, keine Aussage einer
Billigung durch die RBNZ. Keine separate Lizenz des Vermittlers fÃ¼r Bearbeitungen
beansprucht. Die CSV-Zahlen werden unverÃ¤ndert mit Herkunft archiviert.
Keine Umgehung des 403 beim direkten RBNZ-Zugriff.

## Daten und Zeit

Separate nzd_forschung.csv mit Reihe, Beobachtung, Wert, geschÃ¤tzter VerfÃ¼gbarkeit,
tatsÃ¤chlicher Sichtung UTC und Quelle. Revisionen anhÃ¤ngen, nie alte Sichtung umdatieren.
nzd_quellenstatus.csv hÃ¤lt das Ergebnis des letzten Abrufs je Reihe.
Fehler bewahren das Archiv und bleiben sichtbar. Fehlende Beobachtungen werden
nicht fortgeschrieben. GekÃ¼rzte Antworten werden abgelehnt.

B2 beschreibt einen GeschÃ¤ftstag VerÃ¶ffentlichungsabstand. Historische Feiertage,
Uhrzeiten und damalige Versionen sind nicht vollstÃ¤ndig belegt. RÃ¼ckvergleich
verwendet nÃ¤chsten Montag-bis-Freitag-Tag plus 7 Kalendertage Sicherheit.
Das ist eine Annahme, kein echter historischer VerÃ¶ffentlichungsbeleg. Die heutige
Sichtung wird niemals als damalige Sichtung ausgegeben. Kein Live-Signal aus diesem
Modul. Weitere 7 Tage VerzÃ¶gerung als vorab definierte SensitivitÃ¤t.

## Vergleich vor Auswertung

Nur 2011 bis 2025, keine Renditen ab 2026. Gleiche Freitage, gleiche Ã¼brige
Faktoren/H2 und Kurse. Alt: registrierte OECD-3M-VerÃ¤nderung Ã¼ber 3 Monate.
Neu: 2J-VerÃ¤nderung Ã¼ber 3 Monate. Tageswert max. 14 Tage alt (SensitivitÃ¤t plus
7), Referenz max. 7 Tage vor Zieldatum. Keine innere LÃ¼cke Ã¼ber 10 Tage.
RÃ¤nge aller acht WÃ¤hrungen neu berechnen, weil eine NZD-Ã„nderung auch andere
RÃ¤nge verschiebt. Alle anderen Faktorwerte bleiben identisch.

Hauptkennzahl fÃ¼r Forschung: gepaarte Netto-Differenz gleichgewichteter
Gesamtscore-Portfolios (3 long, 3 short) Ã¼ber 4 Kalenderwochen je Signal.
Ein- und Ausstieg nach Z3-v2. Jede Kohorte separat vollstÃ¤ndig Ã¶ffnen/schlieÃŸen:
0,03 % je Seite und Umschichtung, Swap-Abschlag 0,5 % pro Jahr und Long-Volumen,
sonst Carry Ã¼ber Leitzinsen wie Z3. Keine behauptete echte Kontokurve.
Wochen ohne gemeinsame Abdeckung: in beiden Varianten keine Position.
Volles Kalenderwochenraster behalten, AusschlÃ¼sse und ihre GrÃ¼nde berichten.
Kreis-Block-Bootstrap der Kalenderwochen-Differenzen, Block 13, 9.999 Ziehungen,
Seed 20261220. Einseitige 95-%-Untergrenze. SensitivitÃ¤t nur Zusatzdiagnose.
Auswertefenster endet mit letzten vor Ende 2025 vollstÃ¤ndig abgeschlossenen Trades.

Nicht mit den Z3-Jahresrenditen gleichsetzen: Kosten je unabhÃ¤ngiger Kohorte
statt Wiederverwendung einer Tranche. Historischer Abschnitt bereits untersucht,
revidierte Daten und geschÃ¤tzte VerÃ¶ffentlichungen: Forschungsstatus in jedem Fall.
Keine automatische Umstellung selbst bei positiver Untergrenze.
Eine Umstellung benÃ¶tigt gesonderten belastbaren Nachweis und Regelversion.


## Ergebnis vom 20.12.2026 (nach der Auswertung)

Regeln vorab in Commit 59a5741 festgeschrieben. Ausgabe nzd_vergleich.json und
nzd_vergleich_wochen_lag0.csv / lag7.csv. 778 abschließbare Signalwochen, davon
608 gemeinsam auswertbar. 170 ausgeschlossen: 118 veraltete Endpunkte,
30 fehlende Referenzen, 22 Lücken innerhalb des Dreimonatsfensters.

Hauptrechnung: netto je unabhängiger Vierwochenkohorte 3M -0,0370 %, 2J -0,0490 %.
Gepaarte Differenz -0,01194 Prozentpunkte auf gemeinsamen Wochen. Untergrenze
auf dem Kalenderwochenraster -0,04672 Prozentpunkte. Zusätzliche sieben Tage:
Differenz -0,00519 Prozentpunkte, Untergrenze -0,03730. Kein belegter Vorteil.
Kein Jahresertrag und keine echte Kontokurve. Die beiden Varianten der
Verfügbarkeitsannahme können unterschiedliche gemeinsame Wochen enthalten.

206 Wochen mit mindestens einer geänderten Ampel, davon 144 mit geändertem NZD.
Mehr Änderungen sind kein Qualitätsnachweis. Die produktive 3M-Regel bleibt.
Das Archiv kann weiter täglich Quellenzugang und tatsächliche Sichtungen sammeln.
Es ersetzt keine fehlenden echten historischen Versionsstände.
