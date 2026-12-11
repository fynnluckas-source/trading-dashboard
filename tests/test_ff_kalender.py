import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ff_kalender as ff
import wochenbericht as wb

XML = b"""<?xml version="1.0" encoding="windows-1252"?>
<weeklyevents>
<event><title>Official Cash Rate</title><country>NZD</country><date><![CDATA[12-09-2026]]></date><time><![CDATA[1:00am]]></time>
<impact><![CDATA[High]]></impact><forecast><![CDATA[3.00%]]></forecast><previous><![CDATA[2.75%]]></previous>
<url><![CDATA[https://www.forexfactory.com/calendar/23-nz-official-cash-rate]]></url></event>
<event><title>CPI y/y</title><country>USD</country><date><![CDATA[12-10-2026]]></date><time><![CDATA[1:30pm]]></time>
<impact><![CDATA[High]]></impact><forecast><![CDATA[3.7%]]></forecast><previous><![CDATA[3.7%]]></previous><url><![CDATA[u2]]></url></event>
<event><title>Bank Holiday</title><country>EUR</country><date><![CDATA[12-08-2026]]></date><time><![CDATA[All Day]]></time>
<impact><![CDATA[Holiday]]></impact><forecast /><previous /><url><![CDATA[u3]]></url></event>
<event><title>CPI y/y</title><country>CNY</country><date><![CDATA[12-09-2026]]></date><time><![CDATA[1:30am]]></time>
<impact><![CDATA[Low]]></impact><forecast /><previous /><url /></event>
<event><title>Speaks</title><country>JPY</country><date><![CDATA[12-11-2026]]></date><time><![CDATA[12:15am]]></time>
<impact><![CDATA[Medium]]></impact><forecast /><previous /><url /></event>
</weeklyevents>"""


def test_xml_zeiten_in_utc_und_nur_unsere_waehrungen():
    t = {e["titel"] + e["waehrung"]: e for e in ff.lies_xml(XML)}
    assert set(t) == {"Official Cash RateNZD", "CPI y/yUSD", "Bank HolidayEUR", "SpeaksJPY"}   # CNY fehlt
    assert t["Official Cash RateNZD"]["zeit_utc"] == "2026-12-09T01:00:00Z"
    assert t["CPI y/yUSD"]["zeit_utc"] == "2026-12-10T13:30:00Z" and t["CPI y/yUSD"]["forecast"] == "3.7%"
    assert t["SpeaksJPY"]["zeit_utc"] == "2026-12-11T00:15:00Z"                                 # 12:15am ist kurz nach Mitternacht
    assert t["Bank HolidayEUR"]["zeit_text"] == "All Day" and t["Bank HolidayEUR"]["impact"] == "feiertag"
    assert t["Official Cash RateNZD"]["impact"] == "hoch" and t["SpeaksJPY"]["impact"] == "mittel"
    assert t["Official Cash RateNZD"]["url"].endswith("23-nz-official-cash-rate")


def test_json_ergibt_dieselben_ids_wie_xml():
    j = ff.lies_json([{"title": "Official Cash Rate", "country": "NZD", "date": "2026-12-08T20:00:00-05:00",
                       "impact": "High", "forecast": "3.00%", "previous": "2.75%"}])
    x = [e for e in ff.lies_xml(XML) if e["waehrung"] == "NZD"]
    assert j[0]["id"] == x[0]["id"] and j[0]["zeit_utc"] == x[0]["zeit_utc"] and j[0]["url"] == ""


def _df(zeilen):
    return pd.DataFrame([dict(dict.fromkeys(ff.SPALTEN, ""), **z) for z in zeilen], columns=ff.SPALTEN)


def test_neue_woche_ersetzt_nur_ihren_zeitraum_und_behaelt_links():
    alt = _df([{"id": "a", "zeit_utc": "2026-11-30T10:00:00Z", "titel": "alte Woche"},
               {"id": "b", "zeit_utc": "2026-12-09T10:00:00Z", "titel": "gestrichen"},
               {"id": "c", "zeit_utc": "2026-12-10T13:30:00Z", "titel": "CPI", "url": "link"}])
    neu = [dict(dict.fromkeys(ff.SPALTEN, ""), id="c", zeit_utc="2026-12-10T13:30:00Z", titel="CPI", forecast="3.7%"),
           dict(dict.fromkeys(ff.SPALTEN, ""), id="d", zeit_utc="2026-12-08T09:00:00Z", titel="neu")]
    df = ff.zusammenfuehren(alt, neu)
    assert list(df["id"]) == ["a", "d", "c"]                     # b liegt im neuen Zeitraum und fehlt dort: weg
    assert df.set_index("id").loc["c", "url"] == "link" and df.set_index("id").loc["c", "forecast"] == "3.7%"


class Antwort:
    def __init__(self, inhalt=b"", daten=None, status=200):
        self.content, self._daten, self.status = inhalt, daten, status

    def raise_for_status(self):
        if self.status != 200:
            raise RuntimeError(f"HTTP {self.status}")

    def json(self):
        return self._daten


def test_lade_xml_dann_json_dann_alter_stand(tmp_path, monkeypatch):
    monkeypatch.setattr(ff, "DATEI", tmp_path / "k.csv")
    s = ff.lade(lambda url: Antwort(XML))
    assert s == {"quelle": "xml", "fehler": None} and len(ff.lies()) == 4
    j = [{"title": "Neu", "country": "USD", "date": "2026-12-11T08:30:00-05:00", "impact": "High", "forecast": "", "previous": ""}]
    s = ff.lade(lambda url: Antwort(status=503) if url.endswith(".xml") else Antwort(daten=j))
    assert s["quelle"] == "json" and "XML" in s["fehler"]
    vorher = (tmp_path / "k.csv").read_text()
    s = ff.lade(lambda url: Antwort(status=503))
    assert s["quelle"] == "alt" and (tmp_path / "k.csv").read_text() == vorher       # Datei bleibt unverändert


def test_fuer_seite_von_montag_vorwoche_bis_sonntag_naechste_woche_mit_einem_tag_rand():
    df = _df([{"id": "0", "zeit_utc": "2026-11-28T23:00:00Z"}, {"id": "1", "zeit_utc": "2026-11-29T23:00:00Z"},
              {"id": "2", "zeit_utc": "2026-12-20T23:59:00Z"}, {"id": "3", "zeit_utc": "2026-12-21T09:00:00Z"},
              {"id": "4", "zeit_utc": "2026-12-22T00:00:00Z"}])
    r = ff.fuer_seite("2026-12-10", df=df, status={"quelle": "xml", "fehler": None})
    assert [z[0] for z in r["termine"]] == ["2026-11-29T23:00:00Z", "2026-12-20T23:59:00Z", "2026-12-21T09:00:00Z"]
    assert r["quelle"] == "xml" and ff.fuer_seite("2026-12-10", df=_df([])) is None


def test_wochenbericht_rote_termine_in_deutscher_zeit():
    df = _df([{"id": "1", "zeit_utc": "2026-12-10T13:30:00Z", "impact": "hoch", "waehrung": "USD", "titel": "CPI y/y", "forecast": "3.7%"},
              {"id": "2", "zeit_utc": "2026-12-10T14:00:00Z", "impact": "mittel", "waehrung": "USD", "titel": "egal"},
              {"id": "3", "zeit_utc": "2026-12-16T23:30:00Z", "impact": "hoch", "waehrung": "AUD", "titel": "Employment"},
              {"id": "4", "zeit_utc": "2026-12-09T22:59:00Z", "impact": "hoch", "waehrung": "NZD", "titel": "gestern"}])
    t = wb.ff_termine("2026-12-10", df=df)
    assert [(e["titel"], e["zeit"]) for e in t] == [("CPI y/y", "14:30")]          # AUD ist in Deutschland schon der 17.12.
    assert [e["titel"] for e in wb.ff_termine("2026-12-10", df=df, tage=8)] == ["CPI y/y", "Employment"]


def test_reicht_bis_ist_der_samstag_der_letzten_woche():
    df = pd.DataFrame({"zeit_utc": ["2026-12-14T08:00:00Z", "2026-12-18T21:30:00Z"]})
    assert ff.reicht_bis(df) == pd.Timestamp("2026-12-19")
    assert ff.reicht_bis(pd.DataFrame({"zeit_utc": ["2026-12-19T23:30:00Z"]})) == pd.Timestamp("2026-12-20") + pd.Timedelta(days=6)   # Sonntag 00:30 deutscher Zeit
    assert ff.reicht_bis(pd.DataFrame(columns=["zeit_utc"])) is None
