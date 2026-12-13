# Prüfprotokoll U1-v1 für das Marktumfeld

**Entwurf vom 13.12.2026, Punkt 6b.** Ausgangsstand 4be33ae. Vor der ersten Auswertung in 6c gemeinsam mit den Regeln und Tests als eigenen Commit festhalten. Änderungen danach mit neuer Version und Grund dokumentieren. Die Schwellen sind vorab gewählte Arbeitshypothesen. Keine Optimierung anhand von Währungsgewinnen. Kein Eingriff in A1, A2, deren Rangfolge oder T2.

## 1. Was am Wochenende beantwortet wird

Wie ist die US-geprägte Risikostimmung? Gibt es gleichzeitig Hinweise auf Inflationsdruck, Rezessionssorgen oder Finanzmarktstress? Grundstimmung und Zusatzhinweise getrennt berichten. Ein Wochenwert kann mehreren Hinweisgruppen angehören. Neutral bedeutet keine klare Risikorichtung. Fehlende Daten sind unbekannt. Die Hinweise sind weder Konjunkturdiagnosen noch Handelsanweisungen.

## 2. Stichtage und Daten

Je Signal-Freitag bis Tagesende UTC gemäß T2. Nur abgeschlossene Beobachtungstage vor dem Freitag. Vergleiche mit dem entsprechenden Stand genau vier Freitage vorher, für die Bestätigung zusätzlich eine Woche zurück. Jeder dieser Stände hat seinen eigenen Datenstichtag. Kein späteres Auffüllen alter Stände. Bei fehlendem Vortag den letzten zulässigen Wert innerhalb der Altersgrenze nehmen. Altersmaß ist die Zahl der Tage Mo bis Fr nach dem Beobachtungstag bis einschließlich Stichtag, ohne separaten Feiertagskalender. Auch für die Vorwochen gelten alle Grenzen.

| Reihen | Historische Mindestverzögerung | Höchstalter | Einsatz |
|---|---:|---:|---|
| S&P 500, Kupfer, T10Y2Y | 1 | 2 | Aktien, AUD-Kontext, Kurvenform |
| VIXCLS, BAA10Y, DGS2, DGS10, T5YIE | 2 | 3 | Unsicherheit, Kredit, Zinsrichtung und Inflationsausgleich |
| WTI | 4 | 6 | CAD-Kontext |

- **Rückblick** nur für Daten bis Ende 2025. Nachgeladene Werte haben keine damaligen Abrufzeiten. Die Verzögerungen sind Annahmen. Für 6c die jeweilige Archivversion mit Commit dokumentieren. Zusätzlich die gesamte U1-Einstufung um genau einen Freitag verzögern, inklusive Alter und Bestätigung. Kein Wechsel zur besser aussehenden Variante.
- **Vorwärts** nur echte Archivdaten mit abruf spätestens am jeweiligen Freitag. Kein historischer Ersatz. Freitage vor dem ersten Archivaufbau am 13.12.2026 bleiben in diesem Modus unbekannt. Die tatsächliche Erfassung ersetzt die angenommene Mindestverzögerung. Das Höchstalter bleibt. Beim späteren Einbau das Ergebnis mit Version und Erfassungszeit festhalten. Kein rückdatierter Einstieg. Für Änderungen braucht es vier Wochen Vorlauf, für die Bestätigung fünf.
- Daten im zulässigen Grenzbereich oberhalb von 1/2/4 Tagen als älter ausweisen. Zeitpunkte je Reihe offenlegen. Fehlende oder zu alte Werte sperren nur abhängige Aussagen. Keine Interpolation. Warnungen des laufenden Quellenchecks in 6a bleiben separat.

## 3. Feste Entscheidungsregeln

Δ bedeutet aktueller Stand minus Stand vor vier Wochen. Für Renditen und Spreads in Basispunkten (Bp), also 100 mal die Differenz der in Prozentpunkten gelieferten Werte. Aktien und Rohstoffe als einfache prozentuale Veränderung. Alle Schranken einschließlich, außer wo ausdrücklich anders angegeben. Vor dem Vergleich auf acht Nachkommastellen runden.

| Aussage | Bedingung am Stichtag |
|---|---|
| Risk-on | S&P 500 mindestens +2 %, VIX höchstens 20 und Δ Baa höchstens +10 Bp |
| Risk-off | S&P 500 höchstens −2 % und zusätzlich VIX mindestens 25 oder Δ Baa mindestens +25 Bp. Alternativ genügt akuter Finanzmarktstress. |
| Neutral | Alle nötigen Risikowerte liegen vor und keine der beiden Bedingungen trifft zu. Auch bei neutraler Risikostimmung können Zusatzhinweise gelten. |
| Inflationsdruck am US-Anleihemarkt | Δ fünfjähriger Inflationsausgleich mindestens +20 Bp und Δ zehnjährige Rendite mindestens +20 Bp |
| Rezessionssorgen | S&P 500 höchstens −2 %, Δ Baa mindestens +25 Bp und Δ zweijährige Rendite höchstens −25 Bp |
| Finanzmarktstress | VIX mindestens 30 und zusätzlich Baa mindestens 3 Prozentpunkte oder Δ Baa mindestens +50 Bp. Der VIX ist in beiden Fällen Pflicht. |

- Risikostimmung erfordert S&P-Veränderung, VIX, Baa und Baa-Veränderung. Ausnahme bei sicher erkanntem akutem Stress auch ohne Aktienwert. Stress selbst setzt VIX, Baa und Baa-Veränderung voraus. Für jeden übrigen Hinweis müssen alle genannten Werte vorliegen. Wenn mehrere Hinweise auftreten, alle nebeneinander zeigen.
- **Bestätigung** für Risk-on, Risk-off, Inflationsdruck und Rezessionssorgen nach zwei direkt aufeinanderfolgenden Freitagen mit gleicher Bedingung. Erste Woche als vorläufig ausweisen, die alte Aussage nicht fortschreiben. Neutral und das Ende eines Hinweises gelten sofort. Fehlende Daten unterbrechen die Serie. Stress und dadurch ausgelöstes Risk-off gelten sofort. Für die Bestätigung zählt die rohe Vorwoche. Kein Zurückdatieren. Ein einzelner isolierter VIX-Sprung genügt nie für Stress.
- **Nur Kontext** bei Δ zweijähriger Rendite ab +25 bzw. bis −25 Bp steigendes bzw. fallendes Zinsumfeld, dazwischen wenig verändert. Bei Δ T5YIE bis −20 Bp nachlassender Inflationsausgleich. Kurve unter null invers, sonst nicht invers. WTI und Kupfer nur als Veränderung für CAD bzw. AUD, bei nicht positiven Preisen ohne Prozentwert. Keine Zusatzstimmen. Kein Schluss auf einen tatsächlichen Zentralbankbeschluss, BIP-Wachstum oder eine offizielle Rezession. Wachstum und tatsächliche Inflation bleiben in den Makrodaten.
- Beispiel mit erfundenen Daten über zwei Freitage jeweils S&P −3 %, VIX 27, Baa 2,1 Prozentpunkte, Δ Baa +30 Bp, Δ US2J −35 Bp. Das ergibt bestätigtes Risk-off mit Rezessionssorgen, ohne akuten Finanzmarktstress.

## 4. Vorab festgelegter Rückblick 6c

1. Alle Freitage 2011 bis 2025, Vorlauf ab 2010. Erst Abdeckung, fehlende Werte je Reihe, vorläufige Wochen und Zahl zusammenhängender Episoden je Zustand berichten. Jede Lücke trennt Episoden.
2. T2 mit unveränderter Top-Auswahl, vier Wochen Haltedauer, Kosten und Fixings. Je Signalwoche gleiches Gewicht. Für A1 und A2 getrennt Fallzahl, Mittelwert netto, Anteil positiver Wochen und Differenz A2 minus A1 nur auf gemeinsamen Wochen. Wochen ohne Auswahl gesondert zählen. Die Phase am Signal-Freitag zählt, unabhängig vom späteren Verlauf.
3. Primär bestätigtes Risk-on, bestätigtes Risk-off und neutral getrennt. Vorläufig und unbekannt separat zählen. Ergänzend jeden bestätigten Hinweis einzeln gegen Wochen mit sicher inaktivem Hinweis vergleichen. Andere Hinweise dürfen überlappen. Keine Summierung, keine nachträgliche Suche nach Untergruppen oder besten Paaren.
4. Unter 30 auswertbaren Wochen oder fünf Episoden je Gruppe nur Fallzahlen. Sonst deskriptive 95-%-Spanne aus zirkulären 13-Wochen-Blöcken, 9.999 Ziehungen, Startwert 20261213. Die gesamte chronologische Freitagsachse samt Masken gemeinsam ziehen, erst danach filtern. Leere Ziehungen zählen, bei weniger als 95 % verwertbaren Ziehungen keine Spanne. Sensitivität mit einer Woche Verzögerung identisch berichten.
5. Bereits genutzte Historie, überlappende Horizonte und viele Vergleiche. Keine Signifikanzentscheidung, kein automatischer Filter und keine Änderung der Ampel aufgrund dieser Tabellen. 6d zeigt das Umfeld erst nach separater Vorschau.

## 5. Quellen und Abgrenzung

- Federal Reserve Bank of St. Louis, [5-Year Breakeven Inflation Rate, T5YIE](https://fred.stlouisfed.org/series/T5YIE), über FRED abgerufen am 13.12.2026. Quellenangabe auch in 6d übernehmen. Der [Federal Reserve Board](https://www.federalreserve.gov/econres/notes/feds-notes/tips-from-tips-update-and-discussions-20190521.html) beschreibt Inflationsrisiko und Liquiditätsprämien. Deshalb bleibt dies ein Markthinweis.
- [Baa-Abstand](https://fred.stlouisfed.org/series/BAA10Y), [Zinskurve](https://fred.stlouisfed.org/series/T10Y2Y), [VIX](https://fred.stlouisfed.org/series/VIXCLS) und weitere Kennungen in umfeld.py. Baa enthält bereits die zehnjährige US-Rendite. Die Zinskurve zählt nicht als eigene Bestätigung. Angaben beschreiben vor allem die USA. Keine Gleichsetzung mit allen acht Währungsräumen.
