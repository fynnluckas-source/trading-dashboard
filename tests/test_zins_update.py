import json
from pathlib import Path
import pytest
import zins_update as u
import zinsbeschluesse as z

CA="https://www.bankofcanada.ca/2026/12/fad-press-release-2026-12-09/"
CA_TEXT="The Bank of Canada today increased its target for the overnight rate by 25 basis points to 2.75%, with the Bank Rate at 3%."
US="https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a1.htm"
US_TEXT="Effective December 10, 2026, the Federal Open Market Committee directs the Desk to maintain the federal funds rate in a target range of 4 to 4-1/4 percent."
def test_fed_range_and_effective():
 r=u.parse("USD",US_TEXT,US)
 assert (r["untergrenze"],r["wert"],r["wirksam_ab"])==(4,4.25,"2026-12-10")
def test_canada_not_bank_rate_or_invented_effective():
 r=u.parse("CAD",CA_TEXT,CA)
 assert r["wert"]==2.75 and r["wirksam_ab"] is None
@pytest.mark.parametrize("text",["target for the overnight rate",CA_TEXT.replace("2.75%","100%"),"Bank Rate at 3%"])
def test_missing_or_wrong_rate_rejected(text):
 with pytest.raises(ValueError):u.parse("CAD",text,CA)
def test_latest_discovery_and_host():
 older=CA.replace("12-09","10-28")
 html=f'<a href="{older}">old</a><a href="{CA}">new</a><a href="https://evil.test/2027/01/fad-press-release-2027-01-27/">bad</a>'
 assert u.finde("CAD",html,u.INDEX["CAD"])==CA
def test_failures_preserve_verification_and_success_versioned(tmp_path):
 p=tmp_path/"r.json";status=tmp_path/"s.json"
 initial=[x for x in z.lies() if x["id"].startswith("ECB-")]
 p.write_text(json.dumps(initial))
 def fetch(url):
  if url==u.INDEX["CAD"]:return f'<a href="{CA}">decision</a>'
  if url==CA:return CA_TEXT
  raise ValueError("unavailable")
 rows=u.aktualisieren("2026-12-20T14:00:00Z",fetch,p,status)
 assert sum(r["ok"] for r in rows)==1
 saved=z.lies(p)
 assert saved[0]==initial[0]
 assert saved[-1]["geprueft_utc"]=="2026-12-20T14:00:00+00:00"
 u.aktualisieren("2026-12-20T15:00:00Z",fetch,p,status)
 assert len(z.lies(p))==3
 assert z.lies(p)[1]==saved[1]
def test_future_rejected(tmp_path):
 p=tmp_path/"r.json";p.write_text("[]")
 future=CA.replace("2026-12-09","2027-01-27")
 def fetch(url):
  if url==u.INDEX["CAD"]:return f'<a href="{future}">future</a>'
  if url==future:return CA_TEXT
  raise ValueError("missing")
 r=u.aktualisieren("2026-12-20T14:00:00Z",fetch,p,tmp_path/"s.json")
 assert not any(x["ok"] for x in r) and json.loads(p.read_text())==[]
def test_snb_unchanged():
 url="https://www.snb.ch/en/publications/communication/press-releases-restricted/pre_20261210"
 r=u.parse("CHF","Swiss National Bank leaves SNB policy rate unchanged at 0%",url)
 assert r["wert"]==0 and r["wirksam_ab"]=="2026-12-10"
def test_unknown_effective_visible():
 import pandas as pd
 r=u.parse("CAD",CA_TEXT,CA)
 r.update(id="test",erfasst_utc="2026-12-20T12:00:00Z",geprueft_utc="2026-12-20T12:00:00Z")
 data=pd.DataFrame(1.,index=pd.to_datetime(["2026-12-18"]),columns=z.fx.WAEHRUNGEN)
 html=z.render("2026-12-20T13:00:00Z",data,[r])
 assert "Wirksamkeitsdatum noch nicht belegt" in html

def test_announced_range_not_yet_effective():
 import pandas as pd
 r=u.parse("USD",US_TEXT,US)
 r.update(id="us",erfasst_utc="2026-12-09T20:00:00Z",geprueft_utc="2026-12-09T20:00:00Z")
 data=pd.DataFrame(1.,index=pd.to_datetime(["2026-12-09"]),columns=z.fx.WAEHRUNGEN)
 out=z.auswertung("2026-12-09T21:00:00Z",data,[r])
 assert next(x for x in out["waehrungen"] if x["waehrung"]=="USD")["status"]=="angekuendigt"

NZ="https://www.rbnz.govt.nz/news-and-events/news/2026/12/ocr-increased-by-25-basis-points-to-3-percent"

def rss_item(url,date):
 return f"<item><link>{url}</link><pubDate>{date}</pubDate></item>"

def test_rbnz_feed_sorts_publication_not_month_or_title():
 older=NZ.replace("increased","maintained")
 feed="<rss><channel>"+rss_item(older,"Tue, 01 Dec 2026 14:00:00 +1300")+rss_item(NZ,"Wed, 09 Dec 2026 14:00:00 +1300")+"</channel></rss>"
 assert u.finde("NZD",feed,u.INDEX["NZD"])==NZ

def test_rbnz_ambiguous_feed_rejected():
 item=rss_item(NZ,"Wed, 09 Dec 2026 14:00:00 +1300")
 with pytest.raises(ValueError,match="Mehrdeutige"):
  u.finde("NZD","<rss>"+item+item.replace("increased","maintained")+"</rss>",u.INDEX["NZD"])

def test_rbnz_date_and_rate_not_effective_invented():
 r=u.parse("NZD","Published: 09 December 2026 The Committee agreed to increase the Official Cash Rate (OCR) by 25 basis points to 3 percent.",NZ)
 assert r["wert"]==3 and r["bekanntgabe_tag"]=="2026-12-09" and r["wirksam_ab"] is None

def test_rbnz_required_identity_only_for_official_host(monkeypatch):
 calls=[]
 class Response:
  content=b"ok"
  def raise_for_status(self):pass
 def get(url,**kw):
  calls.append((url,kw));r=Response();r.url=url;return r
 monkeypatch.setattr(u.quellen_http,"holen",get)
 u.hole(NZ);u.hole(CA)
 assert calls[0][1]["headers"]["User-Agent"]=="RBNZ-Automated-Agent/Privat/TradingDashboard"
 assert calls[1][1]["headers"]=={}

TABLE="""<table><tr><th></th><th>2026-10-29</th><th>2026-12-10</th></tr>
<tr><th>Bank Rate</th><td>2.75</td><td>3.00</td></tr>
<tr><th>Target for the overnight rate</th><td>2.50</td><td>2.75</td></tr></table>"""

def test_canada_effective_matches_target_column():
 assert u.cad_wirksam(TABLE,{"bekanntgabe_tag":"2026-12-09","wert":2.75})=="2026-12-10"

@pytest.mark.parametrize("table",[
 TABLE.replace("2.75</td></tr>","3.00</td></tr>"),
 TABLE.replace("2026-12-10","2026-12-08"),
 TABLE.replace("2026-12-10","2027-01-10"),
 TABLE.replace("<th>2026-12-10</th>",""),
])
def test_canada_missing_mismatched_or_distant_not_guessed(table):
 with pytest.raises(ValueError):u.cad_wirksam(table,{"bekanntgabe_tag":"2026-12-09","wert":2.75})

def test_boj_jahreswechsel_nutzt_vorjahresindex():
 neu=u.INDEX["JPY"].format(year=2027);alt=u.INDEX["JPY"].format(year=2026)
 link="https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261218a.pdf"
 def fetch(url):
  if url==neu:raise ValueError("404")
  if url==alt:return f'<a href="{link}">Dec</a>'
  raise ValueError("unerwartet")
 assert u.suche("JPY",z.utc("2027-01-05T06:00:00Z"),fetch)==(alt,link)
 with pytest.raises(ValueError):u.suche("CAD",z.utc("2027-01-05T06:00:00Z"),fetch)
