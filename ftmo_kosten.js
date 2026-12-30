(() => {
  function rechne(s, fx, quote, richtung, lot, spread, waehrung) {
    const faktor = waehrung === "USD" ? fx.USD : 1;
    const punkt = lot * s.punkt * faktor / fx[quote];
    const provision = -s.usd * lot * faktor / fx.USD;
    const differenz = spread === null ? null : -spread * 10 * punkt;
    const nacht = s[richtung] * punkt;
    const wochen = [1,2,3,4].map(w => {
      const swap = w * 7 * nacht;
      return {w, swap, netto: swap + provision + (differenz ?? 0)};
    });
    return {provision, differenz, nacht, wochen};
  }

  if (typeof document === "undefined") {
    if (typeof module !== "undefined") module.exports = rechne;
    return;
  }
  const box = document.getElementById("ftmo");
  if (!box) return;
  const d = DATA.ftmo;
  const paare = Object.keys(d?.paare || {}).sort();
  const out = box.querySelector("output");
  if (!paare.length) {
    box.querySelector("fieldset").hidden = true;
    out.textContent = "Keine geprüften FTMO-Konditionen oder keine aktuellen Umrechnungskurse verfügbar.";
    return;
  }
  const [paar,richtung,volumen,einheit,spread] = box.querySelectorAll("select,input");
  for (const p of paare) paar.add(new Option(p,p));
  if (paare.includes("EUR/USD")) paar.value = "EUR/USD";
  const zahl = x => /^\d+(?:[.,]\d+)?$/.test(x.trim()) ? Number(x.replace(",", ".")) : NaN;
  function zeige() {
    const lot = zahl(volumen.value);
    const pip = spread.value.trim() ? zahl(spread.value) : null;
    if (!(lot >= .01 && lot <= 50) || Math.abs(lot*100-Math.round(lot*100)) > 1e-8) {
      out.textContent = "Bitte 0,01 bis 50 Lot in Schritten von 0,01 eingeben.";
      return;
    }
    if (pip !== null && (!Number.isFinite(pip) || pip > 10000)) {
      out.textContent = "Bitte den Spread in Pips eingeben oder das Feld leer lassen.";
      return;
    }
    const s = d.paare[paar.value];
    const r = rechne(s,d.fx,paar.value.slice(-3),richtung.value,lot,pip,einheit.value);
    const geld = x => x.toLocaleString("de-DE",{style:"currency",currency:einheit.value,
      minimumFractionDigits:2,maximumFractionDigits:Math.abs(x)<.01 ? 4 : 2,signDisplay:"exceptZero"});
    const hinweis = Date.now()-Date.parse(d.abruf)>48*3600000 ? "<b>Älter als 48 Stunden. Bitte in MT5 prüfen.</b>" : "";
    out.innerHTML = `
      <small>${hinweis} ${paare.length}/28 Paare · FTMO abgerufen am ${new Date(d.abruf).toLocaleString("de-DE")} · EZB-Kurse vom ${d.tag}</small>
      <p>Kommission für Ein- und Ausstieg ${geld(r.provision)} · Spread ${pip===null ? "offen" : geld(r.differenz)}</p>
      <p>Swap ${s[richtung.value].toLocaleString("de-DE")} Punkte · einfache Nacht ${geld(r.nacht)} · Mittwoch dreifach ${geld(3*r.nacht)}</p>
      <table><thead><tr><th>Wochen</th><th>Swap</th><th>${pip===null?"Ohne Spread":"Mit Spread"}</th></tr></thead>
      <tbody>${r.wochen.map(x=>`<tr><td>${x.w}</td><td>${geld(x.swap)}</td><td><strong>${geld(x.netto)}</strong></td></tr>`).join("")}</tbody></table>
      <small>Minus bedeutet Kosten, Plus eine Gutschrift. Die letzte Spalte enthält die Kommission einmal für den gesamten Trade.</small>`;
  }
  paar.addEventListener("change",()=>{ spread.value = ""; zeige(); });
  for (const el of [richtung,volumen,einheit,spread]) el.addEventListener("input",zeige);
  box.addEventListener("toggle",zeige);
  zeige();
})();
