// Tests für den Journal-Helfer (worker/journal.js) gegen den Notion-Nachbau. Start: node --test tests/journal_worker.test.mjs
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import worker, { F } from "../worker/journal.js";
import { installiere } from "./notion_mock.mjs";

const ENV = { NOTION_TOKEN: "test-token", JOURNAL_SCHLUESSEL: "test-schluessel-123" };
const SEITE = "https://fynnluckas-source.github.io";
let notion;

beforeEach(() => { notion = installiere(); });

async function rufe(methode, pfad, { body, kopf = {}, schluessel = ENV.JOURNAL_SCHLUESSEL, roh } = {}) {
  const h = { Origin: SEITE, "X-Schluessel": schluessel, ...kopf };
  if (body !== undefined) h["Content-Type"] = "application/json";
  const r = await worker.fetch(new Request("https://helfer.test" + pfad, { method: methode, headers: h, body: roh ?? (body !== undefined ? JSON.stringify(body) : undefined) }), ENV);
  return { status: r.status, kopf: r.headers, daten: r.status === 204 ? null : await r.json() };
}

const TRADE = {
  pair: "USD/CAD", status: "Genommen", ls: "Long", einstieg: "2026-12-01", ausstieg: "2026-12-02", risk: 0.5, wl: "Loss", wlpct: -0.5,
  conf: ["3 Month Open", "Weekly Open", "COT", "4H BOS"], vor: "CAD laut meiner Analyse sehr bärisch.", nach: "Hätte die Fibs weiter ziehen müssen.",
};

test("ohne oder mit falschem Schlüssel: 401, nichts in Notion", async () => {
  assert.equal((await rufe("GET", "/trades", { schluessel: "" })).status, 401);
  const r = await rufe("POST", "/trades", { body: TRADE, schluessel: "falsch-schluessel-123" });
  assert.equal(r.status, 401);
  assert.equal(notion.aufrufe.length, 0);
});

test("CORS nur für die Dashboard-Seite", async () => {
  const ok = await worker.fetch(new Request("https://helfer.test/trades", { method: "OPTIONS", headers: { Origin: SEITE } }), ENV);
  assert.equal(ok.status, 204);
  assert.equal(ok.headers.get("Access-Control-Allow-Origin"), SEITE);
  const fremd = await worker.fetch(new Request("https://helfer.test/trades", { method: "OPTIONS", headers: { Origin: "https://boese.test" } }), ENV);
  assert.equal(fremd.headers.get("Access-Control-Allow-Origin"), null);
});

test("fehlende Einrichtung wird klar gemeldet", async () => {
  const r = await worker.fetch(new Request("https://helfer.test/trades", { headers: { "X-Schluessel": "x" } }), {});
  assert.equal(r.status, 500);
  assert.match((await r.json()).fehler, /nicht fertig eingerichtet/);
});

test("neuer Trade landet 1:1 als Notion-Seite und kommt genauso zurück", async () => {
  const r = await rufe("POST", "/trades", { body: TRADE });
  assert.equal(r.status, 201);
  const seite = notion.seiten.get(r.daten.id);
  assert.equal(seite.properties[F.pair].title[0].text.content, "USD/CAD");
  assert.deepEqual(seite.properties[F.status].select, { name: "Genommen" });
  assert.deepEqual(seite.properties[F.einstieg].date, { start: "2026-12-01" });
  assert.equal(seite.properties[F.wlpct].number, -0.5);
  assert.deepEqual(seite.properties[F.conf].multi_select.map(o => o.name), TRADE.conf);
  const alle = (await rufe("GET", "/trades")).daten;
  assert.equal(alle.length, 1);
  const { id, url, erstellt, geaendert, bilder, ...rest } = alle[0];
  assert.deepEqual(rest, TRADE);
  assert.deepEqual(bilder, []);
  assert.ok(url.startsWith("https://www.notion.so/"));
});

test("Idee ohne Daten und Ergebnis: leere Felder bleiben leer", async () => {
  const r = await rufe("POST", "/trades", { body: { pair: "EUR/GBP", status: "Idee", ls: "Short", einstieg: "", ausstieg: "", risk: "", wl: "", wlpct: "", conf: [], vor: "", nach: "" } });
  const s = notion.seiten.get(r.daten.id).properties;
  assert.equal(s[F.einstieg].date, null);
  assert.equal(s[F.wl].select, null);
  assert.equal(s[F.risk].number, null);
  assert.equal(r.daten.einstieg, "");
  assert.equal(r.daten.risk, null);
});

test("Ändern betrifft dieselbe Seite und nur die geschickten Felder", async () => {
  const neu = (await rufe("POST", "/trades", { body: { ...TRADE, ausstieg: "", wl: "", wlpct: "", nach: "" } })).daten;
  const r = await rufe("PATCH", `/trades/${neu.id}`, { body: { ausstieg: "2026-12-02", wl: "Loss", wlpct: -0.5, nach: "Hätte die Fibs weiter ziehen müssen." } });
  assert.equal(r.status, 200);
  assert.equal(notion.seiten.size, 1);
  const alle = (await rufe("GET", "/trades")).daten;
  assert.equal(alle[0].id, neu.id);
  assert.equal(alle[0].ausstieg, "2026-12-02");
  assert.equal(alle[0].vor, TRADE.vor);
  assert.deepEqual(alle[0].conf, TRADE.conf);
});

test("Bilder: hochladen, anhängen, später eins dazu und eins weg", async () => {
  const bild = n => ({ roh: new Uint8Array(1000).fill(n), kopf: { "Content-Type": "image/png", "X-Dateiname": encodeURIComponent(`Bild ${n}.png`) } });
  const b1 = bild(1), b2 = bild(2), b3 = bild(3);
  const u1 = (await rufe("POST", "/upload", { roh: b1.roh, kopf: b1.kopf })).daten;
  const u2 = (await rufe("POST", "/upload", { roh: b2.roh, kopf: b2.kopf })).daten;
  assert.equal(u1.name, "Bild 1.png");
  const t = (await rufe("POST", "/trades", { body: { ...TRADE, bilder: { neu: [u1, u2] } } })).daten;
  assert.deepEqual(t.bilder.map(b => b.name), ["Bild 1.png", "Bild 2.png"]);
  const u3 = (await rufe("POST", "/upload", { roh: b3.roh, kopf: b3.kopf })).daten;
  const r = await rufe("PATCH", `/trades/${t.id}`, { body: { bilder: { behalten: [1], neu: [u3] } } });
  assert.deepEqual(r.daten.bilder.map(b => b.name), ["Bild 2.png", "Bild 3.png"]);
  const inhalt = async url => new Uint8Array(await (await fetch(url)).arrayBuffer())[0];
  assert.equal(await inhalt(r.daten.bilder[0].url), 2);                 // das behaltene Bild ist inhaltlich dasselbe
  assert.equal(await inhalt(r.daten.bilder[1].url), 3);
  const ohne = await rufe("PATCH", `/trades/${t.id}`, { body: { nach: "nur Text" } });
  assert.equal(ohne.daten.bilder.length, 2);                             // ohne "bilder" bleiben die Bilder unberührt
});

test("Bild über 5 MB wird abgelehnt", async () => {
  const r = await rufe("POST", "/upload", { roh: new Uint8Array(5 * 1024 * 1024 + 1), kopf: { "Content-Type": "image/png" } });
  assert.equal(r.status, 413);
});

test("Auswahlwerte kommen aus Notion", async () => {
  const s = (await rufe("GET", "/schema")).daten;
  assert.deepEqual(s.status, ["Idee", "Genommen"]);
  assert.ok(s.conf.includes("Goldener POC") && s.conf.length === 22);
});

test("mehr als 100 Trades: alle Seiten werden geholt", async () => {
  for (let i = 0; i < 105; i++) await rufe("POST", "/trades", { body: { pair: `T${i}`, status: "Idee" } });
  assert.equal((await rufe("GET", "/trades")).daten.length, 105);
});

test("Löschen legt die Seite in den Papierkorb, sie fehlt danach in der Liste", async () => {
  const a = (await rufe("POST", "/trades", { body: TRADE })).daten;
  const b = (await rufe("POST", "/trades", { body: { ...TRADE, pair: "EUR/USD" } })).daten;
  const r = await rufe("DELETE", `/trades/${a.id}`);
  assert.equal(r.status, 200);
  assert.deepEqual(r.daten, { id: a.id, geloescht: true });
  assert.equal(notion.seiten.get(a.id).in_trash, true);
  assert.equal(notion.seiten.has(a.id), true);
  const alle = (await rufe("GET", "/trades")).daten;
  assert.deepEqual(alle.map(t => t.id), [b.id]);
});

test("Löschen: falscher Schlüssel 401, fremde Seite 403, beides ohne Änderung", async () => {
  const a = (await rufe("POST", "/trades", { body: TRADE })).daten;
  assert.equal((await rufe("DELETE", `/trades/${a.id}`, { schluessel: "falsch-schluessel-123" })).status, 401);
  notion.seiten.get(a.id).parent = { type: "data_source_id", data_source_id: "11111111-2222-3333-4444-555555555555" };
  const r = await rufe("DELETE", `/trades/${a.id}`);
  assert.equal(r.status, 403);
  assert.equal(notion.seiten.get(a.id).in_trash, false);
  const ok = await worker.fetch(new Request(`https://helfer.test/trades/${a.id}`, { method: "OPTIONS", headers: { Origin: SEITE } }), ENV);
  assert.match(ok.headers.get("Access-Control-Allow-Methods"), /DELETE/);
});

test("unbekannter Weg: 404", async () => {
  assert.equal((await rufe("DELETE", "/trades/abc")).status, 404);
});

// ------------------------------------------------------------ Zeitgeber

async function zeitgeber(env, status = 204) {
  const alt = globalThis.fetch, gesehen = [];
  globalThis.fetch = async (url, opt) => { gesehen.push({ url, opt }); return new Response(status === 204 ? null : "kaputt", { status }); };
  const warten = [];
  try {
    await worker.scheduled({ cron: "15 6 * * *" }, env, { waitUntil: p => warten.push(p) });
    await Promise.all(warten);
    return gesehen;
  } finally { globalThis.fetch = alt; }
}

test("Zeitgeber startet den Lauf bei GitHub, nur update.yml auf main, mit dem Schlüssel", async () => {
  const g = await zeitgeber({ ...ENV, GITHUB_TOKEN: "gh-test" });
  assert.equal(g.length, 1);
  assert.equal(g[0].url, "https://api.github.com/repos/fynnluckas-source/trading-dashboard/actions/workflows/update.yml/dispatches");
  assert.equal(g[0].opt.method, "POST");
  assert.equal(g[0].opt.headers.Authorization, "Bearer gh-test");
  assert.deepEqual(JSON.parse(g[0].opt.body), { ref: "main" });
});

test("Zeitgeber ohne Schlüssel oder bei Ablehnung: Fehler statt still nichts", async () => {
  await assert.rejects(zeitgeber(ENV), /GITHUB_TOKEN fehlt/);
  await assert.rejects(zeitgeber({ ...ENV, GITHUB_TOKEN: "abgelaufen" }, 401), /nicht gestartet: 401/);
});

test("eigene Confluence steht nach dem Speichern in Notion zur Auswahl", async () => {
  const neu = "Fib 0.618 bis 0.76";
  assert.ok(!(await rufe("GET", "/schema")).daten.conf.includes(neu));
  const r = await rufe("POST", "/trades", { body: { ...TRADE, conf: ["COT", neu] } });
  assert.deepEqual(r.daten.conf, ["COT", neu]);
  const danach = (await rufe("GET", "/schema")).daten.conf;
  assert.equal(danach.filter(c => c === neu).length, 1);
  assert.ok(danach.includes("COT"));
});
