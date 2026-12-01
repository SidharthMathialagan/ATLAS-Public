
from pathlib import Path
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ATLAS | Automated Research Report Generator

output_dir = Path("reports")
output_dir.mkdir(exist_ok=True)

# Load results produced by our earlier engines
performance = pd.read_csv(
    "data/market_comparison.csv",
    index_col=0,
    parse_dates=True
)

events = pd.read_csv(
    "data/event_window_results.csv"
)

required = {"NVDA", "QQQ", "SOXX"}

if not required.issubset(performance.columns):
    raise SystemExit("Missing market performance data.")

if performance.empty or events.empty:
    raise SystemExit("Missing analysis results.")

# 1. Generate market performance chart
fig, ax = plt.subplots(figsize=(11, 6))

for ticker in ["NVDA", "QQQ", "SOXX"]:
    ax.plot(
        performance.index,
        performance[ticker],
        label=ticker,
        linewidth=2
    )

event_markers = {
    "2026-11-12": "Leadership",
    "2026-11-18": "Earnings"
}

for event_date, label in event_markers.items():
    date = pd.Timestamp(event_date)

    ax.axvline(
        date,
        linestyle="--",
        color="gray",
        alpha=0.7
    )

    ax.text(
        date, 0.96, label,
        rotation=90,
        transform=ax.get_xaxis_transform(),
        va="top",
        ha="right"
    )

ax.axhline(0, color="gray", linewidth=0.8)
ax.set_title("ATLAS | NVIDIA vs Market Benchmarks")
ax.set_ylabel("Cumulative return (%)")
ax.set_xlabel("Trading date")
ax.legend()
ax.grid(alpha=0.2)

fig.autofmt_xdate()
fig.tight_layout()

chart_path = output_dir / "nvda_event_chart.png"
fig.savefig(chart_path, dpi=180)
plt.close(fig)

# 2. Generate automated research briefing
lines = [
    "# ATLAS | NVIDIA Event Risk Brief",
    "",
    "**Status:** Preliminary — pending data validation.",
    "",
    "## Event-window results",
    "",
    "| Event | NVDA | Vs QQQ | Vs SOXX |",
    "|---|---:|---:|---:|"
]

for _, row in events.iterrows():
    lines.append(
        f"| {row['event']} | "
        f"{row['nvda_return']:+.2f}% | "
        f"{row['vs_qqq_pp']:+.2f} pp | "
        f"{row['vs_soxx_pp']:+.2f} pp |"
    )

lines += [
    "",
    "## Methodology",
    "",
    "Returns cover the event session and the following "
    "two trading sessions, measured from the preceding close.",
    "",
    "Benchmark differences are simple relative returns, "
    "not statistically estimated abnormal returns.",
    "",
    "## Limitations",
    "",
    "- Relative performance does not establish causation.",
    "- Overlapping market news may influence results.",
    "- SOXX contains NVIDIA exposure.",
    "- Market data requires independent validation.",
    "",
    "## Event sources",
    "",
    "- NVIDIA Newsroom: November 12 CEO transition.",
    "- NVIDIA Investor Relations: November 17 earnings.",
    "",
    "Generated automatically by ATLAS."
]

report_path = output_dir / "nvda_event_brief.md"
report_path.write_text(
    "\n".join(lines),
    encoding="utf-8"
)

print("\nATLAS | REPORT GENERATION COMPLETE")
print(f"Chart: {chart_path}")
print(f"Report: {report_path}")
