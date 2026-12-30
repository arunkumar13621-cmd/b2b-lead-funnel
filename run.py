"""Run the whole measurement: python3 -I run.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from funnel.pipeline import run  # noqa: E402

if __name__ == "__main__":
    res = run()
    ov = res["summary"]["overall"]
    counts = res["checks"].status.value_counts().to_dict()
    print(f"checks: {counts}")
    print(f"cohort leads {ov['cohort_leads']:,}; signed within 90 days {ov['signed_rate']:.1%}; "
          f"sold within 90 days of signing {ov['active_rate']:.1%}; active per 1,000 leads {ov['active_per_1000']:.1f}")
    print("wrote results/ (tables, charts, summary.json, dashboard.html)")
