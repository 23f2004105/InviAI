"""Analytics: maths on synthetic prices, and the endpoint with stubbed Yahoo history."""

from datetime import date, timedelta

import numpy as np
import pytest

from app.services import analytics as an
from app.services.analytics import Holding, compute_analytics, sector_of
from app.services.market_data import market_data_service
from tests.conftest import register


def _dates(n, end=date(2026, 12, 18)):
    return [(end - timedelta(days=n - 1 - i)).isoformat() for i in range(n)]


def test_sector_lookup():
    assert sector_of("TCS.NS") == "Information Technology"
    assert sector_of("HDFCBANK.BO") == "Financial Services"
    assert sector_of("UNKNOWN.NS") == "Other"


def test_allocation_without_history():
    h = [Holding("TCS.NS", 10, 3000, 2000), Holding("INFY.NS", 10, 1000, 1000)]
    a = compute_analytics(h, {})
    assert a["total_return"] == pytest.approx(33.33, abs=0.01)
    assert a["sectors"] == [{"name": "Information Technology", "value": 4000, "percentage": 100.0}]
    assert a["largest_holding"] == {"symbol": "TCS.NS", "percentage": 75.0}
    assert a["returns"] is None and a["risk"] is None
    titles = {c["title"]: c["status"] for c in a["checks"]}
    assert titles["Single-stock concentration"] == "warning"
    assert titles["Diversification"] == "warning"


def test_steady_growth_has_no_drawdown_and_positive_returns():
    d = _dates(253)
    closes = {"TCS.NS": {x: 100 * 1.001 ** i for i, x in enumerate(d)}}
    a = compute_analytics([Holding("TCS.NS", 1, 128.9, 100)], closes)
    assert a["history_days"] == 253
    assert a["returns"]["daily"] == pytest.approx(0.1, abs=0.001)
    assert a["returns"]["one_year"] == pytest.approx((1.001 ** 252 - 1) * 100, abs=0.01)
    assert a["risk"]["max_drawdown"] == 0
    assert a["risk"]["volatility"] == pytest.approx(0, abs=0.01)


def test_beta_of_portfolio_that_moves_twice_the_index():
    rng = np.random.default_rng(1)
    idx_r = rng.normal(0, 0.01, 252)
    d = _dates(253)
    idx = np.concatenate([[100], 100 * np.cumprod(1 + idx_r)])
    stock = np.concatenate([[100], 100 * np.cumprod(1 + 2 * idx_r)])
    a = compute_analytics(
        [Holding("RELIANCE.NS", 1, stock[-1], 100)],
        {"RELIANCE.NS": dict(zip(d, stock))},
        dict(zip(d, idx)),
    )
    assert a["risk"]["beta"] == pytest.approx(2.0, abs=0.01)
    assert a["risk"]["value_at_risk"] > 0
    assert a["risk"]["max_drawdown"] < 0


def test_too_little_history_gives_no_risk_metrics():
    d = _dates(an.MIN_HISTORY_DAYS)
    a = compute_analytics([Holding("TCS.NS", 1, 100, 100)], {"TCS.NS": {x: 100.0 for x in d}})
    assert a["risk"] is None


def test_endpoint_uses_real_holdings(client, monkeypatch):
    d = _dates(120)
    walk = 100 * np.cumprod(1 + np.random.default_rng(7).normal(0.001, 0.01, len(d)))
    def history(symbol, period="1y", interval="1d"):   # same walk for stocks and NIFTY
        return [{"Date": x, "Close": float(c)} for x, c in zip(d, walk)]
    monkeypatch.setattr(market_data_service, "get_stock_history", history)

    headers = register(client)
    p = client.post("/api/portfolios/", json={"name": "Main"}, headers=headers).json()
    for sym in ("TCS", "HDFCBANK"):
        client.post(f"/api/portfolios/{p['id']}/assets",
                    json={"symbol": sym, "name": sym, "quantity": 10, "average_cost": 80}, headers=headers)

    a = client.get("/api/analytics/", headers=headers).json()
    assert a["total_value"] == 2000                      # stub price 100 x 20 shares
    assert a["total_return"] == 25.0
    assert {s["name"] for s in a["sectors"]} == {"Information Technology", "Financial Services"}
    assert a["risk"]["beta"] == pytest.approx(1.0, abs=0.01)
    assert a["is_sample_data"] is False


def test_endpoint_is_private_and_handles_empty(client):
    headers = register(client)
    a = client.get("/api/analytics/", headers=headers).json()
    assert a["holdings_count"] == 0 and a["risk"] is None
    assert client.get("/api/analytics/").status_code in (401, 403)
