"""Automatischer amtlicher Beschlussabruf mit konservativen Parsern."""
import re,json,io
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from fractions import Fraction
from datetime import datetime,timezone
import pandas as pd
from pypdf import PdfReader
from amtliche_daten import klar
import quellen_http
import zinsbeschluesse as z
STATUS=z.PFAD.with_name("zinsstatus.json")
ZONEN=dict(zip(z.fx.WAEHRUNGEN,["America/New_York","Europe/Berlin","Europe/London","Asia/Tokyo","Europe/Zurich","Australia/Sydney","Pacific/Auckland","America/Toronto"]))
INDEX={"USD":"https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm","EUR":"https://www.ecb.europa.eu/rss/press.html","GBP":"https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes","JPY":"https://www.boj.or.jp/en/mopo/mpmdeci/mpr_{year}/index.htm","CHF":"https://www.snb.ch/en/the-snb/mandates-goals/monetary-policy/decisions","AUD":"https://www.rba.gov.au/monetary-policy/int-rate-decisions/index.html","NZD":"https://www.rbnz.govt.nz/feeds/news","CAD":"https://www.bankofcanada.ca/core-functions/monetary-policy/key-interest-rate/"}
PAT={"USD":r"/newsevents/pressreleases/monetary(\d{8})a1.htm$","EUR":r"/ecb.mp(\d{6})[^/]*\.en.html$","GBP":r"/monetary-policy-summary-and-minutes/(\d{4})/([a-z]+)-\d{4}$","JPY":r"/k(\d{6})a.pdf$","CHF":r"/pre_(\d{8})$","AUD":r"/media-releases/(\d{4})/mr-(\d+)-(\d+).html$","NZD":r"/news/(\d{4})/(\d{2})/ocr-[^/?]+$","CAD":r"/fad-press-release-(\d{4}-\d{2}-\d{2})/$"}
DATE=r"(?:\d{1,2} [A-Z][a-z]+ \d{4}|[A-Z][a-z]+ \d{1,2},? \d{4})"
def hole(url):
 headers={}
 if urlsplit(url).hostname=="www.rbnz.govt.nz":
  headers["User-Agent"]="RBNZ-Automated-Agent/Privat/TradingDashboard"
 r=quellen_http.holen(url,timeout=15,headers=headers);r.raise_for_status()
 if urlsplit(r.url).hostname!=urlsplit(url).hostname:raise ValueError("Unerwartete Weiterleitung")
 if len(r.content)>8_000_000:raise ValueError("Antwort zu gross")
 if urlsplit(url).path.endswith(".pdf"):return " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
 return r.content.decode("utf-8-sig")
def finde(w,text,base):
 if w=="NZD":
  candidates=[]
  for item in ET.fromstring(text).findall(".//item"):
   u=item.findtext("link","").strip()
   if urlsplit(u).scheme=="https" and urlsplit(u).hostname==z.HOSTS[w] and re.search(PAT[w],u):
    candidates.append((pd.Timestamp(item.findtext("pubDate")).tz_convert("UTC"),u))
  if not candidates:raise ValueError("Kein OCR-Beschluss im amtlichen Feed")
  latest=max(d for d,u in candidates)
  urls={u for d,u in candidates if d==latest}
  if len(urls)!=1:raise ValueError("Mehrdeutige OCR-Meldungen")
  return urls.pop()
 links=re.findall(r'(?:href=["\x27]|<link>)([^"\x27<>]+)',text)
 urls={urljoin(base,l) for l in links}
 urls=[u for u in urls if urlsplit(u).hostname==z.HOSTS[w] and re.search(PAT[w],u)]
 if not urls:raise ValueError("Kein Beschlusslink im Index")
 def key(u):
  m=re.search(PAT[w],u)
  if w=="GBP":return (int(m[1]),pd.Timestamp("1 "+m[2]+" "+m[1]).month)
  if w=="AUD":return tuple(map(int,m.groups()))
  return m.groups()
 return max(urls,key=key)
def eins(pattern,s):
 m=re.search(pattern,s,re.I)
 if not m:raise ValueError("Beschlussformat nicht eindeutig")
 return m
def tag(s):return str(pd.Timestamp(s).date())
def zahl(s):
 if "-" in s:
  a,b=s.split("-",1);return float(a)+float(Fraction(b))
 return float(Fraction(s))
def parse(w,raw,url):
 s=klar(raw);m=re.search(PAT[w],url)
 r=dict(waehrung=w,bezeichnung={"USD":"Fed-Zielspanne (Obergrenze)","EUR":"EZB-Einlagenzins","GBP":"Bank Rate","JPY":"BoJ Overnight-Ziel (rund)","CHF":"SNB-Leitzins","AUD":"RBA Cash Rate Target","NZD":"RBNZ OCR","CAD":"BoC Overnight-Ziel"}[w],quelle=url,zeitzone=ZONEN[w],bekanntgabe_utc=None,wirksam_ab=None)
 if w in ("USD","JPY","EUR","CHF"):
  d=m[1];r["bekanntgabe_tag"]=tag("20"+d if len(d)==6 else d)
 elif w=="CAD":r["bekanntgabe_tag"]=m[1]
 else:r["bekanntgabe_tag"]=tag(eins(r"(?:Published on|Published:|Date|Published)\s*("+DATE+")",s)[1])
 if w=="USD":
  m=eins(r"target range of ([\d./-]+) to ([\d./-]+) percent",s)
  r["untergrenze"],r["wert"]=zahl(m[1]),zahl(m[2])
  r["wirksam_ab"]=tag(eins(r"Effective ("+DATE+r"),? the Federal Open Market Committee",s)[1])
 elif w=="EUR":
  r["wert"]=float(eins(r"deposit facility, the main refinancing operations and the marginal lending facility.{0,100}?([\d.]+)%,\s*[\d.]+% and [\d.]+%",s)[1])
  r["wirksam_ab"]=tag(eins(r"with effect from ("+DATE+")",s)[1])
 elif w=="CHF":
  r["wert"]=float(eins(r"SNB policy rate (?:unchanged at|at|to) (-?[\d.]+)%",s)[1])
  if re.search(r"SNB policy rate unchanged at",s):r["wirksam_ab"]=r["bekanntgabe_tag"]
  else:r["wirksam_ab"]=tag(eins(r"(?:applies|effective) from ("+DATE+")",s)[1])
 elif w=="JPY":
  r["wert"]=float(eins(r"uncollateralized overnight call rate.{0,80}?around ([\d.]+) percent",s)[1])
  r["wirksam_ab"]=tag(eins(r"(?:effective|applied) from ("+DATE+")",s)[1])
 elif w=="GBP":
  r["wert"]=float(eins(r"(?:maintain|increase|reduce) Bank Rate (?:at|to|by [\d.]+ percentage points, to) ([\d.]+)%",s)[1])
  if re.search(r"maintain Bank Rate at",s):r["wirksam_ab"]=r["bekanntgabe_tag"]
 elif w=="AUD":r["wert"]=float(eins(r"cash rate target.{0,90}?(?:to|at) ([\d.]+) per cent",s)[1])
 elif w=="NZD":r["wert"]=float(eins(r"Official Cash Rate.{0,60}?to ([\d.]+)(?:%| percent)",s)[1])
 elif w=="CAD":r["wert"]=float(eins(r"target for the overnight rate.{0,65}?(?:to|at) ([\d.]+)%",s)[1])
 if not -3<=r["wert"]<=25:raise ValueError("Zinssatz unplausibel")
 if "untergrenze" in r and not 0<=r["wert"]-r["untergrenze"]<=1:raise ValueError("Zielspanne unplausibel")
 if r["wirksam_ab"] and r["wirksam_ab"]<r["bekanntgabe_tag"]:raise ValueError("Wirksamkeit vor Beschluss")
 return r

CAD_UMSETZUNG="https://www.bankofcanada.ca/stats/bank_rate"

class _Tabelle(HTMLParser):
 def __init__(self):
  super().__init__();self.tables=[];self.rows=None;self.row=None;self.cell=None
 def handle_starttag(self,tag,attrs):
  if tag=="table":self.rows=[]
  elif tag=="tr" and self.rows is not None:self.row=[]
  elif tag in ("th","td") and self.row is not None:self.cell=[]
 def handle_data(self,data):
  if self.cell is not None:self.cell.append(data)
 def handle_endtag(self,tag):
  if tag in ("th","td") and self.cell is not None:
   self.row.append(" ".join("".join(self.cell).split()));self.cell=None
  elif tag=="tr" and self.row is not None:
   self.rows.append(self.row);self.row=None
  elif tag=="table" and self.rows is not None:
   self.tables.append(self.rows);self.rows=None

def cad_wirksam(raw,beschluss):
 """Nur die passende Zielzins-Spalte nach dem Beschluss akzeptieren."""
 parser=_Tabelle();parser.feed(raw)
 found=[]
 for rows in parser.tables:
  targets=[row for row in rows if row and row[0]=="Target for the overnight rate"]
  if not targets:continue
  if len(targets)!=1:raise ValueError("Mehrdeutige kanadische Zielzinszeile")
  heads=[row for row in rows if len(row)>1 and all(re.fullmatch(r"\d{4}-\d{2}-\d{2}",v) for v in row[1:])]
  if len(heads)!=1 or len(heads[0])!=len(targets[0]):raise ValueError("Kanadische Datumsspalten unklar")
  for d,v in zip(heads[0][1:],targets[0][1:]):
   days=(pd.Timestamp(d)-pd.Timestamp(beschluss["bekanntgabe_tag"])).days
   if 0<=days<=7 and abs(float(v)-beschluss["wert"])<1e-8:found.append(d)
 if len(found)!=1:raise ValueError("Keine eindeutige Umsetzung zum kanadischen Beschluss")
 return found[0]

def suche(w,now,fetch):
 """Index und neuesten Beschlusslink holen. BoJ fuehrt je Jahr einen eigenen Index: Bis zur ersten Sitzung im neuen Jahr
 fehlt er oder ist leer, dann gilt der Index des Vorjahres (nur fuer JPY, nur ein Jahr zurueck)."""
 jahre=[now.year,now.year-1] if w=="JPY" else [now.year]
 for i,j in enumerate(jahre):
  source=INDEX[w].format(year=j)
  try:return source,finde(w,fetch(source),source)
  except Exception:
   if i==len(jahre)-1:raise
def parlament(raw, now):
 """Parlamentsbericht nur mit eindeutigem MPC-Satz und passendem Publikationstag."""
 datum = re.findall(r'Published\s*<time\s+datetime="(\d{4}-\d\d-\d\d)"',raw,re.I)
 muster = (r"On (\d{1,2} [A-Za-z]+), the Bank of England['’]s Monetary Policy Committee "
           r"\(MPC\) announced it had (?:left interest rates unchanged at|"
           r"(?:cut|raised|increased|reduced) interest rates (?:by [\d.]+ percentage points? )?to) "
           r"(\d+(?:\.\d+)?)%")
 treffer = re.findall(muster,klar(raw),re.I)
 if len(datum)!=1 or len(treffer)!=1:
  raise ValueError("Britischer Parlamentsbericht nicht eindeutig")
 d=pd.Timestamp(datum[0])
 ort=now.tz_convert("Europe/London").date()
 wert=float(treffer[0][1])
 if pd.Timestamp(treffer[0][0]+" "+datum[0][:4])!=d or not 0 <= (ort-d.date()).days <= 90 or not 0 <= wert <= 25:
  raise ValueError("Datum oder Bank Rate unplausibel")
 if any(datum[0]<t<=str(ort) for t in z.kalender.TERMINE["6B"]):
  raise ValueError("Parlamentsbericht vor neuerer Sitzung")
 return dict(waehrung="GBP",bezeichnung="Bank Rate",quelle=z.PARLAMENT,zeitzone=ZONEN["GBP"],
             bekanntgabe_utc=None,bekanntgabe_tag=datum[0],wirksam_ab=None,wert=wert)

def atomic(path,data):
 temp=path.with_suffix(".tmp");temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");temp.replace(path)
def aktualisieren(jetzt=None,fetch=hole,pfad=z.PFAD,statuspfad=STATUS):
 now=z.utc(jetzt or datetime.now(timezone.utc));stamp=now.isoformat()
 register=z.lies(pfad);status=[]
 for w in z.fx.WAEHRUNGEN:
  source=INDEX[w].format(year=now.year);out=dict(waehrung=w,versuch_utc=stamp,ok=False,quelle=source)
  try:
   try:
    source,u=suche(w,now,fetch);out["quelle"]=source;r=parse(w,fetch(u),u)
   except Exception as direkt:
    if w!="GBP":raise
    out["direkt_fehler"]=str(direkt)[:160]
    u=z.PARLAMENT
    out["quelle"]=u
    r=parlament(fetch(u),now)
    for x in register:
     if x["waehrung"]=="GBP" and x["bekanntgabe_tag"]==r["bekanntgabe_tag"]:
      if x["wert"]!=r["wert"]:raise ValueError("Bank Rate widerspricht dem Archiv")
      if x["quelle"]!=u:raise ValueError("Originalbeschluss bleibt vorrangig")
   if r["bekanntgabe_tag"]>str(now.tz_convert(ZONEN[w]).date()):raise ValueError("Zukuenftiger Beschluss")
   old=[x for x in register if x["waehrung"]==w]
   if old and r["bekanntgabe_tag"]<max(x["bekanntgabe_tag"] for x in old):raise ValueError("Index hinter Archiv")
   if w=="AUD":
    overview="https://www.rba.gov.au/cash-rate-target-overview.html";t=klar(fetch(overview))
    m=eins(r"Cash rate target ([\d.]+) % Effective date ("+DATE+")",t)
    if float(m[1])!=r["wert"]:raise ValueError("RBA-Uebersicht passt nicht zum Beschluss")
    r["wirksam_ab"]=tag(m[2]);r["wirksam_quelle"]=overview
    if r["wirksam_ab"]<r["bekanntgabe_tag"]:raise ValueError("RBA-Datum unpassend")
   if w=="CAD":
    try:
     r["wirksam_ab"]=cad_wirksam(fetch(CAD_UMSETZUNG),r);r["wirksam_quelle"]=CAD_UMSETZUNG
    except Exception as e:
     out["wirksam_fehler"]=str(e)[:160]
     print("::warning::CAD Wirksamkeit offen: "+out["wirksam_fehler"])
   r.update(id=w+"-"+r["bekanntgabe_tag"]+"-"+stamp,geprueft_utc=stamp,erfasst_utc=stamp)
   if not any(x["id"]==r["id"] for x in register): register.append(r)
   out.update(ok=True,quelle=u,bekanntgabe=r["bekanntgabe_tag"],wert=r["wert"],wirksam_ab=r["wirksam_ab"])
  except Exception as e:
   out["fehler"]=type(e).__name__+": "+str(e)[:160];print("::warning::Zinsbeschluss "+w+": "+out["fehler"])
  status.append(out)
 atomic(pfad,register);atomic(statuspfad,status)
 return status
def status_html(jetzt):
 from html import escape
 try:rows=json.loads(STATUS.read_text(encoding="utf-8"))
 except (OSError,ValueError):return "<p>Automatischer Beschlussabruf noch nicht dokumentiert.</p>"
 pieces=[]
 for r in rows:
  stale=(z.utc(jetzt)-z.utc(r["versuch_utc"])).total_seconds()>36*3600
  text="Abruf OK" if r["ok"] else "Abruf offen: "+r.get("fehler","unbekannt")
  if r.get("direkt_fehler"):text+=" · Zweitquelle Unterhaus · BoE direkt nicht erreichbar oder nicht auswertbar"
  if r.get("wirksam_fehler"):text+="; Wirksamkeit offen: "+r["wirksam_fehler"]
  if stale:text+="; Abrufstatus aelter als 36 Stunden"
  pieces.append("<li>"+escape(r["waehrung"]+": "+text+" ("+r["versuch_utc"]+")")+"</li>")
 return "<details><summary>Automatische Beschlussprüfung</summary><ul>"+"".join(pieces)+"</ul></details>"
if __name__=="__main__":
 for r in aktualisieren():print(r["waehrung"],r["ok"],r.get("bekanntgabe"),r.get("wert"),r.get("wirksam_ab"))
