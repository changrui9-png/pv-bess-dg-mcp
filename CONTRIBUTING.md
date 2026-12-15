# Contributing to `pv-bess-dg-mcp`

Thank you for considering contributing to `pv-bess-dg-mcp`!

## Development Setup

```bash
git clone https://github.com/changrui9-png/pv-bess-dg-mcp.git
cd pv-bess-dg-mcp
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Quality Checks

Before opening a pull request, please ensure linting and tests pass:

```bash
ruff check src tests
pytest -v --cov=pv_bess_dg_mcp
```

## Pull Request Guidelines

- Keep changes focused and include unit tests for new dispatch logic, connectors, or MCP tools.
- Maintain energy-conservation invariants across all 8,760-hour profiles and dispatch algorithms.
- Use clear commit messages (e.g., `feat:`, `fix:`, `docs:`, `test:`).
