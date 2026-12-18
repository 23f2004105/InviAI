"""
Analytics Router
Performance, risk and allocation metrics across all of the user's holdings,
computed from stored holdings and one year of Yahoo Finance daily prices.
"""

from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import LocalUser, Portfolio
from app.routers.assets import refresh_stale_prices
from app.routers.auth_local import get_current_user
from app.routers.optimize import _closes
from app.services.analytics import Holding, compute_analytics

router = APIRouter()

BENCHMARK = "^NSEI"  # NIFTY 50


# ========================================
# Endpoint
# ========================================

@router.get("/")
def get_analytics(
    db: Session = Depends(get_db),
    current_user: LocalUser = Depends(get_current_user),
):
    """
    Returns, risk metrics (volatility, Sharpe, beta vs NIFTY 50, max drawdown,
    95% VaR), sector allocation and health checks for the user's holdings.
    """
    portfolios = db.query(Portfolio).filter(Portfolio.user_id == current_user.id).all()
    refresh_stale_prices(db, portfolios)

    by_symbol = {}
    for portfolio in portfolios:
        for a in portfolio.assets:
            h = by_symbol.setdefault(a.symbol, Holding(a.symbol, 0.0, 0.0, 0.0))
            h.quantity += a.quantity or 0
            h.value += a.current_value or 0
            h.cost += a.total_cost or 0
    holdings = [h for h in by_symbol.values() if h.quantity > 0]

    symbols = [h.symbol for h in holdings] + [BENCHMARK]
    if holdings:
        with ThreadPoolExecutor(max_workers=min(8, len(symbols))) as pool:
            fetched = dict(zip(symbols, pool.map(_closes, symbols)))
    else:
        fetched = {}

    benchmark, _ = fetched.pop(BENCHMARK, ({}, False))
    closes = {s: c for s, (c, _) in fetched.items() if c}
    result = compute_analytics(holdings, closes, benchmark or None)
    result["is_sample_data"] = any(sample for _, sample in fetched.values())
    return result
