from __future__ import annotations

from loguru import logger

from beast_harness.agent import (
    HarnessDeps,
    build_draft_agent,
    build_final_agent,
    build_skeptic_agent,
)
from beast_harness.models import DraftSignal, FinalSignalDecision, SkepticResult, TradeSignal
from beast_harness.streams import StreamMatch


def mock_triple_loop(
    market,
    _chapters: StreamMatch,
    stream_a_snapshot: str,
    max_risk_pct: float,
) -> TradeSignal:
    """Deterministic harness path for CI / no-Ollama runs."""
    low_vol = bool(
        market.volume_avg_20 is not None and market.volume < 0.5 * market.volume_avg_20
    )
    if low_vol:
        skeptic = SkepticResult(
            rebuttal="AVOID: Participation is discouraged in thin/low-quality conditions.",
            avoid_chapter_red_flag_triggered=True,
        )
        return TradeSignal(
            direction="NO_TRADE",
            entry=None,
            stop_loss=None,
            take_profit=None,
            confluence_score=0,
            reasoning="Mock harness: avoided due to liquidity/chop gates.",
            skeptic_rebuttal=skeptic.rebuttal,
            final_verdict="BLOCKED",
        )

    direction = "NO_TRADE"
    entry = float(market.price)
    atr = float(market.atr_14)
    sl = None
    tp = None
    if market.adx > 25 and 40 < market.rsi_14 < 68 and entry > market.ema_200:
        direction = "BUY"
        sl = entry - 2 * atr
        tp = entry + 3 * atr
    elif market.adx > 25 and 32 < market.rsi_14 < 60 and entry < market.ema_200:
        direction = "SELL"
        sl = entry + 2 * atr
        tp = entry - 3 * atr

    if direction == "NO_TRADE":
        return TradeSignal(
            direction="NO_TRADE",
            entry=entry,
            stop_loss=None,
            take_profit=None,
            confluence_score=0,
            reasoning="Mock harness: insufficient confluence for a directional idea.",
            skeptic_rebuttal="No asymmetric edge mocked for this snapshot.",
            final_verdict="BLOCKED",
        )

    risk_ok = abs(entry - sl) / abs(entry) <= max_risk_pct + 1e-9 if sl is not None else False
    if not risk_ok:
        return TradeSignal(
            direction="NO_TRADE",
            entry=entry,
            stop_loss=sl,
            take_profit=tp,
            confluence_score=1,
            reasoning="Mock harness: deterministic risk exceeded max_risk_pct.",
            skeptic_rebuttal="Risk too wide for playbook.",
            final_verdict="BLOCKED",
        )

    draft = DraftSignal(
        direction=direction,
        entry=entry,
        stop_loss=sl,
        take_profit=tp,
        confluence_score=3,
        reasoning="Mock harness heuristic trend continuation.",
    )
    skeptic = SkepticResult(
        rebuttal="Generic trap hunt: RSI extension, pullback risk, liquidity unknown.",
        avoid_chapter_red_flag_triggered=False,
    )

    final = FinalSignalDecision(
        direction=draft.direction,
        entry=draft.entry,
        stop_loss=draft.stop_loss,
        take_profit=draft.take_profit,
        reasoning="Mock harness accepted heuristic after risk check.",
        final_verdict="APPROVED",
    )

    return TradeSignal(
        direction=final.direction,
        entry=final.entry,
        stop_loss=final.stop_loss,
        take_profit=final.take_profit,
        confluence_score=draft.confluence_score,
        reasoning=final.reasoning,
        skeptic_rebuttal=skeptic.rebuttal,
        final_verdict=final.final_verdict,
    )


def llm_triple_loop(
    *,
    model_spec: str,
    deps: HarnessDeps,
    stream_a_snapshot: str,
    chapter_keys: list[str],
) -> TradeSignal:
    draft_agent = build_draft_agent(model_spec)
    skeptic_agent = build_skeptic_agent(model_spec)
    final_agent = build_final_agent(model_spec)

    base_context = (
        f"{stream_a_snapshot}\n\n=== BEAST MIND (STREAM B) ===\n{deps.combined_chapters}\n\n"
        f"=== CHAPTERS_TAGS === {', '.join(chapter_keys)}\n"
    )

    draft_prompt = (
        base_context
        + "Using tools, propose a disciplined trade idea or NO_TRADE with numeric prices if directional."
    )
    draft = draft_agent.run_sync(draft_prompt, deps=deps).output

    skeptic_prompt = (
        base_context
        + "\nDraft signal JSON:\n"
        + draft.model_dump_json()
        + "\n\nYour job: produce SkepticResult with brutal red-flag search."
    )
    skeptic = skeptic_agent.run_sync(skeptic_prompt, deps=deps).output

    if "AVOID" in chapter_keys and skeptic.avoid_chapter_red_flag_triggered:
        return TradeSignal(
            direction="NO_TRADE",
            entry=None,
            stop_loss=None,
            take_profit=None,
            confluence_score=0,
            reasoning="Blocked early: AVOID chapter red flag triggered in skeptic loop.",
            skeptic_rebuttal=skeptic.rebuttal,
            final_verdict="BLOCKED",
        )

    final_prompt = (
        base_context
        + "\nDraft signal JSON:\n"
        + draft.model_dump_json()
        + "\nSkepticResult JSON:\n"
        + skeptic.model_dump_json()
        + "\n\nReturn FinalSignalDecision."
    )
    final = final_agent.run_sync(final_prompt, deps=deps).output

    return TradeSignal(
        direction=final.direction,
        entry=final.entry,
        stop_loss=final.stop_loss,
        take_profit=final.take_profit,
        confluence_score=draft.confluence_score,
        reasoning=final.reasoning,
        skeptic_rebuttal=skeptic.rebuttal,
        final_verdict=final.final_verdict,
    )


def run_triple_check(
    *,
    harness_mode: str,
    model_spec: str,
    max_risk_pct: float,
    combined_chapters: str,
    chapters_by_key: dict[str, str],
    chapter_keys: list[str],
    stream_a_snapshot: str,
    market,
) -> TradeSignal:
    deps = HarnessDeps(
        combined_chapters=combined_chapters,
        chapters_by_key=chapters_by_key,
        max_risk_pct=max_risk_pct,
    )
    chapters_match = StreamMatch(keys=chapter_keys, combined_text=combined_chapters)
    if harness_mode == "mock":
        return mock_triple_loop(market, chapters_match, stream_a_snapshot, max_risk_pct)
    logger.info("LLM triple-check using {}", model_spec)
    try:
        return llm_triple_loop(
            model_spec=model_spec,
            deps=deps,
            stream_a_snapshot=stream_a_snapshot,
            chapter_keys=chapter_keys,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("LLM loop failed (falling back to mock): {}", exc)
        return mock_triple_loop(market, chapters_match, stream_a_snapshot, max_risk_pct)
