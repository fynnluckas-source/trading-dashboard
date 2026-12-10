// Nachbau der Notion-Schnittstelle im Speicher, nur für Tests und die lokale Vorschau des Journals.
// Ersetzt globalThis.fetch für https://api.notion.com/v1/... und für die Dateiadressen.

import { DATENQUELLE, F } from "../worker/journal.js";

export const OPTIONEN = {
  [F.status]: ["Idee", "Genommen"], [F.ls]: ["Short", "Long"], [F.wl]: ["Win", "Loss"],
  [F.conf]: ["3 Month Open", "D BOS", "Weekly Open", "Yearly POC", "Yearly Open", "Monthly Open", "HTF VAL", "HTF VAH", "HTF POC",
             "LTF VAL", "LTF VAH", "LTF POC", "Goldene VAL", "Goldene VAH", "Goldener POC", "Range VAH", "Range VAL", "Range POC",
             "COT", "Seasonalitys", "4H BOS", "1H BOS"],
};
const TYP = { [F.pair]: "title", [F.status]: "select", [F.ls]: "select", [F.einstieg]: "date", [F.ausstieg]: "date", [F.risk]: "number",
              [F.wl]: "select", [F.wlpct]: "number", [F.conf]: "multi_select", [F.vor]: "rich_text", [F.nach]: "rich_text", [F.bilder]: "files" };

export function installiere({ dateiBasis = "https://dateien.test/", echtesFetch = globalThis.fetch } = {}) {
  const zustand = { seiten: new Map(), uploads: new Map(), dateien: new Map(), aufrufe: [], nr: 0 };
  const neueId = () => {
    zustand.nr += 1;
    return `00000000-0000-4000-8000-${String(zustand.nr).padStart(12, "0")}`;
  };
  const json = (d, status = 200) => new Response(JSON.stringify(d), { status, headers: { "Content-Type": "application/json" } });
  const fehler = (status, message) => json({ object: "error", status, message }, status);

  function speichern(seite, props) {
    for (const [name, wert] of Object.entries(props)) {
      const typ = TYP[name];
      if (!typ) throw new Error(`Unbekanntes Feld ${name}`);
      let v = wert[typ];
      if (typ === "title" || typ === "rich_text") v = v.map(t => ({ type: "text", text: t.text, plain_text: t.text.content }));
      if (typ === "select" && v && !OPTIONEN[name].includes(v.name)) OPTIONEN[name].push(v.name);
      if (typ === "multi_select") v.forEach(o => { if (!OPTIONEN[name].includes(o.name)) OPTIONEN[name].push(o.name); });
      if (typ === "files") {
        v = v.map(f => {
          if (f.type !== "file_upload") throw new Error("Im Nachbau nur file_upload erlaubt");
          const u = zustand.uploads.get(f.file_upload.id);
          if (!u || u.status !== "uploaded") throw new Error("Upload nicht hochgeladen");
          return { type: "file", name: f.name, file: { url: dateiBasis + u.id, expiry_time: "2099-01-01T00:00:00Z" } };
        });
      }
      seite.properties[name] = { type: typ, [typ]: v };
    }
    seite.last_edited_time = new Date().toISOString();
  }

  globalThis.fetch = async (url, opt = {}) => {
    const u = String(url);
    const methode = (opt.method || "GET").toUpperCase();
    if (u.startsWith(dateiBasis)) {
      const d = zustand.dateien.get(u.slice(dateiBasis.length));
      return d ? new Response(d.inhalt, { headers: { "Content-Type": d.typ } }) : new Response("weg", { status: 404 });
    }
    if (!u.startsWith("https://api.notion.com/v1")) return echtesFetch(url, opt);
    const pfad = u.slice("https://api.notion.com/v1".length);
    zustand.aufrufe.push(`${methode} ${pfad}`);
    const kopf = opt.headers || {};
    if (!kopf.Authorization?.startsWith("Bearer ") || !kopf["Notion-Version"]) return fehler(401, "unauthorized");
    try {
      if (methode === "POST" && pfad === `/data_sources/${DATENQUELLE}/query`) {
        const b = JSON.parse(opt.body || "{}");
        const alle = [...zustand.seiten.values()].filter(s => !s.in_trash).sort((a, c) => c.created_time.localeCompare(a.created_time));
        const start = Number(b.start_cursor || 0), n = b.page_size || 100;
        const teil = alle.slice(start, start + n);
        return json({ object: "list", results: teil, has_more: start + n < alle.length, next_cursor: start + n < alle.length ? String(start + n) : null });
      }
      if (methode === "GET" && pfad === `/data_sources/${DATENQUELLE}`) {
        const props = {};
        for (const [name, typ] of Object.entries(TYP)) props[name] = { name, type: typ, [typ]: OPTIONEN[name] ? { options: OPTIONEN[name].map(n => ({ name: n })) } : {} };
        return json({ object: "data_source", id: DATENQUELLE, properties: props });
      }
      if (methode === "POST" && pfad === "/pages") {
        const b = JSON.parse(opt.body);
        if (b.parent?.data_source_id !== DATENQUELLE) return fehler(400, "falsche Datenquelle");
        const id = neueId();
        const jetzt = new Date(Date.now() + zustand.nr).toISOString();
        const seite = { object: "page", id, url: `https://www.notion.so/${id.replaceAll("-", "")}`, created_time: jetzt, last_edited_time: jetzt, in_trash: false, properties: {},
                        parent: { type: "data_source_id", data_source_id: DATENQUELLE, database_id: "db-test" } };
        speichern(seite, b.properties);
        zustand.seiten.set(id, seite);
        return json(seite);
      }
      const m = pfad.match(/^\/pages\/(.+)$/);
      if (m) {
        const seite = zustand.seiten.get(m[1]);
        if (!seite) return fehler(404, "Seite fehlt");
        if (methode === "PATCH") {
          const b = JSON.parse(opt.body);
          speichern(seite, b.properties || {});
          if (typeof b.in_trash === "boolean") seite.in_trash = b.in_trash;
        }
        return json(seite);
      }
      if (methode === "POST" && pfad === "/file_uploads") {
        const b = JSON.parse(opt.body || "{}");
        const id = neueId();
        zustand.uploads.set(id, { id, status: "pending", name: b.filename, typ: b.content_type });
        return json({ object: "file_upload", id, status: "pending", upload_url: `https://api.notion.com/v1/file_uploads/${id}/send` });
      }
      const s = pfad.match(/^\/file_uploads\/(.+)\/send$/);
      if (methode === "POST" && s) {
        const up = zustand.uploads.get(s[1]);
        const datei = opt.body.get("file");
        if (!up || !datei) return fehler(400, "kein file");
        if (datei.size > 5 * 1024 * 1024) return fehler(400, "zu groß");
        zustand.dateien.set(up.id, { inhalt: new Uint8Array(await datei.arrayBuffer()), typ: datei.type || up.typ });
        up.status = "uploaded";
        return json({ object: "file_upload", id: up.id, status: "uploaded" });
      }
      return fehler(404, `Nachbau kennt ${methode} ${pfad} nicht`);
    } catch (e) {
      return fehler(400, e.message);
    }
  };
  return zustand;
}
