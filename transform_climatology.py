"""Generate the climatic limits per station from data/metadata/sonda_climatology.csv."""

from pathlib import Path

import pandas as pd

METADATA_DIR = Path(__file__).resolve().parent / "data" / "metadata"

df = pd.read_csv(METADATA_DIR / "sonda_climatology.csv")

# Keep the row with the most non-null values per station
df["_non_null"] = df.count(axis=1)
df = (
    df.sort_values("_non_null", ascending=False)
    .drop_duplicates(subset="station")
    .drop(columns="_non_null")
)

# Coldest stations (South and São Paulo): the climatology * 0.8 (10 to 14 °C) would fail
# ordinary winter nights, so tp_min comes from the lowest temperature on record (°C) at the
# reference station. Source: Embrapa, absolute minimum 1961-1990.
RECORD_LOW = {
    "SMS": -2.6,  # Santa Maria
    "SBR": 1.6,  # Torres
    **dict.fromkeys(["FLN", "SPK"], 1.3),  # Florianópolis
    "CHP": -4.4,  # Chapecó
    "JOI": -3.4,  # Indaial
    **dict.fromkeys(["CTB", "CTS"], -5.2),  # Curitiba
    **dict.fromkeys(["CMS", "MDS"], -7.1),  # Campo Mourão
    **dict.fromkeys(["ORN", "ORN*"], -3.5),  # Londrina
}
# Twice the record, always negative: a record of 1.6 gives -3.2, not 3.2
COLD_TP_MIN = {station: -2 * abs(low) for station, low in RECORD_LOW.items()}
COLD_TP_MIN |= {"LEB": -20, "CPN": -15, "CPA": -10}  # no record found: chosen by the team

# Inflation factors applied to the long-term climatology to obtain DQC bounds.
# tp_max uses 1.35 (not 1.2): the reference DQC only flags CPA temperatures above
# ~36.45 C, which corresponds to base tp_max 27 C * 1.35. The 1.2 factor produced
# 32.4 C and over-flagged ~2.5k afternoon rows. See data/DQC/report.md (temp Alg1).
out = pd.DataFrame(
    {
        "acronym": df["station"],
        "tp_min": df["station"].map(COLD_TP_MIN).fillna(df["tp_min"] * 0.8).round(1),
        "tp_max": (df["tp_max"] * 1.35).round(2),
        "press_min": (df["press_min"] * 0.8).round(1),
        "press_max": (df["press_max"] * 1.2).round(1),
        "rain_max": df["prec_cum"],
    }
)

out = out.sort_values("acronym").reset_index(drop=True)
out.to_csv(METADATA_DIR / "INPESONDA_normais_climatology.csv", sep=";", index=False)
print(out.to_string())
