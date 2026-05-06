from __future__ import annotations

from dataclasses import dataclass

from pydantic_ai import Agent, RunContext

from beast_harness.models import DraftSignal, FinalSignalDecision, SkepticResult


@dataclass
class HarnessDeps:
    combined_chapters: str
    chapters_by_key: dict[str, str]
    max_risk_pct: float


def _consult_impl(ctx: RunContext[HarnessDeps], query: str) -> str:
    q = [t for t in query.lower().split() if len(t) > 2]
    if not q:
        return ctx.deps.combined_chapters[:4000]
    paras = [p.strip() for p in ctx.deps.combined_chapters.split("\n\n") if p.strip()]
    hits: list[str] = []
    for p in paras:
        pl = p.lower()
        if any(t in pl for t in q):
            hits.append(p)
    if not hits:
        return "No direct passage matched the query; rely on the provided Beast Mind chapters in the user message."
    return "\n\n".join(hits[:12])[:8000]


def _verify_risk_impl(ctx: RunContext[HarnessDeps], entry: float, stop_loss: float) -> str:
    if entry is None or entry == 0:  # type: ignore[truthy-function]
        return "REJECTED: invalid entry price"
    risk_pct = abs(entry - stop_loss) / abs(entry)
    if risk_pct <= ctx.deps.max_risk_pct + 1e-9:
        return "APPROVED"
    return f"REJECTED: Risk too high ({risk_pct:.4f} vs max {ctx.deps.max_risk_pct:.4f})"


def build_draft_agent(model_spec: str) -> Agent[HarnessDeps, DraftSignal]:
    agent = Agent(
        model_spec,
        deps_type=HarnessDeps,
        output_type=DraftSignal,
        system_prompt=(
            "You are the TRADING BEAST. You think slowly and carefully.\n"
            "Your trading mind is defined entirely by the BeastMind rules provided.\n"
            "You have NO opinions of your own. You ONLY trade high-confluence setups.\n"
            "You MUST call consult_beast_mind before proposing any trade.\n"
            "You MUST call verify_risk_limits before finalizing any BUY/SELL.\n"
            "If rules imply NO setup, respond with direction NO_TRADE."
        ),
        retries=2,
        output_retries=4,
        end_strategy="early",
    )

    @agent.tool
    def consult_beast_mind(ctx: RunContext[HarnessDeps], query: str) -> str:
        return _consult_impl(ctx, query)

    @agent.tool
    def verify_risk_limits(ctx: RunContext[HarnessDeps], entry: float, stop_loss: float) -> str:
        return _verify_risk_impl(ctx, entry, stop_loss)

    return agent


def build_skeptic_agent(model_spec: str) -> Agent[HarnessDeps, SkepticResult]:
    return Agent(
        model_spec,
        deps_type=HarnessDeps,
        output_type=SkepticResult,
        system_prompt=(
            "You are Devil's Advocate. Search the Beast Mind 'Red flags' sections.\n"
            "Identify traps and faults with the drafted trade argument.\n"
            "You must set avoid_chapter_red_flag_triggered=true if ANY AVOID red flag applies "
            "(low liquidity/chop/news/etc.)."
        ),
        retries=2,
        output_retries=4,
        end_strategy="early",
    )


def build_final_agent(model_spec: str) -> Agent[HarnessDeps, FinalSignalDecision]:
    return Agent(
        model_spec,
        deps_type=HarnessDeps,
        output_type=FinalSignalDecision,
        system_prompt=(
            "You adjudicate draft vs skeptic rebuttal using Beast Mind retrieved rules only.\n"
            "If red flags materially invalidate setup: direction NO_TRADE and final_verdict BLOCKED.\n"
            "If setup survives scrutiny: finalize directional trade with coherent prices and final_verdict APPROVED."
        ),
        retries=2,
        output_retries=4,
        end_strategy="early",
    )
