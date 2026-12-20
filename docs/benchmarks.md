# Benchmark Validation & Comparative Results

This document presents validation benchmark comparisons for `pv-bess-dg-mcp` across three distinct load profile archetypes against standard diesel-only baseline models (representative of standard NREL HOMER Pro sample off-grid cases).

All simulations were executed with the chronological 8,760-hour dispatch engine using:
- **Willans Fuel Model**: $a = 0.08145\text{ L/(h}\cdot\text{kW}_{\text{rated}})$, $b = 0.246\text{ L/kWh}$
- **Solar Resource**: Daily PSH = 6.0 kWh/m²/day, Performance Ratio (PR) = 0.80
- **Fuel & Economics**: Diesel price = \$0.90/L, Discount rate = 8%, Project lifetime = 20 years

---

## 1. Case Studies Summary

### Case A: Industrial Remote Camp (250 kW average load)
- **Configuration**: 600 kWp PV, 1,200 kWh BESS, 500 kW Diesel Generator
- **Load Archetype**: `industrial_camp` (24/7 continuous operation with daytime shift peaks)

| Metric | Baseline (DG-Only) | Hybrid (PV-BESS-DG) | Delta / Savings |
| :--- | :--- | :--- | :--- |
| Renewable Fraction | 0.00% | 47.14% | +47.14% |
| DG Operating Hours | 8,760 h | 5,767 h | -2,993 h |
| Annual Diesel Fuel | 895,491.0 L | 519,620.8 L | -375,870.2 L (-42.0%) |
| Annual CO2 Reduction | 0.0 t | 1,007.3 t | 1,007.3 t CO2e |
| LCOE (USD/kWh) | \$0.3910 | \$0.2808 | -\$0.1102 (-28.2%) |
| Total Net Present Cost (NPC) | \$8,406,884.26 | \$6,037,806.70 | -\$2,369,077.56 |
| Simple Payback Period | N/A | 2.37 years | - |

---

### Case B: Off-Grid Telecom Base Station (100 kW average load)
- **Configuration**: 250 kWp PV, 500 kWh BESS, 200 kW Diesel Generator
- **Load Archetype**: `telecom_base` (relatively flat base load with moderate diurnal fluctuations)

| Metric | Baseline (DG-Only) | Hybrid (PV-BESS-DG) | Delta / Savings |
| :--- | :--- | :--- | :--- |
| Renewable Fraction | 0.00% | 48.80% | +48.80% |
| DG Operating Hours | 8,760 h | 5,144 h | -3,616 h |
| Annual Diesel Fuel | 358,196.4 L | 194,129.0 L | -164,067.4 L (-45.8%) |
| Annual CO2 Reduction | 0.0 t | 439.7 t | 439.7 t CO2e |
| LCOE (USD/kWh) | \$0.4150 | \$0.2817 | -\$0.1333 (-32.1%) |
| Total Net Present Cost (NPC) | \$3,569,170.44 | \$2,423,147.68 | -\$1,146,022.76 |
| Simple Payback Period | N/A | 2.12 years | - |

---

### Case C: Commercial / Agricultural Facility (400 kW average load)
- **Configuration**: 1,000 kWp PV, 2,000 kWh BESS, 800 kW Diesel Generator
- **Load Archetype**: `commercial_facility` (strong daytime commercial / cold-storage peak matching solar hours)

| Metric | Baseline (DG-Only) | Hybrid (PV-BESS-DG) | Delta / Savings |
| :--- | :--- | :--- | :--- |
| Renewable Fraction | 0.00% | 48.29% | +48.29% |
| DG Operating Hours | 8,760 h | 6,579 h | -2,181 h |
| Annual Diesel Fuel | 1,473,279.1 L | 874,461.8 L | -598,817.3 L (-40.6%) |
| Annual CO2 Reduction | 0.0 t | 1,604.8 t | 1,604.8 t CO2e |
| LCOE (USD/kWh) | \$0.3954 | \$0.2909 | -\$0.1045 (-26.4%) |
| Total Net Present Cost (NPC) | \$13,602,412.31 | \$10,008,374.89 | -\$3,594,037.42 |
| Simple Payback Period | N/A | 2.54 years | - |

---

## 2. Validation Takeaways

1. **Energy Conservation**: In all cases, 8,760-hour generation matches served load plus BESS charging losses and curtailment with zero unmet load.
2. **Economic Viability**: Across all tested load archetypes, pairing PV and BESS with diesel backup consistently cuts Levelized Cost of Energy (LCOE) by **26% to 32%** and achieves simple payback in **2.1 to 2.6 years**.
3. **Emissions Impact**: Diesel fuel consumption and greenhouse gas emissions decrease by **40% to 46%**, aligning with empirical off-grid microgrid deployments and NREL HOMER Pro reference results.
