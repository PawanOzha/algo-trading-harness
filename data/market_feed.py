from __future__ import annotations

import random
from datetime import datetime, timezone
import numpy as np
import pandas as pd

from beast_harness.indicators import adx_wilder, atr_wilder, ema as ema_line, rsi_wilder
from beast_harness.models import MarketData
from beast_harness.streams import utc_session


def _dataframe_from_rates(
    *,
    symbol: str,
    closes: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    volumes: np.ndarray,
    ts: datetime,
) -> MarketData:
    df = pd.DataFrame({"open": closes, "high": highs, "low": lows, "close": closes, "volume": volumes})
    close = df["close"]
    rsi = float(rsi_wilder(close, 14).iloc[-1])
    atr_s = atr_wilder(df, 14)
    adx_s = adx_wilder(df, 14)
    ema200 = ema_line(close, 200)
    atr = float(atr_s.iloc[-1])
    adx_val = float(adx_s.iloc[-1])
    ema_200 = float(ema200.iloc[-1])
    price = float(close.iloc[-1])
    vol = float(df["volume"].iloc[-1])
    vol_avg = float(df["volume"].tail(20).mean()) if len(df) >= 20 else vol
    atr_avg = float(atr_s.tail(20).mean()) if len(df) >= 20 else atr

    return MarketData(
        symbol=symbol,
        price=price,
        volume=vol,
        rsi_14=rsi,
        atr_14=atr,
        adx=adx_val,
        ema_200=ema_200,
        session=utc_session(ts),
        timestamp=ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc),
        volume_avg_20=vol_avg,
        atr_avg_20=atr_avg,
    )


class MockMarketFeed:
    def __init__(self, symbol: str, seed: int | None = None) -> None:
        self.symbol = symbol
        self.rng = random.Random(seed)

    def snapshot(self) -> MarketData:
        points = 320
        drift = self.rng.uniform(-0.0002, 0.0002)
        noise = np.array([self.rng.gauss(0, 0.0005) for _ in range(points)])
        walk = np.cumsum(noise) + drift * np.arange(points)
        base = 1.0800 + self.rng.uniform(-0.01, 0.01)
        closes = base + walk

        highs = closes + np.abs(np.array([self.rng.uniform(0.0001, 0.002) for _ in range(points)]))
        lows = closes - np.abs(np.array([self.rng.uniform(0.0001, 0.002) for _ in range(points)]))
        volumes = np.array([self.rng.randint(50_000, 200_000) for _ in range(points)])

        ts = datetime.now(timezone.utc)
        return _dataframe_from_rates(
            symbol=self.symbol,
            closes=closes,
            highs=highs,
            lows=lows,
            volumes=volumes,
            ts=ts,
        )


class MT5MarketFeed:
    def __init__(
        self,
        *,
        symbol: str,
        timeframe: str,
        bars: int,
        terminal_path: str = "",
        login: str = "",
        password: str = "",
        server: str = "",
    ) -> None:
        self.symbol = symbol
        self.timeframe = timeframe
        self.bars = max(bars, 260)
        self.terminal_path = terminal_path
        self.login = login
        self.password = password
        self.server = server

    def snapshot(self) -> MarketData:
        try:
            import MetaTrader5 as mt5  # type: ignore
        except Exception as e:  # noqa: BLE001
            raise ImportError(
                "MetaTrader5 native module is unavailable (Python version / platform). "
                "Use Python 3.11–3.12 on Windows and `pip install MetaTrader5`, "
                "or set MARKET_DATA_SOURCE=mock."
            ) from e

        kwargs = {}
        if self.terminal_path:
            kwargs["path"] = self.terminal_path
        if not mt5.initialize(**kwargs):
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")

        try:
            if self.login and self.password and self.server:
                li = int(self.login) if str(self.login).isdigit() else 0
                if not mt5.login(li, password=self.password, server=self.server):
                    raise RuntimeError(f"MT5 login failed: {mt5.last_error()}")

            tf_attr = f"TIMEFRAME_{self.timeframe.upper()}"
            tf = getattr(mt5, tf_attr, None)
            if tf is None:
                raise ValueError(f"Unknown MT5 timeframe {self.timeframe}")

            rates = mt5.copy_rates_from_pos(self.symbol, tf, 0, self.bars)
            if rates is None or len(rates) == 0:
                raise RuntimeError(f"No MT5 rates for {self.symbol}: {mt5.last_error()}")

            df = pd.DataFrame(rates)
            df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
            closes = df["close"].to_numpy()
            highs = df["high"].to_numpy()
            lows = df["low"].to_numpy()
            volumes = df["tick_volume"].to_numpy() if "tick_volume" in df.columns else df["real_volume"].to_numpy()
            ts = df["time"].iloc[-1].to_pydatetime()
            return _dataframe_from_rates(
                symbol=self.symbol,
                closes=closes,
                highs=highs,
                lows=lows,
                volumes=volumes,
                ts=ts,
            )
        finally:
            mt5.shutdown()


def build_market_feed(settings) -> MockMarketFeed | MT5MarketFeed:
    if settings.market_data_source == "mock":
        return MockMarketFeed(settings.trading_symbol)
    return MT5MarketFeed(
        symbol=settings.trading_symbol,
        timeframe=settings.mt5_timeframe,
        bars=settings.mt5_bars,
        terminal_path=settings.mt5_terminal_path,
        login=settings.mt5_login,
        password=settings.mt5_password,
        server=settings.mt5_server,
    )
