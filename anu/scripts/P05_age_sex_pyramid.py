# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
P05_age_sex_pyramid.py — Pull IDB 5-year age-sex structure for representative
countries at different demographic-transition stages and render a comparative
age-sex pyramid (a signature demographic visualization).

Compares: Niger (pre-transition), USA (post), Japan (aging) — 2024.
Outputs: Outputs/Data/age_sex_pyramid_data.csv  +  charts/08_age_sex_pyramids.png
"""
from __future__ import annotations
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
KEY_FILE = Path(os.environ.get("MYRDAL_CENSUS_KEY_FILE", str(ROOT / "data" / ".census_key")))
DATA_OUT = ROOT / "data" / "processed"
CHARTS = ROOT / "data/processed/charts"
plt.rcParams.update({"figure.dpi": 130, "font.size": 9})

# 5-year age bands (FPOP + MPOP variables)
BANDS = ["0_4", "5_9", "10_14", "15_19", "20_24", "25_29", "30_34", "35_39",
         "40_44", "45_49", "50_54", "55_59", "60_64", "65_69", "70_74",
         "75_79", "80_84", "85_89", "90_94", "95_99"]
COUNTRIES = {"NE": "Niger (pre-transition)", "US": "United States (post-transition)",
             "JP": "Japan (aging / 2nd dividend)"}


def fetch_age_sex(key: str) -> pd.DataFrame:
    vars_ = ["NAME", "GENC", "YR"]
    for b in BANDS:
        vars_ += [f"FPOP{b}", f"MPOP{b}"]
    codes = ",".join(vars_)
    # GENC is not a valid predicate — fetch ALL countries, dedupe, filter in pandas
    url = (f"https://api.census.gov/data/timeseries/idb/5year?"
           f"get={urllib.parse.quote(codes)}&YR=2024&key={key}")
    with urllib.request.urlopen(url, timeout=90) as r:
        data = json.loads(r.read().decode("utf-8"))
    df = pd.DataFrame(data[1:], columns=data[0]).drop_duplicates(subset=["GENC"], keep="first")
    rows = []
    for _, rr in df.iterrows():
        if rr["GENC"] not in COUNTRIES:
            continue
        label = COUNTRIES[rr["GENC"]]
        for b in BANDS:
            rows.append({"country": label, "genc": rr["GENC"], "age_band": b,
                         "female": float(rr[f"FPOP{b}"]), "male": float(rr[f"MPOP{b}"])})
    return pd.DataFrame(rows)


def main() -> int:
    key = KEY_FILE.read_text().strip()
    df = fetch_age_sex(key)
    df.to_csv(DATA_OUT / "age_sex_pyramid_data.csv", index=False)
    print(f"[P05] Age-sex data: {len(df)} rows, {df['country'].nunique()} countries")

    countries = list(COUNTRIES.values())
    fig, axes = plt.subplots(1, 3, figsize=(14, 6), sharey=True)
    y = range(len(BANDS))
    for ax, c in zip(axes, countries):
        sub = df[df["country"] == c].set_index("age_band").reindex(BANDS)
        total = (sub["male"] + sub["female"]).sum()
        ax.barh(y, -sub["male"] / 1e6, color="#2e4057", label="Male")
        ax.barh(y, sub["female"] / 1e6, color="#d1495b", label="Female")
        ax.set_title(f"{c}\n(pop {total/1e6:,.0f}M)", fontsize=10, weight="bold")
        ax.set_xlabel("Millions")
        ax.axvline(0, color="black", lw=0.8)
        if ax is axes[0]:
            ax.set_yticks(list(y))
            ax.set_yticklabels([b.replace("_", "-") for b in BANDS])
            ax.legend(fontsize=8)
        ax.set_xlim(-max(sub["male"].max(), sub["female"].max()) / 1e6 * 1.15,
                    max(sub["male"].max(), sub["female"].max()) / 1e6 * 1.15)
    fig.suptitle("Age-Sex Pyramids by Demographic-Transition Stage, 2024 (Census IDB)",
                 fontsize=12, weight="bold")
    fig.tight_layout()
    fig.savefig(CHARTS / "08_age_sex_pyramids.png")
    plt.close(fig)
    print(f"[P05] Chart: {CHARTS}/08_age_sex_pyramids.png")
    # characterize shape
    for c in countries:
        sub = df[df["country"] == c].set_index("age_band").reindex(BANDS)
        youth = sub.loc[["0_4", "5_9", "10_14"]][["male", "female"]].values.sum()
        old = sub.loc[["70_74", "75_79", "80_84", "85_89", "90_94", "95_99"]][["male", "female"]].values.sum()
        print(f"  {c:32s} youth-share {youth/(youth+old)*100:.0f}% / old-share {old/(youth+old)*100:.0f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
