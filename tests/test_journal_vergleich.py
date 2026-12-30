"""J1 mit den echten JavaScript-Funktionen und erfundenen Daten testen."""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build_seite


def test_phasen_ohne_rueckrechnung(tmp_path):
    p = tmp_path / "marktphasen.csv"
    assert build_seite.journal_phasen(p) == {}
    with p.open("w", newline="", encoding="utf-8") as file:
        w = csv.writer(file)
        w.writerow(["freitag", "regel", "erfasst_utc", "stand"])
        for i, modus in enumerate(["historisch", "vorwaerts", "vorwaerts"]):
            d = dict(freitag="2026-12-11", regel="U1-v1", erfasst=f"2026-12-12T0{i}:00:00Z",
                     modus=modus, gespeichert=True, risiko="Neutral", risikostatus="bestätigt")
            w.writerow([d["freitag"], d["regel"], d["erfasst"], json.dumps(d)])
    assert build_seite.journal_phasen(p)["2026-12-11"]["erfasst"] == "2026-12-12T01:00:00Z"


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_journal_vergleich():
    html = (ROOT / "seite_vorlage.html").read_text(encoding="utf-8")
    code = (ROOT / "journal_vergleich.js").read_text(encoding="utf-8")
    code += html[html.index("// ---------- Ampel-Abgleich"):html.index("const ABGLEICH_TEXT")]
    code += html[html.index("  function simForm("):html.index("\n  }",html.index("  function simAnzeige("))+4]
    code += r"""
const assert = require("node:assert/strict");
Date.now=()=>Date.parse("2027-01-01T10:00Z");
const f="2026-12-11", foto={um:"2026-12-12T07:27Z",regel:"A1-v1",
  ampeln:{EUR:"neutral",AUD:"short",USD:"long",JPY:"neutral"}};
const J={fotos:{[f]:[foto]},phasen:{[f]:{erfasst:"2026-12-12T11:00Z",risiko:"Neutral",status:"bestätigt"}}};
const sim=journalVergleich(J,abgleich,entscheidung,signalFreitag);
assert.equal(sim.leer().art,"unklar");
const s={...sim.leer(),art:"regel",stand:"fertig",bekannt:"nein",r:"1,5"};
const nach=sim.text("Kommentar",s);
assert.deepEqual(sim.lesen(nach),s);
assert.equal(sim.text(nach,null),"Kommentar");
assert.equal(sim.text(nach,s),nach);
assert.ok(sim.lesen(nach+"\n"+nach).fehler);
const t={status:"Idee",pair:"AUD/USD",ls:"Short",vor:"Entscheidung UTC: 2026-12-12T10:00:00.000Z",
         conf:["A"],risk:0.5,nach};
const folge={...t,status:"Genommen",pair:"EUR/USD",wl:"Win",wlpct:100,
             vor:"Entscheidung UTC: 2026-12-12T12:00:00.000Z",nach:sim.text("",{...s,r:"-1"})};
const a=sim.analyse([t,folge,{...t,nach:"nur Text"}]);
assert.equal(a.gemeinsam.length,2);
assert.deepEqual(a.fertig.map(x=>x.gruppe),["mit","eher-mit"]);
assert.deepEqual(a.fertig.map(x=>x.umfeld),["Offen","Neutral"]);
assert.equal(sim.statistik(a.fertig).mittel,0.25);
assert.equal(sim.statistik(a.fertig).pf,1.5);
assert.equal(sim.statistik(a.fertig).treffer,50);
assert.equal(sim.wochen(a.gemeinsam,x=>x.gruppe==="mit").summe,1.5);
assert.equal(sim.wochen(a.gemeinsam,()=>false).summe,0);
assert.equal(sim.wochen([],()=>true).summe,null);
assert.equal(sim.wochen([{f:"3",r:1},{f:"1",r:2},{f:"2",r:-3}],()=>true).rueckgang,3);
assert.equal(sim.analyse([t,t]).fertig.length,0);
for (const stand of ["offen","geplant","unklar"]) {
  const b=sim.analyse([t,{...folge,nach:sim.text("",{...s,stand})}]);
  assert.equal(b.fertig.length,1); assert.equal(b.gemeinsam.length,0);
}
for (const opts of [{bekannt:"ja"},{bekannt:"unbekannt"},{stand:"verfallen"}]) {
  const b=sim.analyse([t,{...folge,status:"Idee",nach:sim.text("",{...s,...opts})}]);
  assert.equal(b.gemeinsam.length,1);
}
for (const r of ["","NaN","-","2%","1.1.1"]) assert.ok(sim.pruefe(t,{...s,r}));
assert.equal(sim.pruefe(t,{...s,r:"0"}),"");
assert.ok(sim.pruefe({...t,risk:0},s));
assert.ok(sim.pruefe({...t,conf:[]},s));
assert.equal(sim.analyse([{...t,ls:"Long"}]).fertig[0].gruppe,"gegen");
assert.equal(sim.analyse([{...t,pair:"EUR/JPY"}]).fertig[0].gruppe,"neutral");
const alt="Kommentar\nSimulation J1 · fertig · nein · offen · -2 R";
assert.equal(sim.lesen(alt).art,"alt");
assert.equal(sim.text(alt,sim.lesen(alt)),alt);
assert.ok(sim.lesen(alt+" · falsch").fehler);
const extra=(art,r,stand="fertig")=>({...t,nach:sim.text("",{...s,art,r,stand})});
const mix=[t,folge,{...t,nach:alt},extra("beobachtung","99"),extra("unklar","-99"),extra("beobachtung","","offen")];
const getrennt=sim.analyse(mix);
assert.deepEqual(getrennt.gemeinsam,a.gemeinsam);
assert.deepEqual(getrennt.fertig,a.fertig);
assert.deepEqual(getrennt.separat,[{art:"alt",r:-2},{art:"beobachtung",r:99},{art:"unklar",r:-99}]);
const esc=String, zahl=n=>String(n);
assert.match(simForm(t),/value="regel" selected/);
assert.match(simForm({nach:alt}),/Altbestand/);
assert.match(simAnzeige(mix),/3 separat abgeschlossen/);
assert.match(simAnzeige(mix),/Gleiche Signalwochen · 1 auswertbar/);
assert.doesNotMatch(simAnzeige(mix.slice(2)),/Hauptvergleich/);
const v=sim.vergleich(getrennt.gemeinsam);
assert.deepEqual(v.gesamt,{n:2,wochen:1,behalten:1,basis:0.5,klar:1.5,delta:1,vermieden:1,entgangen:0});
assert.equal(v.stabil[0].name,"Stabilität unbekannt");
assert.match(simAnzeige(mix),/Nach Confluence/);
assert.match(simAnzeige(mix),/Nach Stabilität vor der Entscheidung/);
assert.equal(sim.vergleich([]).gesamt.delta,null);
foto.stabil={USD:"stabil",AUD:"stabil",EUR:"knapp"};
const testSet=[{...t,conf:[" a ","A","Zone"]},{...folge,nach:sim.text("",{...s,r:"2"})}];
const mit=sim.vergleich(sim.analyse(testSet).gemeinsam);
assert.equal(mit.gesamt.delta,-2);
assert.equal(mit.gesamt.entgangen,2);
assert.equal(mit.conf.length,2);
assert.equal(mit.conf[0].n,2);
assert.equal(mit.conf[1].delta,0);
assert.equal(mit.stabil.find(x=>x.name==="Beide stabil").behalten,1);
assert.equal(mit.stabil.find(x=>x.name==="Mindestens eine knapp").klar,0);
foto.stabil.AUD="Teiltest";
assert.equal(sim.vergleich(sim.analyse([t]).gemeinsam).stabil[0].name,"Teiltest");
assert.equal(sim.vergleich(sim.analyse([t,{...folge,nach:sim.text("",{...s,stand:"offen"})}]).gemeinsam).conf.length,0);
assert.ok(sim.pruefe({...t,conf:[" "]},s));
delete foto.stabil;
delete J.fotos[f];
const b=sim.analyse([t]);
assert.equal(b.fertig[0].gruppe,"unbekannt");
assert.equal(b.gemeinsam.length,0);
"""
    subprocess.run(["node"], input=code, encoding="utf-8", check=True, timeout=30)


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_eigene_confluence():
    html = (ROOT / "seite_vorlage.html").read_text(encoding="utf-8")
    code = html[html.index("  function confName("):html.index("  const knoepfe = ")]
    code = """
const assert = require("node:assert/strict");
const gespeichert = [], schreib = (k, v) => gespeichert.push([k, v]);
const S = {schema:{conf:["COT","4H BOS"]}, form:{id:null, werte:{conf:["COT"]}, confNeu:""}};
""" + code + """
const da = ["COT", "4H BOS"];
assert.equal(confName("  Order   Block ", da).name, "Order Block");
assert.equal(confName("cot", da).name, "COT");
assert.equal(confName("Fib 0,618 bis 0,76", da).name, "Fib 0.618 bis 0.76");
assert.ok(confName("A, B", da).fehler);
assert.ok(confName("   ", da).fehler);
assert.ok(confName("x".repeat(101), da).fehler);
S.form.confNeu = "Order Block";
assert.equal(confHinzu(), true);
assert.deepEqual(S.form.werte.conf, ["COT","Order Block"]);
assert.equal(S.form.confNeu, "");
assert.deepEqual(JSON.parse(gespeichert.at(-1)[1]).conf, ["COT","Order Block"]);
assert.deepEqual(confListe(), ["COT","4H BOS","Order Block"]);
S.form.confNeu = "order block";
confHinzu();
assert.deepEqual(S.form.werte.conf, ["COT","Order Block"]);
S.form.confNeu = "A, B";
assert.equal(confHinzu(), false);
assert.equal(S.form.confNeu, "A, B");
assert.deepEqual(S.form.werte.conf, ["COT","Order Block"]);
S.schema = null;
assert.deepEqual(confListe(), ["COT","Order Block"]);
"""
    r = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
