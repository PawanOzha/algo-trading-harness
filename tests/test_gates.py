import unittest
from datetime import datetime, timezone

from beast_harness.gates import gate2_confluence
from beast_harness.models import MarketData, TradeSignal


class Gate2Tests(unittest.TestCase):
    def test_no_trade_always_passes(self) -> None:
        m = MarketData(
            symbol="EURUSD",
            price=1.1,
            volume=160_000,
            rsi_14=55,
            atr_14=0.001,
            adx=30,
            ema_200=1.0,
            session="london",
            timestamp=datetime.now(timezone.utc),
            volume_avg_20=150_000,
            atr_avg_20=0.001,
        )
        s = TradeSignal(direction="NO_TRADE")
        score, ok = gate2_confluence(s, m, min_score=4)
        self.assertEqual(score, 0)
        self.assertTrue(ok)

    def test_buy_strong_confluence(self) -> None:
        m = MarketData(
            symbol="EURUSD",
            price=1.2,
            volume=160_000,
            rsi_14=65,
            atr_14=0.001,
            adx=30,
            ema_200=1.1,
            session="london",
            timestamp=datetime.now(timezone.utc),
            volume_avg_20=150_000,
            atr_avg_20=0.001,
        )
        s = TradeSignal(direction="BUY")
        score, ok = gate2_confluence(s, m, min_score=4)
        self.assertGreaterEqual(score, 4)
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
