"""ATLAS: deterministic same-period scenario comparisons using risk_engine."""
import math
import pandas as pd
from risk_engine import stress

PRESETS = (("Baseline", 0, 0), ("Mild", 10, 2),
           ("Moderate", 20, 5), ("Severe", 35, 10),
           ("Extreme", 50, 20))


def build_scenarios(baseline, decline, compression, variable, incremental_interest=0,
                    coverage_target=None):
    """All dollar values in original USD; incremental interest for the same period.
    Presets use the same selected variable-cost share and interest increment;
    the unshocked baseline has no incremental interest.
    """
    if coverage_target is not None and (not math.isfinite(coverage_target) or coverage_target <= 0):
        raise ValueError("Coverage threshold must be positive and finite.")
    if not math.isfinite(incremental_interest):
        raise ValueError("Incremental interest must be finite.")
    rows = []
    for name, d, m in (*PRESETS, ("Selected stress", decline, compression)):
        increment = 0 if name == "Baseline" else incremental_interest
        values = stress(baseline, d, m, variable, increment)
        rows.append({"Scenario": name, "Revenue decline (%)": d,
                     "Margin compression (pp)": m, "Variable opex (%)": variable,
                     "Incremental interest (USD)": increment if baseline['interest'] is not None else None,
                     **values})
    scenarios = pd.DataFrame(rows).set_index("Scenario")
    declines = sorted(set(range(0, 101, 10)) | {float(decline)})
    compressions = sorted({0, 5, 10, 15, 20, 30, float(compression)})
    matrix = pd.DataFrame(
        [[stress(baseline, d, m, variable, incremental_interest)["Operating income"]
          for d in declines] for m in compressions], index=compressions, columns=declines)
    matrix.index.name = "Gross margin compression (pp)"
    matrix.columns.name = "Revenue decline (%)"
    curve_rows = []
    # Include the selected decline even when not on the regular 1% grid.
    for d in sorted(set(range(101)) | {float(decline)}):
        result = stress(baseline, d, compression, variable, incremental_interest)
        uncompressed = stress(baseline, d, 0, variable, incremental_interest)
        curve_rows.append({"Revenue decline (%)": d,
                           "Operating income": result["Operating income"],
                           "Operating income without margin compression": uncompressed["Operating income"],
                           "Operating break-even": 0.0,
                           "Interest coverage (x)": result["Interest coverage (x)"]})
    curve = pd.DataFrame(curve_rows).set_index("Revenue decline (%)")
    if coverage_target is not None and curve["Interest coverage (x)"].notna().any():
        curve["Coverage threshold (x)"] = coverage_target
    return scenarios, matrix, curve
