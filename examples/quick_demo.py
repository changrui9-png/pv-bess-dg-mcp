"""Runnable quick demo: two off-grid microgrid case studies.

Runs the 8,760-hour chronological engine on a 250 kW industrial camp and a
100 kW telecom base station, then prints a Markdown feasibility brief for each
using the same ``generate_feasibility_brief`` logic exposed by the MCP server.

Run with::

    python examples/quick_demo.py
"""

from __future__ import annotations

from pv_bess_dg_mcp.brief import generate_feasibility_brief
from pv_bess_dg_mcp.engine import simulate_microgrid
from pv_bess_dg_mcp.models import LoadArchetype, MicrogridInput

# Shared resource / economic assumptions (match docs/benchmarks.md).
COMMON = {
    "psh_kwh_m2_day": 6.0,
    "diesel_price_usd_per_l": 0.90,
    "pv_performance_ratio": 0.80,
}

CASES: list[tuple[str, MicrogridInput]] = [
    (
        "Case A - 250 kW Industrial Remote Camp",
        MicrogridInput(
            pv_kwp=600.0,
            bess_kwh=1200.0,
            dg_rated_kw=500.0,
            load_avg_kw=250.0,
            load_archetype=LoadArchetype.industrial_camp,
            **COMMON,
        ),
    ),
    (
        "Case B - 100 kW Off-grid Telecom Base Station",
        MicrogridInput(
            pv_kwp=250.0,
            bess_kwh=500.0,
            dg_rated_kw=200.0,
            load_avg_kw=100.0,
            load_archetype=LoadArchetype.telecom_base,
            **COMMON,
        ),
    ),
]


def main() -> None:
    for title, config in CASES:
        result = simulate_microgrid(config)
        brief = generate_feasibility_brief(result, output_format="markdown", title=title)
        print(brief)
        print("\n" + "=" * 72 + "\n")


if __name__ == "__main__":
    main()
