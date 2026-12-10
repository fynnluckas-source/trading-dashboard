# Journal einrichten (einmalig, etwa 20 Minuten)

Der Reiter **Journal** schreibt deine Trades direkt in deine Notion-Datenbank **Forward/Live Testing**. Dazwischen sitzt ein kleiner
Helfer bei Cloudflare (kostenlos, Code in `worker/journal.js`). Den Helfer musst du einmal einrichten, weil dafür deine Konten und
Schlüssel nötig sind. Die Schlüssel tippst du immer selbst ein. Schick sie nie in den Chat und schreib sie in keine Datei im Projekt.

## 1. Notion: Verbindung anlegen (5 Minuten)
1. Öffne https://app.notion.com/developers/connections und klicke auf **New connection**.
2. Name: `Trading Dashboard`. **Authentication method**: **API token**. Dann **Create connection**.
3. Im Reiter **Configuration** müssen angehakt sein: **Read content**, **Update content**, **Insert content**.
4. Dort steht auch der **API token**. Lass die Seite offen, du brauchst ihn in Schritt 4.

## 2. Notion: Datenbank für die Verbindung freigeben (1 Minute)
1. Bei derselben Verbindung in den Reiter **Content access**.
2. **Edit access**, die Datenbank **Forward/Live Testing** auswählen und speichern.

## 3. Cloudflare: Konto anlegen (5 Minuten)
1. Öffne https://dash.cloudflare.com/sign-up und leg ein kostenloses Konto an (E-Mail bestätigen).
2. Mehr ist dort nicht nötig, der Rest läuft über die Befehle unten.

## 4. Helfer hochladen (5 Minuten, in PowerShell)
Im Projektordner nacheinander (jede Zeile einzeln). Wichtig: `npx.cmd` statt `npx`, sonst blockiert PowerShell das Skript.

```powershell
cd "C:\Users\fynnl\Projekte\Trading-Dashboard\worker"
```
```powershell
npx.cmd wrangler login
```
Es öffnet sich der Browser, dort **Allow** klicken. Dann:
```powershell
npx.cmd wrangler deploy
```
Beim ersten Mal fragt Cloudflare nach einem Namen für deine `workers.dev`-Adresse, nimm z. B. `fynn-trading`.
Am Ende steht eine Adresse wie `https://trading-journal.fynn.workers.dev`. **Diese Adresse schickst du mir**, sie ist kein Geheimnis.

Jetzt die beiden Schlüssel. Bei jedem Befehl fragt PowerShell nach dem Wert, du fügst ihn dort ein (er wird nicht angezeigt) und drückst Enter:
```powershell
npx.cmd wrangler secret put NOTION_TOKEN
```
Erst wenn nach dem Wert gefragt wird, den **API token** aus Schritt 1 kopieren (sonst überschreibt das Kopieren des Befehls den Token in der Zwischenablage) und mit der rechten Maustaste einfügen.
```powershell
npx.cmd wrangler secret put JOURNAL_SCHLUESSEL
```
Hier einen **eigenen Schlüssel** eingeben, den du dir selbst ausdenkst (mindestens 20 Zeichen, z. B. vier zufällige Wörter).
Speicher ihn in deinem Passwort-Manager, du gibst ihn auf jedem Gerät einmal im Dashboard ein.

## 5. Ich trage die Adresse ein
Ich setze die Adresse in `config.py` (`JOURNAL_URL`), committe und stelle die Seite neu online.

## 6. Erster Test
1. Dashboard öffnen, Reiter **Journal**, deinen Journal-Schlüssel eingeben, **Merken**.
2. Deine bisherigen Trades aus Notion erscheinen.
3. Einen Test anlegen (Paar `TEST`, Status Idee), speichern, in Notion nachsehen: Die Seite ist da.
4. Die Testseite danach in Notion löschen.

## Gut zu wissen
- **Pflege:** keine. Du trägst nur deine Trades ein, wie bisher in Notion.
- Was du direkt in Notion einträgst, erscheint im Dashboard nach einem Tipp auf ↻.
- Bilder über 4,5 MB verkleinert das Dashboard vor dem Hochladen (Notion kostenlos nimmt höchstens 5 MB je Datei).
- Ein neues Gerät (iPhone, iPad): einmal den Journal-Schlüssel eingeben. „Schlüssel auf diesem Gerät vergessen“ steht unten im Reiter.
- Kostenlos bei Cloudflare sind 100.000 Aufrufe am Tag, du brauchst ein paar Dutzend.
- Schlüssel ändern: `npx.cmd wrangler secret put JOURNAL_SCHLUESSEL` erneut ausführen, danach auf den Geräten neu eingeben.
