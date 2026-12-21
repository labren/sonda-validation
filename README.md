# INPE SONDA Validation System

Automated quality control and validation system for solarimetric and meteorological data from INPE SONDA (Sistema de Organização Nacional de Dados Ambientais) stations across Brazil.

## Overview

The system reads station data from Parquet files, computes solar geometry, joins climatic normals, runs per-variable DQC algorithms, and writes monthly validated CSV files per station. Both solarimetric and meteorological variables are validated in a single optimized DuckDB query per domain.

## Project Structure

```
sonda-validation/
├── main.py                        # Main execution script (processes all stations)
├── pyproject.toml                 # Project configuration and dependencies
├── uv.lock                        # Dependency lock file
├── core/
│   ├── __init__.py
│   ├── dqc.py                     # DQC code mechanics: flags, cascade, query
│   ├── sonda_validator.py         # Validation rules, one method per variable
│   ├── sonda_utils.py             # Pipeline: load, prepare, validate, save
│   └── csv_output.py              # Writes the monthly CSVs
├── data/
│   ├── metadata/                  # Reference data of the stations (see its README.md)
│   │   ├── INPESONDA_stations.csv # Station coordinates (station, latitude, longitude, altitude)
│   │   ├── INPESONDA_normais_climatology.csv  # Limits per station (tp_min/max, press_min/max, rain_max)
│   │   └── sonda_climatology.csv  # Source of the limits; not read by the validator
│   ├── raw/                       # Input Parquet files (Solarimetrica-001.parquet)
│   ├── output/                    # Validated output CSVs, organized by station/month
│   └── DQC/                       # Test area: comparison with the INPE reference
├── tests/                         # Automated tests
├── fill_climatology.py            # Fills the gaps in sonda_climatology.csv
├── transform_climatology.py       # Generates INPESONDA_normais_climatology.csv from it
├── PENDENCIAS.md                  # Open issues (in Portuguese)
└── validation.ipynb               # EDA and DQC visualization notebook
```

## Code Organization

The validator is the `core/` package. `main.py` only calls it, once per station:

```
main.py ──> core/sonda_utils.py ─┬─> core/sonda_validator.py ──> core/dqc.py
            pipeline             │   rules per variable          DQC code and query
                                 └─> core/csv_output.py
                                     monthly CSVs
```

| File | Responsibility |
|------|----------------|
| `main.py` | Lists the stations in the Parquet file and validates them one by one. A station that fails is reported at the end and does not stop the others |
| `core/sonda_utils.py` | `AuxFunctions`, the pipeline: load, fill the time series, add metadata, validate, save. `rodar_validacao()` runs the steps in order |
| `core/sonda_validator.py` | The validation rules: `SolarimetricValidator` (radiation, PAR, illuminance) and `MeteoValidator` (temperature, humidity, pressure, wind, rain) |
| `core/dqc.py` | What every variable shares: the meaning of the flags, the cascade, and the query that writes each value with its code |
| `core/csv_output.py` | `save_in_web_format()`: writes the validated table to one CSV per station and month |

### How a rule is written

The algorithms are SQL expressions, so DuckDB evaluates whole columns at once. Each variable
has one method, which returns a `Variable` with its input column, its output column and up to
three algorithms. Pressure, for example:

```python
def _pressure(self, columns: set[str]) -> Variable:
    return Variable(
        "press",
        "press_avg",
        alg1=range_rule("press", "press_min", "press_max"),
        alg2=step_rule("press", self._rows(3), "FIRST_VALUE", "> 6"),
    )
```

Checks used by several variables are functions at the top of `core/sonda_validator.py`:

| Function | Fails when |
|----------|------------|
| `range_rule` | The value is outside its limits |
| `range_std_rule` | The value is outside its limits, or its standard deviation is zero |
| `step_rule` | The value jumped in relation to an earlier reading |
| `persistence_rule` | The value barely changed during the window (stuck sensor) |
| `accumulation_rule` | The sum over the window is above the limit |

Checks used by a single variable are built in its method with `rule()`, from `core/dqc.py`: a
list of conditions and flags where the first true condition wins, and 9 is the default.
Neither kind handles the cascade, which `dqc_code()` applies to all variables.

### Where to make a change

| To change | Edit |
|-----------|------|
| A limit or a check of one variable | The method of that variable in `core/sonda_validator.py` |
| The minimum share of valid readings, the zenith limits or the low-light limit | The constants at the top of `core/sonda_validator.py` |
| The cascade or the meaning of the digits | `core/dqc.py` |
| The name, folder or format of the output CSVs | `core/csv_output.py` |
| The temperature, pressure or rain limits of the stations | `transform_climatology.py` (see [`data/metadata/README.md`](data/metadata/README.md)) |
| The input file or the output folder | The constants at the top of `main.py` |

To add a variable, write its method and list it in `run_solar_validation()` or `run_all()`. A
solar variable also goes in `SOLAR_COLUMNS`, in `core/sonda_utils.py`.

### Tests

```bash
python -m pytest
```

| File | Covers |
|------|--------|
| `tests/test_solar_validator.py`, `tests/test_meteo_validator.py` | The rules of each variable |
| `tests/test_dqc_code.py` | The 3-digit code and the cascade |
| `tests/test_fill_time.py` | Filling the time series |
| `tests/test_pipeline.py` | The whole pipeline, from Parquet to CSV |

`data/DQC/` is a test area, separate from production: its scripts run the same `core/` rules
on 1-minute data and compare the result with INPE's reference codes. The history behind each
rule is in `data/DQC/report.md`.

## Installation

### Prerequisites

- Python 3.12 or higher
- UV package manager (recommended) or pip

### Steps

```bash
# Clone and enter the repository
git clone <repository-url>
cd sonda-validation

# Install with UV (recommended)
uv sync

# Or with pip
pip install -e .
```

## Usage

### Run validation for all stations

```bash
python main.py
```

`main.py` reads all unique `acronym` values from the Parquet file and calls `rodar_validacao()` for each station sequentially. At the end it prints how many stations were validated, the total time and the stations that failed.

### Configuration in `main.py`

```python
PARQUET_FILE = PROJECT_DIR / "data" / "raw" / "Solarimetrica-001.parquet"
OUTPUT_DIR = PROJECT_DIR / "data" / "output"
N_ROWS = None  # Set to an integer to limit rows (useful for testing)
```

### Run validation programmatically

```python
from core.sonda_utils import AuxFunctions

aux = AuxFunctions()
aux.rodar_validacao(
    parquet_file="data/raw/Solarimetrica-001.parquet",
    output_dir="data/output",
    n_rows=None,  # None = all rows
    station="SBR",  # None = all stations in file
)
```

## Processing Pipeline

Each station is processed independently:

1. **Load data** — `carregar_dados()`: reads the Parquet file into a DuckDB in-memory table `solar_raw`, optionally filtered by station, row limit, or random sample.
2. **Preprocess** — `preprocess_conversion_data_fill_time()`: casts all measurement columns to `DOUBLE`, fills the time series to a regular 10-minute grid (inserting `NULL` rows for missing intervals).
3. **Join metadata** — creates table `solar_with_meta` by joining:
   - `INPESONDA_stations.csv` → adds `latitude`, `longitude`
   - `INPESONDA_normais_climatology.csv` → adds `tp_min`, `tp_max`, `press_min`, `press_max`, `rain_max`
4. **Solar geometry** — `add_mu0_to_duckdb()`: computes per-row `mu0` (cosine of the solar zenith angle) and `azs`, the solar **zenith** angle in degrees (AZS = ângulo do zênite solar; values > 90° mean the sun is below the horizon), using the `astral` library. The glo/dif Alg3 horizon gates (`azs < 75°`, `75° ≤ azs < 93°`) are defined on this zenith angle. Timestamps are read as UTC.
5. **Extraterrestrial radiation** — `add_sa_sum()`: adds columns:
   - `Sa = S0 / UA²` where `S0 = 1367 W/m²` (solar constant) and `UA` is the Earth–Sun distance in AU for the day of year (`1 − 0.01672·cos(0.9856°·(doy − 4))`), so Sa ≈ 1414 W/m² in January and ≈ 1322 W/m² in July
   - `Sum = dif_avg + dir_avg × mu0` (theoretical global from components); null when `dif_avg` or `dir_avg` is missing
6. **Solar validation** — `SolarimetricValidator.run_solar_validation()`: builds a single DuckDB `CREATE TABLE AS SELECT` that computes DQC flags for all present solar columns in one query pass.
7. **Meteorological validation** — `MeteoValidator.run_all()`: same pattern — single-query validation for all present meteorological columns.
8. **Consolidation** — merges the two validated tables (`solar_validated_solar` + `solar_validated_meteo`) with a `JOIN` on `(acronym, timestamp)` into `final_consolidated`.
9. **Output** — `save_in_web_format()`, in `core/csv_output.py`: saves one semicolon-delimited CSV per calendar month into `data/output/<station>/solar_validated_<station>_<YYYY-MM>.csv`.

## Validation Algorithms

### DQC Flag System

Each validated variable receives a **3-character** DQC code. Algorithm *k* is the *k*-th digit **from the right**: the code reads `Alg3 Alg2 Alg1`.

| Digit value | Meaning |
|-------------|---------|
| `9` | Passed |
| `2` | Failed (suspicious) |
| `5` | Not evaluated: missing data, not enough history in the window, or an earlier algorithm already failed |
| `0` | Placeholder: the variable has no such algorithm (`par`, `lux`, `press` have 2 algorithms; `rh` has 1) |

After the first failing algorithm, every later one is written `5`, placeholders included, as in INPE's reference files. A `5` does not propagate.

A missing value (`NULL`) is not a zero: zero is a measurement and is tested, while `NULL` in anything a test needs, including the limits of the station, gives `5`.

Examples: `999` = all passed; `299` = Alg1 and Alg2 passed, Alg3 failed; `529` = Alg2 failed, so Alg3 was not evaluated; `552` = Alg1 failed; `059` = 2-algorithm variable, Alg1 passed, Alg2 not evaluated; `009` = rh passed; `552` for rh = rh failed.

Windows are row-based (one row per `freq_min` interval, 10 min in production, 1 min in the `data/DQC` harness). Temporal tests that need history run only when their window holds at least **70%** valid readings (`MIN_COVERAGE` in `core/sonda_validator.py`); otherwise they write `5`.

---

### Solarimetric Variables

Input columns require both `*_avg` and `*_std` (standard deviation within the interval). A zero standard deviation (`std = 0`) fails Alg1 (stuck sensor). `Sa` and `Sum` come from step 5; `azs` is the solar zenith angle.

#### Global Horizontal Irradiance — `glo_avg` → `glo_avg_dqc`

| Alg | Check | Meaning |
|-----|-------|---------|
| 1 | `NULL`/`NULL std` → 5; `std = 0` → 2; `glo_avg < -4` or `> Sa × 1.5 × mu0^1.2 + 100` → 2 | Physically possible limit |
| 2 | `NULL` → 5; `glo_avg < -2` or `> Sa × 1.2 × mu0^1.2 + 50` → 2 | Extremely rare limit |
| 3 | `NULL` glo/dif/dir or `Sum < 50` → 5; `azs < 75°` and `|glo_avg/Sum − 1| > 0.10` → 2; `75° ≤ azs < 93°` and `> 0.15` → 2 | Component consistency |

#### Direct Normal Irradiance — `dir_avg` → `dir_avg_dqc`

| Alg | Check | Meaning |
|-----|-------|---------|
| 1 | `NULL`/`NULL std` → 5; `std = 0` → 2; `dir_avg < -4` or `> Sa` → 2 | Physically possible limit |
| 2 | `NULL` → 5; `dir_avg < -2` or `> Sa × 0.95 × mu0^0.2 + 10` → 2 | Extremely rare limit |
| 3 | `NULL` dir/glo/dif → 5; `glo` or `dif < -2` → 5; `|glo − dif − dir × mu0| > 50` → 2 | Closure (INPE documented rule); `5` when `dif_avg` is absent |

#### Diffuse Horizontal Irradiance — `dif_avg` → `dif_avg_dqc`

| Alg | Check | Meaning |
|-----|-------|---------|
| 1 | `NULL`/`NULL std` → 5; `std = 0` → 2; `dif_avg < -4` or `> Sa × 0.95 × mu0^1.2 + 50` → 2 | Physically possible limit |
| 2 | `NULL` → 5; `dif_avg < -2` or `> Sa × 0.75 × mu0^1.2 + 30` → 2 | Extremely rare limit |
| 3 | `NULL` or `glo_avg < 50` → 5; `azs < 75°` and `dif_avg / glo_avg > 1.05` → 2; `75° ≤ azs < 93°` and `> 1.10` → 2 | Diffuse fraction |

#### Longwave Radiation — `lw_avg` → `lw_avg_dqc`

| Alg | Check | Meaning |
|-----|-------|---------|
| 1 | `NULL`/`NULL std` → 5; `std = 0` → 2; `lw_avg < 40` or `> 700` → 2 | Physically possible limit (W/m²) |
| 2 | `NULL` → 5; `lw_avg < 60` or `> 500` → 2 | Extremely rare limit |
| 3 | `5` when `tp_sfc` is `NULL` or any temperature algorithm fails (reference unreliable), else 9; never 2. `0` without `tp_sfc` | Temperature consistency |

#### PAR Radiation — `par_avg` → `par_avg_dqc` (`0 Alg2 Alg1`)

Limits scaled from solar irradiance with a factor of **2.07** (µmol/m²/s per W/m²).

| Alg | Check | Meaning |
|-----|-------|---------|
| 1 | `NULL`/`NULL std` → 5; `std = 0` → 2; `par_avg < -4` or `> 2.07 × (Sa × 1.5 × mu0^1.2 + 100)` → 2 | Physically possible limit |
| 2 | `NULL` → 5; `par_avg < -2` or `> 2.07 × (Sa × 1.2 × mu0^1.2 + 50)` → 2 | Extremely rare limit |

#### Illuminance — `lux_avg` → `lux_avg_dqc` (`0 Alg2 Alg1`)

Limits scaled from solar irradiance with a factor of **0.1125** (klux per W/m²).

| Alg | Check | Meaning |
|-----|-------|---------|
| 1 | `NULL`/`NULL std` → 5; `std = 0` → 2; `lux_avg < -4` or `> 0.1125 × (Sa × 1.5 × mu0^1.2 + 100)` → 2 | Physically possible limit |
| 2 | `NULL` → 5; `lux_avg < -2` or `> 0.1125 × (Sa × 0.95 × mu0^1.2 + 50)` → 2 | Extremely rare limit |

---

### Meteorological Variables

Limits (`tp_min`, `tp_max`, `press_min`, `press_max`, `rain_max`) come from the climatological normals, joined per station. Temporal checks use DuckDB window functions partitioned by station.

**Note on source column names:** the Parquet file uses `tp_sfc`, `humid`, `press`, `ws10_avg`, `wd10_avg`, and `rain`. The output CSV renames them to `temp_avg`, `rh_avg`, `press_avg`, `ws_avg`, `wd_avg`, and `rain`.

#### Temperature — `tp_sfc` → `temp_avg` / `temp_avg_dqc`

| Alg | Window | Check | Meaning |
|-----|--------|-------|---------|
| 1 | — | `NULL` → 5; `tp_sfc < tp_min` or `> tp_max` → 2 | Climatic normals bounds |
| 2 | previous 1 h | `NULL` or < 70% valid readings in the hour → 5; `|tp − last valid reading in the hour| ≥ 5 °C` → 2 | Step |
| 3 | trailing 12 h | `NULL` or < 3 h of valid readings → 5; `MAX − MIN ≤ 0.5 °C` → 2 | Persistence (stuck sensor) |

#### Relative Humidity — `humid` → `rh_avg` / `rh_avg_dqc` (`0 0 Alg1`)

| Alg | Check | Meaning |
|-----|-------|---------|
| 1 | `NULL` → 5; `humid ≤ 0` or `> 100` → 2 | Physical range (0% is not physical) |

#### Atmospheric Pressure — `press` → `press_avg` / `press_avg_dqc` (`0 Alg2 Alg1`)

| Alg | Window | Check | Meaning |
|-----|--------|-------|---------|
| 1 | — | `NULL` → 5; `press < press_min` or `> press_max` → 2 | Climatic normals bounds |
| 2 | previous 3 h | `NULL` or < 70% valid readings in the 3 h → 5; `|press − first valid reading in the 3 h| > 6 hPa` → 2 | Jump |

#### Wind Speed — `ws10_avg` → `ws_avg` / `ws_avg_dqc`

| Alg | Window | Check | Meaning |
|-----|--------|-------|---------|
| 1 | — | `NULL` → 5; `ws10_avg < 0` or `> 25 m/s` → 2 | Physical range |
| 2 | trailing 3 h | `NULL` or < 70% valid readings → 5; `MAX − MIN ≤ 0.1 m/s` → 2 | Persistence |
| 3 | trailing 12 h | `NULL` or < 70% valid readings → 5; `MAX − MIN ≤ 0.5 m/s` → 2 | Long-term persistence |

#### Wind Direction — `wd10_avg` → `wd_avg` / `wd_avg_dqc`

| Alg | Window | Check | Meaning |
|-----|--------|-------|---------|
| 1 | — | `NULL` → 5; `wd10_avg < 0°` or `> 360°` → 2 | Physical range |
| 2 | trailing 3 h | `NULL` or < 70% valid readings → 5; `MAX − MIN ≤ 1°` → 2 | Persistence |
| 3 | trailing 18 h | `NULL` or < 70% valid readings → 5; `MAX − MIN ≤ 10°` → 2 | Long-term persistence |

#### Precipitation — `rain` → `rain` / `rain_dqc`

| Alg | Window | Check | Meaning |
|-----|--------|-------|---------|
| 1 | — | `NULL` → 5; `rain < 0` or `> rain_max` → 2 | Climatic normals ceiling |
| 2 | 1 h accumulation | `NULL` → 5; `Σ1h > 25 mm` → 2 | Hourly accumulation limit |
| 3 | 24 h accumulation | `NULL` → 5; `Σ24h > 100 mm` → 2 | Daily accumulation limit |

---

## Input Data Format

### Parquet File

Required columns:

| Column | Type | Description |
|--------|------|-------------|
| `acronym` | string | Station identifier (e.g., `SBR`, `NAT`) |
| `timestamp` | datetime | Measurement timestamp (UTC, 10-minute resolution) |

Solarimetric columns. The file may have none of them, but if it has any, it must also have
`glo_avg`, `dir_avg` and `dif_avg` (values may be null), because the consistency tests
combine the three. The others are validated if present. Each `*_avg` needs its `*_std`:

| Column | Unit | Description |
|--------|------|-------------|
| `glo_avg`, `glo_std` | W/m² | Global horizontal irradiance |
| `dir_avg`, `dir_std` | W/m² | Direct normal irradiance |
| `dif_avg`, `dif_std` | W/m² | Diffuse horizontal irradiance |
| `lw_avg`, `lw_std` | W/m² | Longwave radiation |
| `par_avg`, `par_std` | µmol/m²/s | Photosynthetically Active Radiation |
| `lux_avg`, `lux_std` | klux | Illuminance |

Optional meteorological columns (validated if present):

| Column | Unit | Description |
|--------|------|-------------|
| `tp_sfc` | °C | Air temperature at surface |
| `humid` | % | Relative humidity |
| `press` | hPa | Atmospheric pressure |
| `ws10_avg` | m/s | Wind speed at 10 m |
| `wd10_avg` | ° | Wind direction at 10 m |
| `rain` | mm | Precipitation |

### Metadata Files

What each file is for and how to update the limits: [`data/metadata/README.md`](data/metadata/README.md) (in Portuguese).

**`data/metadata/INPESONDA_stations.csv`** — comma-separated:
```
station,latitude,longitude,altitude
SBR,-15.601,-47.713,1023
...
```

**`data/metadata/INPESONDA_normais_climatology.csv`** — semicolon-separated, generated by `transform_climatology.py` from `data/metadata/sonda_climatology.csv`:
```
acronym;tp_min;tp_max;press_min;press_max;rain_max
SBR;13.0;31.59;808.5;1222.1;1583.0
...
```

## Output Format

Monthly CSV files per station, semicolon-delimited:

```
data/output/
├── SBR/
│   ├── solar_validated_SBR_2024-01.csv
│   ├── solar_validated_SBR_2024-02.csv
│   └── ...
├── NAT/
│   └── ...
```

### Output Columns

```
acronym;timestamp;year;day;min;
glo_avg;glo_avg_dqc;
dir_avg;dir_avg_dqc;
dif_avg;dif_avg_dqc;
lw_avg;lw_avg_dqc;
par_avg;par_avg_dqc;
lux_avg;lux_avg_dqc;
temp_avg;temp_avg_dqc;
rh_avg;rh_avg_dqc;
press_avg;press_avg_dqc;
ws_avg;ws_avg_dqc;
wd_avg;wd_avg_dqc;
rain;rain_dqc
```

Columns are only present if the corresponding source column existed in the input Parquet file.

The time columns have one meaning for solar and meteorological variables, the one used in
INPE's files. They are copied from the input, so they are empty in the rows inserted to fill
gaps; if the input does not have them, they are computed from `timestamp` (UTC):

| Column | Meaning |
|--------|---------|
| `timestamp` | Full date and time |
| `year` | Year |
| `day` | Day of the **year** (1–366), not of the month |
| `min` | Minute of the **day** (0–1439), not of the hour |

### Example rows

```
acronym;timestamp;year;day;min;glo_avg;glo_avg_dqc;dir_avg;dir_avg_dqc;...
CPA;2018-12-01 00:00:00;2018.0;335.0;0.0;-0.366;599;-0.853;999;...
CPA;2018-12-01 14:50:00;2018.0;335.0;890.0;704.177;999;44.147;999;...
```

The first row is at night: `glo_avg` gets `599` because Alg3 needs `Sum ≥ 50 W/m²`.

## Validation Notebook (`validation.ipynb`)

Jupyter notebook for exploratory analysis of validated output:

- Reads one monthly output CSV; set its path in the `read_csv` cell
- Filters by date range
- Plots time series of any variable (e.g., `glo_avg`)
- **DQC heatmap**: 2D grid of days × time-of-day for each DQC column — blue cells = all algorithms passed (`999`, `099`, `009`), red cells = any other code (suspect or missing)
- Prints per-variable DQC distribution and data availability percentage

## Performance

- **DuckDB in-memory**: no intermediate files; pandas is used only to fill the time series and to compute the solar angles
- **Single-query validation**: both solar and meteo validations use a single `CREATE TABLE AS SELECT` with all algorithm `CASE` expressions evaluated in one pass
- **Per-station isolation**: each station uses its own DuckDB connection, closed after processing

### DuckDB settings (applied per station)

```python
SET memory_limit = '16GB'
SET threads = 4
SET preserve_insertion_order = false
```

## Troubleshooting

**`FileNotFoundError` for metadata CSVs** — the system looks in `data/metadata/` first, then falls back to the project root. Ensure `INPESONDA_stations.csv` and `INPESONDA_normais_climatology.csv` are in `data/metadata/`.

**Missing latitude/longitude after join** — the `acronym` in the Parquet file must match the `station` column in `INPESONDA_stations.csv` (case-insensitive, whitespace-trimmed).

**Memory issues** — reduce `N_ROWS` in `main.py` for testing.

## Code Style

The code follows PEP 8 (style and naming, lines up to 99), PEP 257 (docstrings) and
PEP 484 type hints in current syntax (`list[str]`, `str | None`, `type` aliases). The
rules are in `pyproject.toml` and are checked with [ruff](https://docs.astral.sh/ruff/):

```bash
uvx ruff check .     # style, names, docstrings, type hints
uvx ruff format .    # formatting
```

`data/DQC/legacy_validator_analise001.py` is a frozen snapshot and is left out.

## Dependencies

| Package | Purpose |
|---------|---------|
| `duckdb` | In-memory SQL engine for all data processing |
| `pandas` | Metadata files, time series filling and solar angle table |
| `numpy` | Numeric operations in solar angle calculations |
| `astral` | Solar elevation (→ zenith angle `azs` and `mu0`) |
| `timezonefinder` | Only for `data/DQC/legacy_validator_analise001.py` |
| `pyarrow` | Parquet file reading |
| `requests`, `py7zr` | Only for `data/DQC/fetch_sonda.py` |
| `matplotlib`, `pymupdf` | Only for the `data/DQC` figures and slides (`analysis` extra) |
| `pytest` | Tests |

## License

GNU General Public License v3.0 — see [LICENSE](LICENSE).

## Acknowledgments

- INPE (Instituto Nacional de Pesquisas Espaciais)
- SONDA (Sistema de Organização Nacional de Dados Ambientais)