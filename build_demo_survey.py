"""
build_demo_survey.py
--------------------
Builds a SMALL, self-contained demo survey for the Least Squares Adjustment
module, in exactly the two-file format the software expects:

    data/demo_survey_ties.xlsx      -> sheet "Ties"
        RELATIVE readings. One row per visit. Row 0 = the base anchor
        (Station=START, DeltaG=0). Each later row's DeltaG is the tie
        FROM the previous row's station INTO this row's station:
            DeltaG[row i] = g(Station[i]) - g(Station[i-1])
        (same convention as build_nicky_input.py / make_download.py).

    data/demo_base_reference.xlsx   -> sheet "Base Reference"
        ABSOLUTE readings. Exactly TWO known-gravity anchors:
            Station, KnownG, Sigma.

THE NETWORK (5 stations, 2 absolute, 13 relative observations)
--------------------------------------------------------------
       START (KNOWN) ---------- S1 ---------- S2 ---------- S3 ---------- S4 (KNOWN)
         |                      |             |             |
         +---------- S2 --------+             +---- S1 -----+
                       (diagonal ties = redundancy)

Visit sequence (each arrow is one row's DeltaG):

    leg 01  START -> S1     leg 06  S4 -> S2     leg 10  START -> S2
    leg 02  S1    -> S2     leg 07  S2 -> S1     leg 11  S2 -> S4
    leg 03  S2    -> S3     leg 08  S1 -> START  leg 12  S4 -> S3
    leg 04  S3    -> S4     leg 09  S2 -> S3     leg 13  S3 -> S1
    leg 05  S1    -> S2                       (loop closure legs)

Redundancy (the "real check"):
    hard_fixed:  unknowns = S1, S2, S3  = 3   ->  obs 13 - 3 = dof 10
    partial:     unknowns = 5 stations        ->  obs 13+2 = 15 - 5 = dof 10
    Both modes therefore have TEN degrees of freedom: the network is
    heavily over-determined, so the adjustment must genuinely distribute
    measurement noise as residuals (exactly what we want to verify).

TRUE VALUES (mGal) used to synthesize the observations
------------------------------------------------------
    START = 978.432255   (anchor, known)      S3 = 978.441200
    S1    = 978.437000                        S4 = 978.445678   (anchor, known)
    S2    = 978.434500

Every observed DeltaG = true_delta + simulated measurement noise
(drawn from a fixed-seed Gaussian, sigma ~ 8 uGal, capped at +/-25 uGal),
so the adjustment has genuine, realistic noise to work with. The true
value is written into the FinalAdjustedG column, letting
validate_demo_survey.py check how closely the adjusted solution
recovers it.

Each row also carries MeanTime (minutes past midnight, needed for the
"time" weighting mode), MeanDistKm, MeanSigma (per-visit precision,
needed for the "mean_sigma_column" mode) and CumulativeG (running sum
from the base) so the file exercises every weighting option.

Outputs:
    data/demo_survey_ties.xlsx      sheet "Ties" + sheet "Notes"
    data/demo_base_reference.xlsx   sheet "Base Reference"

Run:  python3 build_demo_survey.py
"""

import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
TIES_OUT = os.path.join(DATA_DIR, "demo_survey_ties.xlsx")
BASE_OUT = os.path.join(DATA_DIR, "demo_base_reference.xlsx")

ANCHOR = "START"

# True gravity values (mGal) -- the model we ask the adjustment to recover.
TRUE_G = {
    ANCHOR: 978.432255,
    "S1": 978.437000,
    "S2": 978.434500,
    "S3": 978.441200,
    "S4": 978.445678,
}

# (to_station, true_delta_g, dist_km, time_minutes) -- one row per leg.
# Row 0 is the anchor; every leg's delta is the tie from the previous
# row's station into this row's station.
LEGS = [
    (ANCHOR, 0.0, None, 360),   # 06:00  base occupation (no tie, sets start)
    ("S1", +0.004745, 0.8, 375),    # leg 01 START->S1
    ("S2", -0.002500, 1.2, 395),    # leg 02 S1->S2
    ("S3", +0.006700, 0.9, 410),    # leg 03 S2->S3
    ("S4", +0.004478, 1.5, 430),    # leg 04 S3->S4
    ("S2", -0.011178, 1.5, 450),    # leg 05 S4->S2
    ("S1", +0.002500, 1.2, 465),    # leg 06 S2->S1
    (ANCHOR, -0.004745, 0.8, 480),  # leg 07 S1->START  (loop 1 closed)
    ("S2", +0.002245, 0.6, 500),    # leg 08 START->S2  (diagonal)
    ("S4", +0.011178, 1.1, 520),    # leg 09 S2->S4     (diagonal)
    ("S3", -0.004478, 1.5, 540),    # leg 10 S4->S3
    ("S1", -0.004200, 0.9, 555),    # leg 11 S3->S1
    ("S2", +0.002500, 1.2, 570),    # leg 12 S1->S2
    (ANCHOR, -0.002245, 0.6, 585),  # leg 13 S2->START  (loop 2 closed)
]

# Per-visit precision (mGal) -- standard error of each visit's mean reading.
VISIT_SIGMA = 0.004  # 4 uGal = 0.004 mGal (in mGal units)
NOISE_SCALE = 0.000008  # 8 uGal measurement noise
NOISE_CAP = 0.000025    # +/-25 uGal


def main():
    rng = np.random.default_rng(42)

    rows = []
    cumulative = TRUE_G[ANCHOR]
    for i, (station, true_delta, dist_km, time_min) in enumerate(LEGS):
        if i == 0:
            delta_g = 0.0
        else:
            noise = float(np.clip(rng.normal(0.0, NOISE_SCALE), -NOISE_CAP, NOISE_CAP))
            delta_g = true_delta + noise
        cumulative += delta_g
        rows.append({
            "Station": station,
            "DeltaG": delta_g,
            "MeanDistKm": dist_km,
            "MeanTime": time_min,
            "MeanSigma": VISIT_SIGMA,
            "CumulativeG": cumulative,
            "FinalAdjustedG": TRUE_G[station],  # ground truth for validation
        })

    ties = pd.DataFrame(rows)

    # Absolute file: EXACTLY two known anchors.
    base = pd.DataFrame({
        "Station": [ANCHOR, "S4"],
        "KnownG": [TRUE_G[ANCHOR], TRUE_G["S4"]],
        "Sigma": [0.010, 0.010],
    })

    os.makedirs(DATA_DIR, exist_ok=True)
    with pd.ExcelWriter(TIES_OUT, engine="openpyxl") as writer:
        ties.to_excel(writer, sheet_name="Ties", index=False)
        pd.DataFrame([
            ("Demo Least-Squares Survey", ""),
            ("", ""),
            ("Network", "START, S1, S2, S3, S4 -- 2 absolute anchors (START, S4) + 3 free stations."),
            ("Observations", "13 relative ties (DeltaG) with 3 closed loops + 2 absolute anchors."),
            ("Redundancy", "dof = 10 in both partial and hard_fixed modes (over-determined)."),
            ("Weights", "MeanTime, MeanSigma and MeanDistKm supplied -- manual / time / mean_sigma_column / unweighted all work."),
            ("FinalAdjustedG", "TRUE gravity value used to synthesize the observations (validation reference)."),
            ("", ""),
            ("Column guide", ""),
            ("Station", "Visit location (START = base anchor at the top)."),
            ("DeltaG", "Observed tie INTO this station from the previous row's station (mGal)."),
            ("MeanDistKm", "Mean distance from the previous station (km)."),
            ("MeanTime", "Visit time as minutes past midnight (used by time-based weighting P = 1/dT)."),
            ("MeanSigma", "Standard error of this visit's mean reading (mGal)."),
            ("CumulativeG", "Running sum of DeltaG from the base (mGal)."),
            ("FinalAdjustedG", "Known/true value for validation (mGal)."),
        ], columns=["Item", "Detail"]).to_excel(writer, sheet_name="Notes", index=False, header=False)

    with pd.ExcelWriter(BASE_OUT, engine="openpyxl") as writer:
        base.to_excel(writer, sheet_name="Base Reference", index=False)

    for path, label in ((TIES_OUT, "relative"), (BASE_OUT, "absolute")):
        back = pd.ExcelFile(path)
        sheets = {s: len(pd.read_excel(path, sheet_name=s)) for s in back.sheet_names}
        print(f"Wrote {os.path.basename(path):<34} [{label}] sheets={sheets} "
              f"({os.path.getsize(path) / 1024:.1f} KB)")

    print("\nDemo survey (truth):")
    for station, value in TRUE_G.items():
        tag = "anchor" if station in (ANCHOR, "S4") else "free  "
        print(f"   {station:<6} {value:.6f}  [{tag}]")
    print("\nRelative observations (observed DeltaG):")
    for _, r in ties.iterrows():
        dist = "" if pd.isna(r["MeanDistKm"]) else f"{r['MeanDistKm']}km"
        print(f"   {r['Station']:<6} {r['DeltaG']:+.6f} mGal   "
              f"t={r['MeanTime']:>3.0f}min  d={dist}")


if __name__ == "__main__":
    main()
