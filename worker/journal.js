// Helfer für den Reiter "Journal" (seit 10.12.2026). Läuft als Cloudflare Worker.
//
// Das Dashboard schickt Trades hierher, der Helfer schreibt sie in Fynns Notion-Datenbank "Forward/Live Testing"
// und liest sie für die Anzeige wieder aus. Notion bleibt der Speicher, jede Eintragung ist dort eine normale Seite.
// Die Felder sind 1:1 die der Notion-Datenbank, nichts dazu, nichts weg.
//
// Geheimnisse (nur bei Cloudflare, nie im Code oder im Repository):
//   NOTION_TOKEN        Schlüssel der Notion-Integration (Fynn trägt ihn mit "npx wrangler secret put NOTION_TOKEN" ein)
//   JOURNAL_SCHLUESSEL  eigener Zugangsschlüssel, den das Dashboard mitschickt (Fynn wählt ihn selbst)
//   GITHUB_TOKEN        GitHub-Schlüssel nur für "Actions" dieses einen Repositorys, startet den täglichen Lauf (seit 12.12.2026)
//
// Zeitgeber (seit 12.12.2026): Die geplanten Läufe von GitHub kamen bis zu 17 Stunden zu spät. Cloudflare stößt den Lauf
// deshalb selbst pünktlich an (Zeiten in wrangler.toml unter [triggers], englische Zeit UTC). Der GitHub-Zeitplan bleibt als Reserve.
//
// Wege:
//   GET   /schema        Auswahlwerte (Confluence, Status, Long/Short, Win/Loss) direkt aus Notion
//   GET   /trades        alle Trades
//   POST  /trades        neuer Trade (neue Notion-Seite)
//   PATCH /trades/<id>   Trade ändern (dieselbe Notion-Seite)
//   DELETE /trades/<id>  Trade löschen: Seite in den Notion-Papierkorb (30 Tage wiederherstellbar), nur Seiten dieser Datenbank
//   POST  /upload        ein Bild hochladen, gibt die Upload-ID für POST/PATCH zurück

export const NOTION_VERSION = "2025-09-03";
export const DATENQUELLE = "2849f508-dcdd-803e-af7e-000bb09e205d";   // Forward/Live Testing
export const ERLAUBT = ["https://fynnluckas-source.github.io", "http://127.0.0.1:8765", "http://localhost:8765"];
const API = "https://api.notion.com/v1";
export const LAUF_URL = "https://api.github.com/repos/fynnluckas-source/trading-dashboard/actions/workflows/update.yml/dispatches";
const MAX_BILD = 5 * 1024 * 1024;   // Notion kostenlos: 5 MB je Datei

// Notion-Feldnamen, genau wie in der Datenbank
export const F = {
  pair: "Pair", status: "Status", ls: "Long/Short", einstieg: "Einstieg", ausstieg: "Ausstieg", risk: "Risk %",
  wl: "Win/Loss", wlpct: "Win/Loss %", conf: "Confluence", vor: "Anmerkung vor Trade", nach: "Anmerkung nach Trade", bilder: "Trade/Ergebnis",
};

// ------------------------------------------------------------ Notion -> einfache Form

const text = p => (p?.title || p?.rich_text || []).map(t => t.plain_text ?? t.text?.content ?? "").join("");

export function aus_notion(seite) {
  const p = seite.properties || {};
  return {
    id: seite.id, url: seite.url, erstellt: seite.created_time, geaendert: seite.last_edited_time,
    pair: text(p[F.pair]), status: p[F.status]?.select?.name || "", ls: p[F.ls]?.select?.name || "",
    einstieg: p[F.einstieg]?.date?.start?.slice(0, 10) || "", ausstieg: p[F.ausstieg]?.date?.start?.slice(0, 10) || "",
    risk: p[F.risk]?.number ?? null, wl: p[F.wl]?.select?.name || "", wlpct: p[F.wlpct]?.number ?? null,
    conf: (p[F.conf]?.multi_select || []).map(o => o.name),
    vor: text(p[F.vor]), nach: text(p[F.nach]),
    bilder: (p[F.bilder]?.files || []).map(f => ({ name: f.name, url: f.file?.url || f.external?.url || "" })),
  };
}

// ------------------------------------------------------------ einfache Form -> Notion

const rich = s => {
  const teile = [];
  for (let i = 0; i < (s || "").length; i += 2000) teile.push({ type: "text", text: { content: s.slice(i, i + 2000) } });
  return teile;
};
const auswahl = s => (s ? { name: s } : null);
const datum = s => (s ? { start: s } : null);
const zahl = x => (x === "" || x === null || x === undefined || Number.isNaN(Number(x)) ? null : Number(x));

// Nur Felder, die im Körper vorkommen, werden geschrieben. Andere bleiben in Notion unverändert.
export function zu_notion(t) {
  const p = {};
  if ("pair" in t) p[F.pair] = { title: rich(t.pair) };
  if ("status" in t) p[F.status] = { select: auswahl(t.status) };
  if ("ls" in t) p[F.ls] = { select: auswahl(t.ls) };
  if ("einstieg" in t) p[F.einstieg] = { date: datum(t.einstieg) };
  if ("ausstieg" in t) p[F.ausstieg] = { date: datum(t.ausstieg) };
  if ("risk" in t) p[F.risk] = { number: zahl(t.risk) };
  if ("wl" in t) p[F.wl] = { select: auswahl(t.wl) };
  if ("wlpct" in t) p[F.wlpct] = { number: zahl(t.wlpct) };
  if ("conf" in t) p[F.conf] = { multi_select: (t.conf || []).map(name => ({ name })) };
  if ("vor" in t) p[F.vor] = { rich_text: rich(t.vor) };
  if ("nach" in t) p[F.nach] = { rich_text: rich(t.nach) };
  return p;
}

export const upload_eintrag = u => ({ type: "file_upload", file_upload: { id: u.id }, name: u.name });

// ------------------------------------------------------------ Notion-Aufrufe

async function notion(env, pfad, { methode = "GET", json, form } = {}, versuch = 0) {
  const kopf = { Authorization: `Bearer ${env.NOTION_TOKEN}`, "Notion-Version": NOTION_VERSION };
  if (json !== undefined) kopf["Content-Type"] = "application/json";
  const r = await fetch(API + pfad, { method: methode, headers: kopf, body: form ?? (json !== undefined ? JSON.stringify(json) : undefined) });
  if ((r.status === 429 || r.status === 529 || r.status >= 500) && versuch < 2) {
    const warten = Math.min(Number(r.headers.get("Retry-After")) || 1, 5);
    await new Promise(ok => setTimeout(ok, warten * 1000));
    return notion(env, pfad, { methode, json, form }, versuch + 1);
  }
  const daten = await r.json().catch(() => ({}));
  if (!r.ok) throw new Fehler(r.status, `Notion: ${daten.message || r.statusText}`);
  return daten;
}

class Fehler extends Error {
  constructor(status, nachricht) { super(nachricht); this.status = status; }
}

export async function alle_trades(env) {
  const aus = [];
  let cursor;
  do {
    const d = await notion(env, `/data_sources/${DATENQUELLE}/query`, { methode: "POST", json: { page_size: 100, ...(cursor ? { start_cursor: cursor } : {}) } });
    for (const s of d.results || []) {
      if (s.object !== "page" || s.in_trash) continue;
      aus.push(aus_notion(s.properties && F.pair in s.properties ? s : await notion(env, `/pages/${s.id}`)));
    }
    cursor = d.has_more ? d.next_cursor : undefined;
  } while (cursor);
  return aus;
}

export async function schema(env) {
  const d = await notion(env, `/data_sources/${DATENQUELLE}`);
  const opt = name => (d.properties?.[name]?.[d.properties?.[name]?.type]?.options || []).map(o => o.name);
  return { status: opt(F.status), ls: opt(F.ls), wl: opt(F.wl), conf: opt(F.conf) };
}

export async function hochladen(env, inhalt, name, typ) {
  if (inhalt.byteLength > MAX_BILD) throw new Fehler(413, "Bild größer als 5 MB");
  const u = await notion(env, "/file_uploads", { methode: "POST", json: { filename: name, content_type: typ } });
  const form = new FormData();
  form.append("file", new Blob([inhalt], { type: typ }), name);
  await notion(env, `/file_uploads/${u.id}/send`, { methode: "POST", form });
  return { id: u.id, name };
}

// Bilder einer bestehenden Seite neu zusammenstellen: die behaltenen (Index in der alten Liste) werden neu hochgeladen,
// weil Notion beim Ändern die ganze Liste ersetzt und vorhandene Notion-Dateien nicht sicher zurückgegeben werden können.
async function bilder_liste(env, seite_id, behalten, neu) {
  const alt = aus_notion(await notion(env, `/pages/${seite_id}`)).bilder;
  const liste = [];
  for (const i of behalten || []) {
    const b = alt[i];
    if (!b || !b.url) continue;
    const r = await fetch(b.url);
    if (!r.ok) throw new Fehler(502, `Bild ${b.name} konnte nicht gelesen werden`);
    liste.push(upload_eintrag(await hochladen(env, await r.arrayBuffer(), b.name, r.headers.get("Content-Type") || "image/png")));
  }
  return liste.concat((neu || []).map(upload_eintrag));
}

// ------------------------------------------------------------ Anfragen

function cors(origin) {
  const h = { "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS", "Access-Control-Allow-Headers": "Content-Type, X-Schluessel, X-Dateiname",
              "Access-Control-Max-Age": "86400", Vary: "Origin" };
  if (ERLAUBT.includes(origin)) h["Access-Control-Allow-Origin"] = origin;
  return h;
}

function gleich(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let x = 0;
  for (let i = 0; i < a.length; i++) x |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return x === 0;
}

// ------------------------------------------------------------ Zeitgeber

export async function lauf_starten(env) {
  if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN fehlt, der Zeitgeber kann den Lauf nicht starten");
  const r = await fetch(LAUF_URL, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "trading-dashboard-zeitgeber", "Content-Type": "application/json" },
    body: JSON.stringify({ ref: "main" }),
  });
  if (r.status !== 204) throw new Error(`GitHub hat den Lauf nicht gestartet: ${r.status} ${(await r.text()).slice(0, 300)}`);
  return true;
}

export default {
  async scheduled(ereignis, env, ctx) {
    ctx.waitUntil(lauf_starten(env));   // ein Fehler erscheint bei Cloudflare im Protokoll des Helfers
  },

  async fetch(req, env) {
    const origin = req.headers.get("Origin") || "";
    const antwort = (daten, status = 200) => new Response(JSON.stringify(daten), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...cors(origin) } });
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors(origin) });
    try {
      if (!env.NOTION_TOKEN || !env.JOURNAL_SCHLUESSEL) throw new Fehler(500, "Helfer nicht fertig eingerichtet (NOTION_TOKEN oder JOURNAL_SCHLUESSEL fehlt)");
      if (!gleich(req.headers.get("X-Schluessel") || "", env.JOURNAL_SCHLUESSEL)) throw new Fehler(401, "Falscher Journal-Schlüssel");
      const pfad = new URL(req.url).pathname.replace(/\/+$/, "");
      if (req.method === "GET" && pfad === "/schema") return antwort(await schema(env));
      if (req.method === "GET" && pfad === "/trades") return antwort(await alle_trades(env));
      if (req.method === "POST" && pfad === "/upload") {
        const name = decodeURIComponent(req.headers.get("X-Dateiname") || "bild.png");
        return antwort(await hochladen(env, await req.arrayBuffer(), name, req.headers.get("Content-Type") || "image/png"));
      }
      if (req.method === "POST" && pfad === "/trades") {
        const t = await req.json();
        const props = zu_notion(t);
        if (t.bilder?.neu?.length) props[F.bilder] = { files: t.bilder.neu.map(upload_eintrag) };
        const s = await notion(env, "/pages", { methode: "POST", json: { parent: { type: "data_source_id", data_source_id: DATENQUELLE }, properties: props } });
        return antwort(aus_notion(s), 201);
      }
      const m = pfad.match(/^\/trades\/([0-9a-f-]{32,36})$/i);
      if (req.method === "PATCH" && m) {
        const t = await req.json();
        const props = zu_notion(t);
        if (t.bilder) props[F.bilder] = { files: await bilder_liste(env, m[1], t.bilder.behalten, t.bilder.neu) };
        const s = await notion(env, `/pages/${m[1]}`, { methode: "PATCH", json: { properties: props } });
        return antwort(aus_notion(s));
      }
      if (req.method === "DELETE" && m) {
        const seite = await notion(env, `/pages/${m[1]}`);
        const quelle = (seite.parent?.data_source_id || "").replaceAll("-", "");
        if (quelle !== DATENQUELLE.replaceAll("-", "")) throw new Fehler(403, "Diese Seite gehört nicht zum Journal");
        await notion(env, `/pages/${m[1]}`, { methode: "PATCH", json: { in_trash: true } });
        return antwort({ id: seite.id, geloescht: true });
      }
      throw new Fehler(404, "Unbekannter Weg");
    } catch (e) {
      return antwort({ fehler: e.message || String(e) }, e.status || 500);
    }
  },
};
