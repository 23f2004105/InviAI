"""
Portfolio analytics from a user's real holdings and one year of daily prices.

Pure functions (no I/O) so they can be tested with synthetic data. The value
history is "today's holdings at past prices": sum(quantity x close) per day.
"""

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional

import numpy as np

from app.services.optimizer import RISK_FREE_RATE, TRADING_DAYS

MIN_HISTORY_DAYS = 30          # fewer common days than this: no risk metrics
CONCENTRATION_LIMIT = 25.0     # % of portfolio in one stock before a warning
SECTOR_LIMIT = 40.0            # % of portfolio in one sector before a warning

# NSE sector of the stocks the app offers in search (Yahoo's sector lookup is
# blocked from cloud hosts, so it can't be relied on in production)
SECTORS: Dict[str, str] = {
    "RELIANCE": "Energy",
    "TCS": "Information Technology", "INFY": "Information Technology", "WIPRO": "Information Technology",
    "HDFCBANK": "Financial Services", "ICICIBANK": "Financial Services", "SBIN": "Financial Services",
    "KOTAKBANK": "Financial Services", "AXISBANK": "Financial Services", "BAJFINANCE": "Financial Services",
    "HINDUNILVR": "Consumer Goods", "ITC": "Consumer Goods", "NESTLEIND": "Consumer Goods",
    "ASIANPAINT": "Consumer Goods", "TITAN": "Consumer Goods",
    "BHARTIARTL": "Telecom",
    "LT": "Infrastructure",
    "MARUTI": "Automobile", "TMPV": "Automobile", "TMCV": "Automobile",
    "SUNPHARMA": "Healthcare",
}


def sector_of(symbol: str) -> str:
    return SECTORS.get(symbol.split(".")[0].upper(), "Other")


@dataclass
class Holding:
    symbol: str
    quantity: float
    value: float   # current value in INR
    cost: float    # total cost in INR


def _pct(x: float) -> float:
    return round(x * 100, 2)


def _period_return(values: np.ndarray, back: int) -> Optional[float]:
    """Return over the last `back` trading days, or None without enough data."""
    if len(values) <= back:
        return None
    return _pct(values[-1] / values[-1 - back] - 1)


def compute_analytics(
    holdings: List[Holding],
    closes: Dict[str, Dict[str, float]],
    benchmark: Optional[Dict[str, float]] = None,
) -> dict:
    """
    holdings: one entry per symbol (already aggregated across portfolios)
    closes:   symbol -> {"YYYY-MM-DD": close} for (some of) those symbols
    benchmark: NIFTY 50 closes in the same shape, for beta
    """
    total_value = sum(h.value for h in holdings)
    total_cost = sum(h.cost for h in holdings)

    # ---- allocation (always available) ----
    sector_values: Dict[str, float] = {}
    for h in holdings:
        sector_values[sector_of(h.symbol)] = sector_values.get(sector_of(h.symbol), 0.0) + h.value
    sectors = sorted(
        (
            {"name": name, "value": round(v, 2), "percentage": round(v / total_value * 100, 2) if total_value else 0.0}
            for name, v in sector_values.items()
        ),
        key=lambda s: s["value"],
        reverse=True,
    )
    largest = max(holdings, key=lambda h: h.value, default=None)

    result = {
        "total_value": round(total_value, 2),
        "total_cost": round(total_cost, 2),
        "total_return": _pct(total_value / total_cost - 1) if total_cost > 0 else None,
        "holdings_count": len(holdings),
        "sectors": sectors,
        "largest_holding": (
            {"symbol": largest.symbol, "percentage": round(largest.value / total_value * 100, 2)}
            if largest and total_value else None
        ),
        "returns": None,
        "risk": None,
        "history_days": 0,
    }

    # ---- value history of current holdings ----
    priced = [h for h in holdings if closes.get(h.symbol)]
    if priced:
        dates = sorted(set.intersection(*(set(closes[h.symbol]) for h in priced)))
        if len(dates) > MIN_HISTORY_DAYS:
            values = np.array([sum(h.quantity * closes[h.symbol][d] for h in priced) for d in dates])
            daily = values[1:] / values[:-1] - 1
            years = len(daily) / TRADING_DAYS

            last_year = date.fromisoformat(dates[-1]).year
            before_jan1 = [i for i, d in enumerate(dates) if date.fromisoformat(d).year < last_year]
            ytd_base = before_jan1[-1] if before_jan1 else 0

            annual_return = float((values[-1] / values[0]) ** (1 / years) - 1) if years > 0 else 0.0
            volatility = float(daily.std(ddof=1) * np.sqrt(TRADING_DAYS))
            drawdown = float((values / np.maximum.accumulate(values) - 1).min())
            var95 = float(-np.percentile(daily, 5))

            beta = None
            if benchmark:
                common = [d for d in dates if d in benchmark]
                if len(common) > MIN_HISTORY_DAYS:
                    pv = np.array([sum(h.quantity * closes[h.symbol][d] for h in priced) for d in common])
                    bv = np.array([benchmark[d] for d in common])
                    pr, br = pv[1:] / pv[:-1] - 1, bv[1:] / bv[:-1] - 1
                    if br.var(ddof=1) > 0:
                        beta = round(float(np.cov(pr, br, ddof=1)[0, 1] / br.var(ddof=1)), 2)

            result["history_days"] = len(dates)
            result["returns"] = {
                "daily": _period_return(values, 1),
                "weekly": _period_return(values, 5),
                "monthly": _period_return(values, 21),
                "ytd": _pct(values[-1] / values[ytd_base] - 1),
                "one_year": _pct(values[-1] / values[0] - 1),
                "annualized": _pct(annual_return),
            }
            result["risk"] = {
                "volatility": _pct(volatility),
                "sharpe_ratio": round((annual_return - RISK_FREE_RATE) / volatility, 2) if volatility > 0 else None,
                "beta": beta,
                "max_drawdown": _pct(drawdown),
                "value_at_risk": _pct(var95),
                "value_at_risk_amount": round(var95 * total_value, 0),
            }

    result["checks"] = health_checks(result)
    return result


def health_checks(a: dict) -> List[dict]:
    """Rule-based checks on diversification, concentration and risk."""
    checks = []
    n_sectors = len([s for s in a["sectors"] if s["name"] != "Other"]) or len(a["sectors"])
    checks.append({
        "title": "Diversification",
        "status": "good" if a["holdings_count"] >= 5 and n_sectors >= 3 else "warning",
        "message": f"{a['holdings_count']} holdings across {n_sectors} sector{'s' if n_sectors != 1 else ''}",
    })

    big = a["largest_holding"]
    if big:
        ok = big["percentage"] <= CONCENTRATION_LIMIT
        checks.append({
            "title": "Single-stock concentration",
            "status": "good" if ok else "warning",
            "message": f"Largest holding {big['symbol'].split('.')[0]} is {big['percentage']:.1f}%"
                       + ("" if ok else f" (above {CONCENTRATION_LIMIT:.0f}%)"),
        })

    if a["sectors"]:
        top = a["sectors"][0]
        ok = top["percentage"] <= SECTOR_LIMIT
        checks.append({
            "title": "Sector concentration",
            "status": "good" if ok else "warning",
            "message": f"{top['name']} is {top['percentage']:.1f}% of holdings"
                       + ("" if ok else f" (above {SECTOR_LIMIT:.0f}%)"),
        })

    risk = a["risk"]
    if risk:
        vol = risk["volatility"]
        level = "low" if vol < 15 else "moderate" if vol <= 25 else "high"
        checks.append({
            "title": "Risk level",
            "status": "warning" if level == "high" else "good",
            "message": f"Annual volatility {vol:.1f}% ({level})",
        })
    return checks
