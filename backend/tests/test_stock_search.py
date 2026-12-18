"""Stock search covers every NSE/BSE listing Yahoo knows, not just a built-in list."""

import pytest

from app.routers import market
from app.services import market_data as md


class _Response:
    def __init__(self, documents):
        self._documents = documents

    def raise_for_status(self):
        pass

    def json(self):
        return {"finance": {"result": [{"documents": self._documents}]}}


def _doc(symbol, name):
    return {"symbol": symbol, "shortName": name, "quoteType": "equity"}


@pytest.fixture
def yahoo(monkeypatch):
    """Yahoo's lookup endpoint, answering with whatever the test puts in `documents`."""
    state = {"documents": [], "calls": 0, "down": False}

    def get(url, params=None, **kwargs):
        state["calls"] += 1
        if state["down"]:
            raise RuntimeError("network down")
        return _Response(state["documents"])

    monkeypatch.setattr(md.yahoo_http, "get", get)
    monkeypatch.setattr(market, "market_service", md.MarketDataService())
    return state


def _search(client, q, **params):
    r = client.get("/api/market/search", params={"q": q, **params})
    assert r.status_code == 200, r.text
    return r.json()


def test_finds_stocks_outside_the_built_in_list(client, yahoo):
    yahoo["documents"] = [_doc("IRCTC.NS", "INDIAN RAIL TOUR CORP LTD"), _doc("IRCTC.BO", "IRCTC")]
    assert _search(client, "irctc") == [
        {"symbol": "IRCTC.NS", "name": "INDIAN RAIL TOUR CORP LTD", "exchange": "NSE", "type": "stock"},
        {"symbol": "IRCTC.BO", "name": "IRCTC", "exchange": "BSE", "type": "stock"},
    ]


def test_foreign_listings_are_left_out(client, yahoo):
    yahoo["documents"] = [_doc("BAC", "Bank of America"), _doc("PNB.NS", "PUNJAB NATIONAL BANK")]
    symbols = [s["symbol"] for s in _search(client, "punjab")]
    assert symbols == ["PNB.NS"]


def test_stock_in_both_sources_is_listed_once(client, yahoo):
    yahoo["documents"] = [_doc("INFY.NS", "INFOSYS LIMITED")]
    symbols = [s["symbol"] for s in _search(client, "infy")]
    assert symbols == ["INFY.NS"]


def test_exchange_filter_applies_to_yahoo_results(client, yahoo):
    yahoo["documents"] = [_doc("IRCTC.NS", "IRCTC"), _doc("IRCTC.BO", "IRCTC")]
    symbols = [s["symbol"] for s in _search(client, "irctc", exchange="bse")]
    assert symbols == ["IRCTC.BO"]


def test_built_in_list_still_works_when_yahoo_is_down(client, yahoo):
    yahoo["down"] = True
    symbols = [s["symbol"] for s in _search(client, "wipro")]
    assert symbols == ["WIPRO.NS"]


def test_old_company_name_finds_the_renamed_stock(client, yahoo):
    symbols = [s["symbol"] for s in _search(client, "zomato")]   # Yahoo has no "zomato" any more
    assert symbols == ["ETERNAL.NS"]


def test_repeated_search_is_served_from_cache(client, yahoo):
    yahoo["documents"] = [_doc("IRCTC.NS", "IRCTC")]
    _search(client, "irctc")
    _search(client, "IRCTC ")
    assert yahoo["calls"] == 1
