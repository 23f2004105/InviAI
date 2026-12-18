"""
Market Data Service - Multi-Provider Integration
Supports: Yahoo Finance (primary) and Mock Data (fallback)
"""

from typing import Optional, Dict, List, Union
from datetime import datetime, timedelta
import logging
import random
import os
import time
import threading

# Optional imports - graceful fallback if not installed
try:
    import yfinance as yf
    import pandas as pd
    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False
    yf = None
    pd = None

# Browser-like HTTP client (installed with yfinance): Yahoo rejects plain requests
try:
    from curl_cffi import requests as yahoo_http
except ImportError:
    yahoo_http = None

logger = logging.getLogger(__name__)

# ========================================
# Mock Data for Indian Stocks (Fallback)
# ========================================

# Fallback prices used only when live providers are unreachable (snapshot of real closes, Nov 2026)
MOCK_INDIAN_STOCKS = {
    "RELIANCE.NS": {"name": "Reliance Industries Limited", "price": 1377.50, "change": 0.14},
    "TCS.NS": {"name": "Tata Consultancy Services", "price": 2376.20, "change": 1.43},
    "HDFCBANK.NS": {"name": "HDFC Bank Limited", "price": 846.00, "change": 2.94},
    "INFY.NS": {"name": "Infosys Limited", "price": 1098.00, "change": 0.56},
    "ICICIBANK.NS": {"name": "ICICI Bank Limited", "price": 1640.00, "change": 1.93},
    "HINDUNILVR.NS": {"name": "Hindustan Unilever", "price": 2052.50, "change": -1.05},
    "SBIN.NS": {"name": "State Bank of India", "price": 1165.10, "change": 0.79},
    "BHARTIARTL.NS": {"name": "Bharti Airtel Limited", "price": 2161.70, "change": 0.83},
    "ITC.NS": {"name": "ITC Limited", "price": 299.10, "change": -0.63},
    "KOTAKBANK.NS": {"name": "Kotak Mahindra Bank", "price": 515.80, "change": 2.54},
    "LT.NS": {"name": "Larsen & Toubro", "price": 4209.10, "change": -0.05},
    "AXISBANK.NS": {"name": "Axis Bank Limited", "price": 1446.00, "change": 4.72},
    "WIPRO.NS": {"name": "Wipro Limited", "price": 185.70, "change": 0.96},
    "ASIANPAINT.NS": {"name": "Asian Paints Limited", "price": 2608.30, "change": 0.51},
    "MARUTI.NS": {"name": "Maruti Suzuki India", "price": 14011.00, "change": 3.11},
    "TMPV.NS": {"name": "Tata Motors Passenger Vehicles Limited", "price": 266.35, "change": 1.08},
    "TMCV.NS": {"name": "Tata Motors Limited", "price": 456.75, "change": 2.5},
    "SUNPHARMA.NS": {"name": "Sun Pharmaceutical", "price": 1884.90, "change": -0.79},
    "TITAN.NS": {"name": "Titan Company Limited", "price": 4620.00, "change": -1.7},
    "BAJFINANCE.NS": {"name": "Bajaj Finance Limited", "price": 1122.00, "change": 2.67},
    "NESTLEIND.NS": {"name": "Nestle India Limited", "price": 1325.00, "change": 1.66},
    "TATASTEEL.NS": {"name": "Tata Steel Limited", "price": 178.00, "change": -1.6},
    "POWERGRID.NS": {"name": "Power Grid Corporation", "price": 269.00, "change": 1.7},
    "NTPC.NS": {"name": "NTPC Limited", "price": 321.50, "change": -1.08},
    "ONGC.NS": {"name": "Oil & Natural Gas Corp", "price": 223.46, "change": -0.47},
    "COALINDIA.NS": {"name": "Coal India Limited", "price": 390.00, "change": -0.38},
}

MOCK_INDICES = {
    "^NSEI": {"name": "NIFTY 50", "price": 25800.60, "change": 1.12},
    "^BSESN": {"name": "SENSEX", "price": 83919.71, "change": 1.08},
    "^CNXIT": {"name": "NIFTY IT", "price": 31322.65, "change": 1.3},
    "^NSEBANK": {"name": "NIFTY Bank", "price": 64635.20, "change": 2.49},
}


class MarketDataService:
    """
    Service for fetching market data
    Priority: Yahoo Finance > Mock Data
    
    READ-ONLY: This service only fetches market data.
    No order placement or trading capabilities.
    """
    
    NSE_SUFFIX = ".NS"
    BSE_SUFFIX = ".BO"
    
    # Seconds a fetched quote is reused before hitting the provider again
    CACHE_TTL = 120
    HISTORY_TTL = 1800  # daily price history changes at most once a day
    SEARCH_TTL = 3600  # listed companies rarely change

    YAHOO_LOOKUP_URL = "https://query1.finance.yahoo.com/v1/finance/lookup"
    
    def __init__(self):
        """Initialize market data service"""
        self._cache: Dict[str, tuple] = {}
        self._cache_lock = threading.Lock()
        self.use_mock = os.getenv("USE_MOCK_DATA", "true").lower() == "true"

        if YFINANCE_AVAILABLE:
            logger.info("📊 Market Data Service initialized with Yahoo Finance (mock fallback)")
        else:
            logger.info("📊 Market Data Service initialized with Mock Data ('yfinance' not installed)")

    @staticmethod
    def format_indian_symbol(symbol: str, exchange: str = "NSE") -> str:
        """Format Indian stock symbol"""
        symbol = symbol.upper().strip()
        if symbol.endswith((".NS", ".BO")):
            return symbol
        if exchange.upper() == "BSE":
            return f"{symbol}{MarketDataService.BSE_SUFFIX}"
        return f"{symbol}{MarketDataService.NSE_SUFFIX}"
    
    def _get_mock_price(self, symbol: str) -> Optional[Dict]:
        """Get mock price data for development/testing"""
        symbol_upper = symbol.upper()
        
        # Check indices first
        if symbol_upper in MOCK_INDICES:
            data = MOCK_INDICES[symbol_upper]
            # Add slight randomness to simulate live data
            variation = random.uniform(-0.5, 0.5)
            price = data["price"] * (1 + variation / 100)
            return {
                "symbol": symbol_upper,
                "current_price": round(price, 2),
                "previous_close": data["price"],
                "change_percent": round(data["change"] + variation, 2),
                "name": data["name"],
                "exchange": "INDEX",
                "is_mock": True
            }
        
        # Check stocks
        if symbol_upper in MOCK_INDIAN_STOCKS:
            data = MOCK_INDIAN_STOCKS[symbol_upper]
            variation = random.uniform(-0.5, 0.5)
            price = data["price"] * (1 + variation / 100)
            prev_close = data["price"]
            change = price - prev_close
            change_pct = (change / prev_close) * 100
            
            return {
                "symbol": symbol_upper,
                "current_price": round(price, 2),
                "open": round(prev_close * (1 + random.uniform(-0.5, 0.5) / 100), 2),
                "high": round(price * (1 + random.uniform(0, 1) / 100), 2),
                "low": round(price * (1 - random.uniform(0, 1) / 100), 2),
                "previous_close": prev_close,
                "change": round(change, 2),
                "change_percent": round(change_pct, 2),
                "volume": random.randint(1000000, 50000000),
                "name": data["name"],
                "exchange": "NSE" if ".NS" in symbol_upper else "BSE",
                "is_mock": True
            }
        
        return None
    
    def _get_mock_history(self, symbol: str, days: int = 30) -> List[Dict]:
        """Generate mock historical data as list of dicts (no pandas required)"""
        symbol_upper = symbol.upper()
        
        base_price = 1000
        if symbol_upper in MOCK_INDIAN_STOCKS:
            base_price = MOCK_INDIAN_STOCKS[symbol_upper]["price"]
        elif symbol_upper in MOCK_INDICES:
            base_price = MOCK_INDICES[symbol_upper]["price"]
        
        prices = []
        current = base_price * 0.95  # Start 5% lower
        
        for i in range(days):
            change = random.uniform(-2, 2.5) / 100  # Daily change -2% to +2.5%
            current = current * (1 + change)
            high = current * (1 + random.uniform(0, 1) / 100)
            low = current * (1 - random.uniform(0, 1) / 100)
            open_price = current * (1 + random.uniform(-0.5, 0.5) / 100)
            volume = random.randint(1000000, 50000000)
            date = datetime.now() - timedelta(days=days - i - 1)
            prices.append({
                'date': date.isoformat(),
                'open': round(open_price, 2),
                'high': round(high, 2),
                'low': round(low, 2),
                'close': round(current, 2),
                'volume': volume
            })
        
        return prices
    
    def _cached(self, key: str, fetch, ttl: Optional[float] = None):
        """Return a cached result for key, calling fetch() when missing or stale."""
        now = time.time()
        with self._cache_lock:
            hit = self._cache.get(key)
            if hit and now - hit[0] < (ttl or self.CACHE_TTL):
                return hit[1]
        value = fetch()
        if value:
            with self._cache_lock:
                self._cache[key] = (now, value)
        return value
    
    def get_current_price(self, symbol: str) -> Optional[Dict]:
        """Get current price (cached for CACHE_TTL seconds)"""
        return self._cached(f"price:{symbol}", lambda: self._fetch_current_price(symbol))
    
    @staticmethod
    def _yahoo_info(symbol: str) -> Optional[Dict]:
        """
        Fetch Yahoo info with price fields taken from fast_info.
        info['previousClose'] can lag a session for indices (wrong day change),
        while fast_info matches the daily price history.
        """
        ticker = yf.Ticker(symbol)
        info: Dict = {}
        try:
            info = dict(ticker.info or {})
        except Exception as e:
            # quoteSummary is often blocked from cloud hosts (Render); the
            # chart-based fast_info below still works, so carry on with it.
            logger.info(f"Yahoo info unavailable for {symbol}, using price data only: {e}")
        try:
            fi = ticker.fast_info
            last, prev = fi["lastPrice"], fi["previousClose"]
            if last:
                info["currentPrice"] = info["regularMarketPrice"] = round(float(last), 2)
            if prev:
                info["previousClose"] = info["regularMarketPreviousClose"] = round(float(prev), 2)
            for src, dst in (("open", "open"), ("dayHigh", "dayHigh"), ("dayLow", "dayLow")):
                if fi[src]:
                    info[dst] = round(float(fi[src]), 2)
            for src, dst in (("lastVolume", "volume"), ("currency", "currency"), ("exchange", "exchange")):
                try:
                    if not info.get(dst) and fi[src]:
                        info[dst] = fi[src]
                except Exception:
                    pass
        except Exception as e:
            logger.debug(f"fast_info unavailable for {symbol}: {e}")
        return info

    def _fetch_current_price(self, symbol: str) -> Optional[Dict]:
        """Get current price - tries Yahoo (if available), then Mock"""
        
        # Try Yahoo Finance only if available
        if YFINANCE_AVAILABLE and yf:
            try:
                info = self._yahoo_info(symbol)
                current_price = info.get('currentPrice') or info.get('regularMarketPrice')
                
                if current_price:
                    return {
                        "symbol": symbol,
                        "current_price": current_price,
                        "open": info.get('open'),
                        "high": info.get('dayHigh'),
                        "low": info.get('dayLow'),
                        "previous_close": info.get('previousClose'),
                        "volume": info.get('volume'),
                        "market_cap": info.get('marketCap'),
                        "currency": info.get('currency', 'INR'),
                        "exchange": info.get('exchange'),
                        "is_mock": False
                    }
            except Exception as e:
                logger.warning(f"Yahoo Finance failed for {symbol}: {e}")
        
        # Fallback to mock data
        return self._get_mock_price(symbol)
    
    def get_stock_info(self, symbol: str) -> Optional[Dict]:
        """Get stock info (cached for CACHE_TTL seconds)"""
        return self._cached(f"info:{symbol}", lambda: self._fetch_stock_info(symbol))
    
    def _fetch_stock_info(self, symbol: str) -> Optional[Dict]:
        """Get stock info with fallback to mock"""
        
        # Try Yahoo Finance only if available
        if YFINANCE_AVAILABLE and yf:
            try:
                info = self._yahoo_info(symbol)
                
                if info and (info.get('regularMarketPrice') or info.get('currentPrice')):
                    return info
            except Exception as e:
                logger.warning(f"Yahoo Finance info failed for {symbol}: {e}")
        
        # Fallback to mock
        mock = self._get_mock_price(symbol)
        if mock:
            return {
                "symbol": symbol,
                "longName": mock.get("name", symbol),
                "shortName": mock.get("name", symbol),
                "regularMarketPrice": mock["current_price"],
                "currentPrice": mock["current_price"],
                "previousClose": mock.get("previous_close"),
                "regularMarketPreviousClose": mock.get("previous_close"),
                "open": mock.get("open"),
                "dayHigh": mock.get("high"),
                "dayLow": mock.get("low"),
                "volume": mock.get("volume"),
                "exchange": mock.get("exchange", "NSE"),
                "is_mock": True
            }
        
        return None
    
    def _fetch_yahoo_history(self, symbol: str, period: str, interval: str) -> Optional[List[Dict]]:
        if not (YFINANCE_AVAILABLE and yf and pd):
            return None
        try:
            df = yf.Ticker(symbol).history(period=period, interval=interval)
            if not df.empty:
                return df.reset_index().to_dict('records')
        except Exception as e:
            logger.warning(f"Yahoo Finance history failed for {symbol}: {e}")
        return None

    def get_stock_history(self, symbol: str, period: str = "1mo", interval: str = "1d") -> List[Dict]:
        """
        Get historical data with fallback to mock. Returns list of dicts.
        Real Yahoo results are cached (daily bars for HISTORY_TTL, intraday for CACHE_TTL);
        mock fallbacks are never cached, so Yahoo is retried on the next call.
        """
        ttl = self.HISTORY_TTL if interval in ("1d", "1wk", "1mo") else self.CACHE_TTL
        history = self._cached(
            f"history:{symbol}:{period}:{interval}",
            lambda: self._fetch_yahoo_history(symbol, period, interval),
            ttl,
        )
        if history:
            return history

        # Fallback to mock
        days_map = {"1d": 1, "5d": 5, "1mo": 30, "3mo": 90, "6mo": 180, "1y": 365}
        days = days_map.get(period, 30)
        return self._get_mock_history(symbol, days)
    
    def _fetch_symbol_search(self, query: str) -> List[Dict]:
        if yahoo_http is None:
            return []
        try:
            response = yahoo_http.get(
                self.YAHOO_LOOKUP_URL,
                # region=IN ranks Indian listings first; without it a word like
                # "bank" returns only US companies
                params={"query": query, "type": "equity", "start": 0, "count": 50,
                        "region": "IN", "lang": "en-IN", "formatted": "false"},
                impersonate="chrome",
                timeout=8,
            )
            response.raise_for_status()
            result = response.json()["finance"]["result"]
            documents = result[0]["documents"] if result else []
        except Exception as e:
            logger.warning(f"Yahoo symbol search failed for {query!r}: {e}")
            return []

        exchanges = {self.NSE_SUFFIX: "NSE", self.BSE_SUFFIX: "BSE"}
        return [
            {"symbol": d["symbol"], "name": d.get("shortName") or d["symbol"],
             "exchange": exchanges[d["symbol"][-3:]], "type": "stock"}
            for d in documents
            if d.get("symbol", "")[-3:] in exchanges
        ]

    def search_symbols(self, query: str) -> List[Dict]:
        """
        NSE/BSE stocks matching a company name or symbol, best match first.
        Returns [] when Yahoo is unreachable (and tries again on the next call).
        """
        query = query.strip().upper()
        return self._cached(f"search:{query}", lambda: self._fetch_symbol_search(query), self.SEARCH_TTL)

    def get_multiple_prices(self, symbols: List[str]) -> Dict[str, Dict]:
        """Get prices for multiple symbols"""
        results = {}
        for symbol in symbols:
            price_data = self.get_current_price(symbol)
            if price_data:
                results[symbol] = price_data
        return results


# Singleton instance
market_data_service = MarketDataService()


# Convenience functions
def get_indian_stock_price(symbol: str, exchange: str = "NSE") -> Optional[Dict]:
    formatted_symbol = MarketDataService.format_indian_symbol(symbol, exchange)
    return market_data_service.get_current_price(formatted_symbol)


def get_nifty_50() -> Optional[Dict]:
    return market_data_service.get_current_price("^NSEI")


def get_sensex() -> Optional[Dict]:
    return market_data_service.get_current_price("^BSESN")


POPULAR_INDIAN_STOCKS = {k: v["name"] for k, v in MOCK_INDIAN_STOCKS.items()}

INDIAN_INDICES = {
    "^NSEI": "Nifty 50",
    "^BSESN": "BSE Sensex",
    "^NSEBANK": "Nifty Bank",
}
