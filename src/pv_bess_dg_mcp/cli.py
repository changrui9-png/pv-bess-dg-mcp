"""Command-line interface for pv-bess-dg-mcp (serve, simulate, optimize)."""

from __future__ import annotations

import argparse
import json
import sys

from pv_bess_dg_mcp import __version__
from pv_bess_dg_mcp.engine import optimize_microgrid_sizing, simulate_microgrid
from pv_bess_dg_mcp.models import DispatchStrategy, LoadArchetype, MicrogridInput
from pv_bess_dg_mcp.server import mcp


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pv-bess-dg-mcp",
        description="Off-grid PV-BESS-DG 8,760h microgrid simulator, optimizer, and MCP server.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # serve subcommand
    subparsers.add_parser(
        "serve",
        help="Start the FastMCP server over stdio.",
    )

    # simulate subcommand
    sim_parser = subparsers.add_parser(
        "simulate",
        help="Run an 8,760-hour microgrid simulation and print JSON results.",
    )
    sim_parser.add_argument("--pv-kwp", type=float, required=True, help="Solar PV capacity (kWp).")
    sim_parser.add_argument("--bess-kwh", type=float, required=True, help="BESS capacity (kWh).")
    sim_parser.add_argument("--dg-kw", type=float, required=True, help="Diesel rated power (kW).")
    sim_parser.add_argument("--load-kw", type=float, required=True, help="Average load (kW).")
    sim_parser.add_argument(
        "--diesel-price",
        type=float,
        default=0.90,
        help="Diesel fuel price (USD/L). Default: 0.90",
    )
    sim_parser.add_argument(
        "--psh",
        type=float,
        default=5.5,
        help="Daily Peak Sun Hours (kWh/m2/day). Default: 5.5",
    )
    sim_parser.add_argument(
        "--pr",
        type=float,
        default=0.80,
        help="PV performance ratio (0-1]. Default: 0.80",
    )
    sim_parser.add_argument(
        "--archetype",
        type=str,
        default=LoadArchetype.industrial_camp.value,
        choices=[a.value for a in LoadArchetype],
        help="Load profile archetype.",
    )
    sim_parser.add_argument(
        "--strategy",
        type=str,
        default=DispatchStrategy.load_following.value,
        choices=[s.value for s in DispatchStrategy],
        help="Dispatch strategy.",
    )

    # optimize subcommand
    opt_parser = subparsers.add_parser(
        "optimize",
        help="Optimize PV and BESS sizing for minimum LCOE and print JSON results.",
    )
    opt_parser.add_argument("--dg-kw", type=float, required=True, help="Diesel rated power (kW).")
    opt_parser.add_argument("--load-kw", type=float, required=True, help="Average load (kW).")
    opt_parser.add_argument(
        "--diesel-price",
        type=float,
        default=0.90,
        help="Diesel fuel price (USD/L). Default: 0.90",
    )
    opt_parser.add_argument(
        "--psh",
        type=float,
        default=5.5,
        help="Daily Peak Sun Hours (kWh/m2/day). Default: 5.5",
    )
    opt_parser.add_argument(
        "--pr",
        type=float,
        default=0.80,
        help="PV performance ratio (0-1]. Default: 0.80",
    )
    opt_parser.add_argument(
        "--archetype",
        type=str,
        default=LoadArchetype.industrial_camp.value,
        choices=[a.value for a in LoadArchetype],
        help="Load profile archetype.",
    )
    opt_parser.add_argument(
        "--strategy",
        type=str,
        default=DispatchStrategy.load_following.value,
        choices=[s.value for s in DispatchStrategy],
        help="Dispatch strategy.",
    )
    opt_parser.add_argument(
        "--top-n",
        type=int,
        default=5,
        help="Number of top candidates to display. Default: 5",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "serve":
        mcp.run(transport="stdio")
        return 0

    if args.command == "simulate":
        cfg = MicrogridInput(
            pv_kwp=args.pv_kwp,
            bess_kwh=args.bess_kwh,
            dg_rated_kw=args.dg_kw,
            load_avg_kw=args.load_kw,
            diesel_price_usd_per_l=args.diesel_price,
            psh_kwh_m2_day=args.psh,
            pv_performance_ratio=args.pr,
            load_archetype=LoadArchetype(args.archetype),
            dispatch_strategy=DispatchStrategy(args.strategy),
        )
        res = simulate_microgrid(cfg)
        payload = res.model_dump(
            mode="json",
            exclude={"config": {"custom_load_kw", "custom_pv_per_kwp"}},
        )
        print(json.dumps(payload, indent=2))
        return 0

    if args.command == "optimize":
        base_cfg = MicrogridInput(
            pv_kwp=0.0,
            bess_kwh=0.0,
            dg_rated_kw=args.dg_kw,
            load_avg_kw=args.load_kw,
            diesel_price_usd_per_l=args.diesel_price,
            psh_kwh_m2_day=args.psh,
            pv_performance_ratio=args.pr,
            load_archetype=LoadArchetype(args.archetype),
            dispatch_strategy=DispatchStrategy(args.strategy),
        )
        opt = optimize_microgrid_sizing(base_cfg, top_n=args.top_n)
        payload = opt.model_dump(
            mode="json",
            exclude={
                "best": {"config": {"custom_load_kw", "custom_pv_per_kwp"}},
                "baseline_dg_only": {"config": {"custom_load_kw", "custom_pv_per_kwp"}},
            },
        )
        print(json.dumps(payload, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
