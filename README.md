# `pv-bess-dg-mcp`

[![CI](https://github.com/changrui9-png/pv-bess-dg-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/changrui9-png/pv-bess-dg-mcp/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/pv-bess-dg-mcp.svg)](https://pypi.org/project/pv-bess-dg-mcp/)
[![PyPI downloads](https://img.shields.io/pypi/dm/pv-bess-dg-mcp.svg)](https://pypi.org/project/pv-bess-dg-mcp/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![MCP Server](https://img.shields.io/badge/MCP-Model%20Context%20Protocol-purple.svg)](https://modelcontextprotocol.io/)

An open-source Python library, CLI, and **Model Context Protocol (MCP) Server** for **8,760-hour chronological simulation, capacity sizing optimization, and LCOE techno-economic analysis** of off-grid **Solar PV + BESS + Diesel Generator (PV-BESS-DG)** hybrid microgrids.

---

## Features

- **8,760-Hour Chronological Dispatch Engine**: Priority dispatch (PV → BESS charge/discharge → Diesel Generator) supporting both **Load Following (LF)** and **Cycle Charging (CC)** strategies with BESS SoC bounds, C-rate limits, round-trip efficiency, and DG minimum load ratio constraints.
- **Willans Linear Fuel Model**: Accurate part-load diesel fuel consumption, annual fuel savings, and $\text{CO}_2$ emissions reduction against a diesel-only baseline.
- **Techno-Economic & LCOE Modeling**: Discounted Net Present Cost (NPC), mid-life BESS augmentation/replacement NPV, simple payback period, and Levelized Cost of Energy (LCOE).
- **Capacity Sizing Optimizer**: Grid search over PV ($\text{kWp}$) and BESS ($\text{kWh}$) capacities to minimize LCOE.
- **Parallel Multi-Genset Staging**: Evaluates multi-unit identical genset staging vs. a single oversized generator under partial-load operation.
- **EU JRC PVGIS Connector & CSV Loader**: Zero-API-key hourly PV yield retrieval via PVGIS v5.2 `seriescalc` plus local 8,760-row CSV load profile parsing.
- **Battery Degradation Modeling**: Optional LFP cycle-based (per-EFC) and calendar capacity fade curves feeding long-horizon LCOE/NPV accuracy.
- **Exportable Feasibility Brief**: One-call structured Markdown/JSON engineering brief with diesel-only vs. hybrid comparison tables for proposals.
- **FastMCP Server**: Exposes 6 ready-to-use MCP tools for Claude Desktop, Cursor, and other MCP-compatible AI clients.

---

## Installation

### From PyPI (or `uvx`)

```bash
pip install pv-bess-dg-mcp
```

Or run directly with `uvx` without pre-installing:

```bash
uvx pv-bess-dg-mcp serve
```

### Local Development

```bash
git clone https://github.com/changrui9-png/pv-bess-dg-mcp.git
cd pv-bess-dg-mcp
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

---

## MCP Client Configuration (Claude Desktop / Cursor)

Add the following entry to your `claude_desktop_config.json` or Cursor `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "pv-bess-dg-mcp": {
      "command": "uvx",
      "args": ["pv-bess-dg-mcp", "serve"]
    }
  }
}
```

### Exposed MCP Tools

1. `simulate_microgrid` — Run an 8,760-hour PV-BESS-DG chronological simulation and techno-economic analysis.
2. `optimize_microgrid_sizing` — Search PV and BESS capacities to minimize LCOE against a DG-only baseline.
3. `compare_dispatch_strategies` — Compare `load_following` vs. `cycle_charging` on LCOE, fuel consumption, and DG load factor.
4. `estimate_site_solar_yield` — Fetch 8,760-hour site-specific solar PV output from EU JRC PVGIS (no API key required).
5. `evaluate_parallel_genset_staging` — Quantify diesel fuel and cost savings from staging multiple smaller parallel gensets vs. one large genset.
6. `generate_feasibility_brief` — Export a structured Markdown or JSON engineering feasibility brief with a diesel-only vs. hybrid comparison table (capacity, fuel savings, CO2 reduction, LCOE, payback, NPV).

---

## CLI Usage

Start the stdio MCP server:

```bash
pv-bess-dg-mcp serve
```

Run a single 8,760-hour microgrid simulation (outputs JSON):

```bash
pv-bess-dg-mcp simulate \
  --pv-kwp 600 \
  --bess-kwh 1200 \
  --dg-kw 500 \
  --load-kw 250 \
  --diesel-price 0.90 \
  --psh 6.0
```

Run capacity sizing optimization:

```bash
pv-bess-dg-mcp optimize \
  --load-kw 250 \
  --dg-kw 500 \
  --diesel-price 0.90 \
  --psh 6.0
```

---

## Physical & Economic Models

### 1. Willans Linear Diesel Fuel Consumption

When a diesel generator of rated capacity $P_{\text{rated}}$ (kW) is online delivering $P_{\text{out}} > 0$ (kW), hourly fuel consumption (L/h) follows the Willans line approximation:

$$\text{Fuel}(P_{\text{out}}) = a \cdot P_{\text{rated}} + b \cdot P_{\text{out}}$$

where default parameters are $a = 0.08145\ \text{L/(h}\cdot\text{kW}_{\text{rated}})$ (no-load intercept) and $b = 0.246\ \text{L/kWh}$ (marginal fuel slope). When $P_{\text{out}} = 0$, $\text{Fuel} = 0$.

### 2. Discounted Net Present Cost (NPC) & LCOE

Given discount rate $r$ and project lifetime $N$ years, the present value factor is:

$$\text{PVF}(r, N) = \begin{cases} N & \text{if } r = 0 \\ \dfrac{1 - (1 + r)^{-N}}{r} & \text{if } r > 0 \end{cases}$$

Total Net Present Cost incorporates initial CAPEX, discounted annual O&M and fuel OPEX, and mid-life BESS replacement(s) at replacement year(s) $y \in \{Y_{\text{rep}}, 2Y_{\text{rep}}, \dots < N\}$:

$$\text{NPC} = \text{CAPEX}_{\text{total}} + \text{OPEX}_{\text{annual}} \cdot \text{PVF}(r, N) + \sum_{y} \frac{f_{\text{rep}} \cdot \text{CAPEX}_{\text{BESS}}}{(1 + r)^y}$$

The Levelized Cost of Energy (LCOE, USD/kWh) is:

$$\text{LCOE} = \frac{\text{NPC}}{E_{\text{served,annual}} \cdot \text{PVF}(r, N)}$$

---

## Benchmarks & Validation

See [docs/benchmarks.md](docs/benchmarks.md) for detailed validation cases across `industrial_camp`, `telecom_base`, and `commercial_facility` archetypes showing fuel burn, CO2 emission reduction, and LCOE benchmarks compared against diesel-only baselines.

---

## License

MIT License © 2026 [changrui9-png](https://github.com/changrui9-png)
