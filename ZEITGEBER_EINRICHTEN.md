# Zeitgeber einrichten (einmalig, etwa 10 Minuten)

**Warum:** GitHub startet den täglichen Lauf oft Stunden zu spät, im Dezember 2026 bis zu 17 Stunden. Dein Helfer bei Cloudflare
stößt den Lauf deshalb ab jetzt selbst an: täglich um 7:15 Uhr und sonntags zusätzlich um 18:00 Uhr (deutsche Winterzeit, im Sommer
eine Stunde später). Der Zeitplan von GitHub bleibt als Reserve.

Mit dem Hochladen in Schritt 2 wird auch der **Löschen-Knopf** im Journal aktiv.

Den GitHub-Schlüssel tippst du selbst ein. Schick ihn nie in den Chat und schreib ihn in keine Datei im Projekt.

## 1. GitHub: Schlüssel anlegen (5 Minuten)
1. Öffne https://github.com/settings/personal-access-tokens/new
2. **Token name:** `Dashboard Zeitgeber`
3. **Expiration:** **Custom** und ein Datum in einem Jahr wählen.
4. **Repository access:** **Only select repositories** und dort `trading-dashboard` auswählen.
5. **Permissions:** auf **Add permissions** klicken, **Actions** wählen und rechts daneben **Read and write** einstellen.
   Sonst nichts anhaken. Der Schlüssel darf damit nur Läufe in diesem einen Repository starten.
6. Unten auf **Generate token** klicken (und noch einmal bestätigen).
7. Lass die Seite offen. Den Schlüssel (beginnt mit `github_pat_`) kopierst du erst in Schritt 2, wenn PowerShell danach fragt.

## 2. Helfer neu hochladen und Schlüssel eintragen (5 Minuten, in PowerShell)
Jede Zeile einzeln:

```powershell
cd "C:\Users\fynnl\Projekte\Trading-Dashboard\worker"
```
```powershell
npx.cmd wrangler deploy
```
Falls er nach einer Anmeldung fragt: `npx.cmd wrangler login`, im Browser **Allow** klicken, dann `npx.cmd wrangler deploy` noch einmal.
Am Ende steht unter **Deployed** auch eine Zeile `schedule: 15 6 * * *`. Dann sind die Zeiten aktiv.

```powershell
npx.cmd wrangler secret put GITHUB_TOKEN
```
Erst wenn nach dem Wert gefragt wird, den Schlüssel aus Schritt 1 kopieren, mit der rechten Maustaste einfügen (er wird nicht angezeigt) und Enter.

## 3. Mir Bescheid sagen
Sag mir "Zeitgeber eingerichtet". Ich prüfe am nächsten Morgen, ob der Lauf um 7:15 Uhr pünktlich gestartet ist, und trage dir
das Ablaufdatum des Schlüssels in die anstehenden Termine ein.

## Gut zu wissen
- **Pflege:** einmal im Jahr den Schlüssel erneuern. GitHub schickt dir vorher eine E-Mail. Dann Schritt 1 wiederholen und
  `npx.cmd wrangler secret put GITHUB_TOKEN` noch einmal ausführen. Läuft er doch einmal ab, aktualisiert sich die Seite trotzdem,
  nur wieder mit der Verspätung von GitHub.
- Ob ein Lauf vom Zeitgeber kam: Bei GitHub im Reiter **Actions** steht dann "Manually run by fynnluckas-source" mit der Uhrzeit.
- Kostenlos: Cloudflare erlaubt das, GitHub zählt bei öffentlichen Repositorys keine Minuten.
