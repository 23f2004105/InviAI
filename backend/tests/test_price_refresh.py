"""Listing portfolios refreshes holding prices that are older than a few minutes."""

from datetime import datetime, timedelta, timezone

from app.models import Asset
from app.services.market_data import market_data_service
from tests.conftest import register


def _portfolio_with_reliance(client, headers):
    p = client.post("/api/portfolios/", json={"name": "Main"}, headers=headers).json()
    r = client.post(
        f"/api/portfolios/{p['id']}/assets",
        json={"symbol": "RELIANCE", "name": "Reliance", "quantity": 10, "average_cost": 80},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return p


def _age_prices(db_session, minutes):
    db = db_session()
    db.query(Asset).update({Asset.last_price_update: datetime.now(timezone.utc) - timedelta(minutes=minutes)})
    db.commit()
    db.close()


def _market_moves_to(monkeypatch, price, is_mock=False):
    monkeypatch.setattr(
        market_data_service, "get_current_price",
        lambda s: {"symbol": s, "current_price": price, "is_mock": is_mock},
    )


def test_stale_prices_are_refreshed_on_listing(client, db_session, monkeypatch):
    headers = register(client)
    _portfolio_with_reliance(client, headers)          # bought 10 @ 80, priced at 100
    _age_prices(db_session, 60)
    _market_moves_to(monkeypatch, 120.0)

    listed = client.get("/api/portfolios/", headers=headers).json()
    assert listed[0]["current_value"] == 1200
    assert listed[0]["total_returns"] == 400
    assets = client.get(f"/api/portfolios/{listed[0]['id']}/assets", headers=headers).json()
    assert assets[0]["current_price"] == 120.0


def test_fresh_prices_are_not_refetched(client, db_session, monkeypatch):
    headers = register(client)
    _portfolio_with_reliance(client, headers)
    _market_moves_to(monkeypatch, 120.0)               # price was just set, so no refetch

    listed = client.get("/api/portfolios/", headers=headers).json()
    assert listed[0]["current_value"] == 1000


def test_sample_prices_never_overwrite_real_ones(client, db_session, monkeypatch):
    headers = register(client)
    _portfolio_with_reliance(client, headers)
    _age_prices(db_session, 60)
    _market_moves_to(monkeypatch, 999.0, is_mock=True)  # Yahoo down: fallback price

    listed = client.get("/api/portfolios/", headers=headers).json()
    assert listed[0]["current_value"] == 1000


def test_quote_errors_do_not_break_listing(client, db_session, monkeypatch):
    headers = register(client)
    _portfolio_with_reliance(client, headers)
    _age_prices(db_session, 60)

    def boom(symbol):
        raise RuntimeError("network down")
    monkeypatch.setattr(market_data_service, "get_current_price", boom)

    r = client.get("/api/portfolios/", headers=headers)
    assert r.status_code == 200
    assert r.json()[0]["current_value"] == 1000


def test_refresh_button_never_saves_sample_prices(client, db_session, monkeypatch):
    headers = register(client)
    p = _portfolio_with_reliance(client, headers)
    _market_moves_to(monkeypatch, 999.0, is_mock=True)

    r = client.post(f"/api/portfolios/{p['id']}/assets/refresh-prices", headers=headers)
    assert r.status_code == 200
    assert r.json()[0]["current_price"] == 100


def test_refresh_button_saves_live_prices(client, db_session, monkeypatch):
    headers = register(client)
    p = _portfolio_with_reliance(client, headers)
    _market_moves_to(monkeypatch, 120.0)

    r = client.post(f"/api/portfolios/{p['id']}/assets/refresh-prices", headers=headers)
    assert r.json()[0]["current_price"] == 120


def test_prices_three_minutes_old_are_refreshed(client, db_session, monkeypatch):
    headers = register(client)
    _portfolio_with_reliance(client, headers)
    _age_prices(db_session, 3)
    _market_moves_to(monkeypatch, 120.0)

    assert client.get("/api/portfolios/", headers=headers).json()[0]["current_value"] == 1200
