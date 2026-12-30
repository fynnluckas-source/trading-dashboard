// Journalvergleich J1. Reale Ergebnisse und Kontowerte werden hier nie gelesen.
function journalVergleich(J, abgleich, entscheidung, freitag) {
  const marke = "Simulation J1 · ";
  const status = ["geplant", "offen", "fertig", "verfallen", "unklar"];
  const vorher = ["unbekannt", "nein", "ja"];
  const gruende = ["offen", "Ampel", "Termin", "anderer Grund"];
  const arten = {regel:"Regelkonform", beobachtung:"Beobachtung", unklar:"Unklar", alt:"Altbestand ohne Einstufung"};
  const leer = () => ({art:"unklar", stand:"geplant", bekannt:"unbekannt", grund:"offen", r:""});
  const nummer = s => /^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$/.test(s.trim()) ? Number(s.replace(",", ".")) : NaN;

  // Nur unsere eigene Zeile bearbeiten. Bei Mehrdeutigkeit bleibt der Text unverändert.
  function lesen(nach) {
    const zeilen = (nach || "").split(/\r?\n/).filter(x=>x.startsWith(marke));
    if (!zeilen.length) return null;
    const [stand,bekannt,grund,r,art="alt",...rest] = zeilen[0].slice(marke.length).split(" · ");
    if (zeilen.length !== 1 || rest.length || !Object.hasOwn(arten,art) || !status.includes(stand) || !vorher.includes(bekannt)
        || !gruende.includes(grund) || r == null || !r.endsWith(" R")) return {fehler:true};
    return {art,stand,bekannt,grund,r:r.slice(0,-2)};
  }
  function text(nach, s) {
    if (lesen(nach)?.fehler) throw Error("Mehrdeutige Simulation");
    const alt = (nach || "").split(/\r?\n/).filter(x=>!x.startsWith(marke)).join("\n");
    if (!s) return alt;
    const zeile = marke + [s.stand,s.bekannt,s.grund,(s.stand==="fertig" ? s.r.trim().replace("−","-") : "")+" R"].join(" · ")
      + (s.art && s.art!=="alt" ? " · "+s.art : "");
    return alt + (alt && !alt.endsWith("\n") ? "\n" : "") + zeile;
  }
  function pruefe(t, s) {
    if (!s) return "";
    if (s.fehler) return "Zeile für Simulation J1 prüfen";
    if (!["Idee","Genommen"].includes(t.status) || !["Long","Short"].includes(t.ls)) return "Status oder Richtung fehlt";
    const p = (t.pair||"").toUpperCase().replace(/\s/g,"").split("/");
    const fx = ["EUR","USD","CAD","NZD","GBP","AUD","CHF","JPY"];
    if (p.length!==2 || p[0]===p[1] || !p.every(x=>fx.includes(x))) return "Währungspaar prüfen";
    if (!Array.isArray(t.conf) || !t.conf.length || !t.conf.every(c=>typeof c==="string" && c.trim())) return "Confluences fehlen";
    if (!(Number(t.risk)>0 && Number.isFinite(Number(t.risk)))) return "Positives Anfangsrisiko fehlt";
    if (entscheidung(t)==null) return "Entscheidungszeit prüfen";
    if (s.stand==="fertig" && !Number.isFinite(nummer(s.r))) return "Nettoergebnis in R fehlt";
    if (s.stand!=="fertig" && s.r) return "R nur für abgeschlossene Simulationen";
    if (s.stand==="verfallen" && t.status==="Genommen") return "Genommener Trade kann nicht verfallen sein";
    return "";
  }
  function analyse(trades) {
    const alle=[], separat=[], zaehler={}, sperre=new Set(), schluessel=new Map();
    const zaehle=k=>zaehler[k]=(zaehler[k]||0)+1;
    for (const t of trades) {
      const s=lesen(t.nach);
      if (!s) continue;
      const zeit=entscheidung(t), f=zeit==null ? null : freitag(new Date(zeit).toISOString().slice(0,10));
      const problem=pruefe(t,s);
      // Andere Gruppen verändern weder die Vergleichswerte noch deren Wochen.
      if (!s.fehler && s.art!=="regel") {
        zaehle(arten[s.art]);
        if (problem) zaehle("Separat zu prüfen");
        else if (s.stand==="fertig") separat.push({art:s.art,r:nummer(s.r)});
        continue;
      }
      if (problem) { zaehle("Zu prüfen"); if(f) sperre.add(f); continue; }
      if (s.bekannt!=="nein") { zaehle(s.bekannt==="ja" ? "Ampel vorher bekannt" : "Vorwissen offen"); continue; }
      if (s.stand==="verfallen") { zaehle("Nie ausgelöst"); continue; }
      if (s.stand!=="fertig") {
        zaehle(({geplant:"Geplant",offen:"Ausgelöst und offen",unklar:"Verlauf unklar"})[s.stand]);
        sperre.add(f);
        continue;
      }
      const a=abgleich(t), pair=t.pair.toUpperCase().replace(/\s/g,"");
      const gruppe=!a?.foto ? "unbekannt" : a.art==="neutral" ? "neutral" : (a.klar ? "" : "eher-")+a.art;
      const phase=J.phasen?.[f];
      const umfeld=phase && Date.parse(phase.erfasst)<zeit && phase.status==="bestätigt" ? phase.risiko : "Offen";
      const key=[pair,t.ls,zeit].join("|");
      schluessel.set(key,(schluessel.get(key)||0)+1);
      const st=a?.stabil;
      const stabil=(!Array.isArray(st) || st.length!==2 || !st.every(x=>["stabil","knapp","Teiltest"].includes(x)))
        ? "Stabilität unbekannt" : st.includes("Teiltest") ? "Teiltest"
        : st.includes("knapp") ? "Mindestens eine knapp" : "Beide stabil";
      alle.push({key,pair,gruppe,umfeld,f,stabil,conf:t.conf,r:nummer(s.r),status:t.status});
    }
    const fertig=alle.filter(x=>{
      if(schluessel.get(x.key)===1) return true;
      zaehle("Mögliche Dublette"); sperre.add(x.f); return false;
    });

    for(const x of fertig) if(x.gruppe==="unbekannt") sperre.add(x.f);
    const gemeinsam=fertig.filter(x=>!sperre.has(x.f));
    return {separat,fertig,gemeinsam,zaehler,sperre};
  }
  function statistik(liste) {
    const n=liste.length, werte=liste.map(x=>x.r);
    const sum=a=>a.reduce((x,y)=>x+y,0);
    const plus=werte.filter(x=>x>0), minus=werte.filter(x=>x<0);
    const mittel=a=>a.length ? sum(a)/a.length : null;
    return {n,summe:n?sum(werte):null,treffer:n?100*plus.length/n:null,
            gewinn:mittel(plus),verlust:mittel(minus),mittel:mittel(werte),
            pf:minus.length ? sum(plus)/-sum(minus) : null};
  }
  // Einheiten sind R je Signalwoche. Ausgelassene Setups kosten 0 R.
  function wochen(liste, filter) {
    const map=new Map();
    for(const x of liste) map.set(x.f,(map.get(x.f)||0)+(filter(x) ? x.r : 0));
    let stand=0, hoch=0, tief=0;
    const reihe=Array.from(map.keys()).sort().map(f=>{
      stand+=map.get(f); hoch=Math.max(hoch,stand); tief=Math.max(tief,hoch-stand);
      return {f,r:map.get(f)};
    });
    return {...statistik(reihe),rueckgang:reihe.length ? tief : null};
  }
  // Ausschließlich die bereits freigegebenen gemeinsamen Wochen aus analyse().
  function vergleich(gemeinsam) {
    const conf = new Map(), stabil = new Map();
    function add(map, name, x) {
      const key = name.toLocaleLowerCase("de");
      if (!map.has(key)) map.set(key, {name, liste:[]});
      map.get(key).liste.push(x);
    }
    for (const x of gemeinsam) {
      const seen = new Set();
      for (const c of x.conf) {
        const name = c.trim().replace(/\s+/g," "), key = name.toLocaleLowerCase("de");
        if (name && !seen.has(key)) add(conf,name,x);
        seen.add(key);
      }
      add(stabil,x.stabil,x);
    }
    function bilanz(liste) {
      const basis = wochen(liste,()=>true), klar = wochen(liste,x=>x.gruppe==="mit");
      const ohne = liste.filter(x=>x.gruppe!=="mit");
      const sum = a=>a.reduce((total,x)=>total+x.r,0);
      return {n:liste.length, wochen:basis.n, behalten:liste.length-ohne.length,
              basis:basis.summe, klar:klar.summe, delta:basis.n ? klar.summe-basis.summe : null,
              vermieden:Math.abs(sum(ohne.filter(x=>x.r<0))), entgangen:sum(ohne.filter(x=>x.r>0))};
    }
    const zeilen = map=>Array.from(map.values(),g=>({name:g.name,...bilanz(g.liste)}))
      .sort((a,b)=>a.name.localeCompare(b.name,"de"));
    return {gesamt:bilanz(gemeinsam), conf:zeilen(conf), stabil:zeilen(stabil)};
  }
  return {vergleich,arten,lesen,text,leer,pruefe,analyse,statistik,wochen};
}
