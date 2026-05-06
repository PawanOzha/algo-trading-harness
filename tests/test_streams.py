import unittest
from datetime import datetime, timezone

from beast_harness.models import MarketData
from beast_harness.streams import parse_beast_mind_md, stream_b_retrieve


SAMPLE_MD = """# Title

## [RISK_MANAGEMENT] Risk

Body risk

## [AVOID] Avoid

Body avoid
"""


class StreamsTests(unittest.TestCase):
    def test_parse_chapters(self) -> None:
        ch = parse_beast_mind_md(SAMPLE_MD)
        self.assertIn("RISK_MANAGEMENT", ch)
        self.assertIn("AVOID", ch)
        self.assertIn("Body risk", ch["RISK_MANAGEMENT"])

    def test_stream_b_always_risk(self) -> None:
        ch = parse_beast_mind_md(SAMPLE_MD)
        m = MarketData(
            symbol="EURUSD",
            price=1.1,
            volume=120_000,
            rsi_14=55,
            atr_14=0.001,
            adx=10,
            ema_200=1.09,
            session="overlap",
            timestamp=datetime(2026, 1, 15, 14, 32, tzinfo=timezone.utc),
            volume_avg_20=150_000,
            atr_avg_20=0.001,
        )
        match = stream_b_retrieve(m, ch)
        self.assertIn("RISK_MANAGEMENT", match.keys)


if __name__ == "__main__":
    unittest.main()
