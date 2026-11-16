# CIPO - Confirming Interplanetary Object Observatory

**CIPO** is a Python package for retrieving, parsing, and analyzing unconfirmed object data from the **Minor Planet Center's NEO Confirmation Page (NEOCP)** and **Possible Comet Confirmation Page (PCCP)**. It provides tools to calculate visibility windows, filter by altitude and duration criteria, and schedule observations for a given observatory.

## Features

- **Fetch MPC data** via Selenium with automatic caching to reduce network load
- **Parse ephemeris tables** robustly from MPC pages with fallback strategies for formatting variations
- **Filter objects** by minimum altitude and continuous visibility duration
- **Calculate observation windows** based on lunar phases (New Moon periods)
- **Plot visibility curves** for selected objects during dark-sky intervals
- **Support multiple object types**: NEOCP (NEOs) and PCCP (possible comets)
- **Observatory-centric**: Specify any MPC-registered observatory code (e.g., Y28 for OASI/Brazil)
- **Y28 coordinates**: OASI, Nova Itacuruba (approx. 8.7887° S, 38.6874° W),
  derived from the MPC observatory registry; longitude is east-positive in CIPO.

## Installation

### Requirements
- Python ≥ 3.13
- Dependencies automatically installed via `pip` or `uv`

### Setup

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd cipo
   ```

2. Install in development mode:
   ```bash
   uv pip install -e .
   ```
   Or with `pip`:
   ```bash
   pip install -e .
   ```

3. (Optional) Install development dependencies:
   ```bash
   uv pip install -r requirements-dev.txt
   ```

## Quick Start

See [FUNCTION_INDEX.md](FUNCTION_INDEX.md) for an alphabetized index of package
functions and methods, including internal helpers.

### Notebooks

Most runnable notebooks in `notebooks/` are documented in English. The
Portuguese-language version of the object-selection workflow is also available:

- `ranked_observable_objects.ipynb`: fetches and ranks candidates by visibility,
  magnitude, altitude, and duration.
- `observable_objects.ipynb`: selects objects manually or by an MPC V-magnitude
  limit, then plots all selected objects in unique groups of up to three.
- `objetos_observaveis_pt.ipynb`: versão em português do fluxo de seleção,
  consulta de efemérides e geração de gráficos.
- `observation_application.ipynb`: demonstrates the basic current-date workflow.
- `final_observatory_workflow.ipynb`: shows MPC acquisition, parsing, visibility
  filtering, and observing-window calculations.
- `visibility_analysis.ipynb` and `visibility_test.ipynb`: demonstrate analysis
  plots and site-specific observation windows.
- `mpc_candidate_exploration.ipynb` and `ephemeris_analysis.ipynb`: concise
  examples of the public CIPO APIs.

### Basic Usage: Analyze Visible Objects

```python
from cipo import analyze_ephemeris_objects

# Fetch and analyze unconfirmed objects visible from observatory Y28 (OASI, Brazil)
df = analyze_ephemeris_objects(
    obs_code='Y28',
    obj_type='NEOCP',
    altitude_min=10,      # Minimum 10° altitude
    duration_min=30,      # Minimum 30 minutes visible
    plot=True             # Display altitude curves
)

print(df[['Temp Desig', 'R.A.', 'Decl.', 'Max_Alt', 'Visible_Minutes']])
```

For a ranked candidate list, `get_prioritized_observable_objects` performs the
visibility analysis, magnitude/altitude filtering, and sorting in one call. It
uses today's UTC date by default and ranks higher altitude first, then brighter
magnitude, then longer visibility:

```python
from cipo import get_prioritized_observable_objects

ranked = get_prioritized_observable_objects(
    obs_code='Y28',
    obj_type='NEOCP',
    magnitude_max=18,
    altitude_min=10,
    duration_min=30,
)
print(ranked)
```

For a flexible observing list, `select_and_plot_objects` supports selecting
objects by an inclusive V-magnitude limit or by one or more temporary
designations. It fetches and parses MPC ephemerides once, then creates charts
with at most three distinct objects each. The notebook
`notebooks/observable_objects.ipynb` demonstrates both modes; magnitude
selection does not itself guarantee visibility.

For staged selection and presentation, use `select_candidate_objects` on the
ranked candidate table, then fetch the chosen ephemerides together with
`get_selected_object_ephemerides`, and pass them to `plot_selected_objects`.
Manual selection and numeric column conditions (for example `V <= 18` or
`Max_Alt >= 40`) are supported:

```python
from cipo import (
    get_prioritized_observable_objects,
    get_selected_object_ephemerides,
    plot_selected_objects,
    select_candidate_objects,
)

ranked = get_prioritized_observable_objects(
    obs_code="Y28",
    obj_type="NEOCP",
    magnitude_max=20,
    altitude_min=10,
    duration_min=30,
)
selected = select_candidate_objects(
    ranked,
    selection_mode="parameter",
    parameter="V",
    operator="<=",
    threshold=18,
)
ephemerides = get_selected_object_ephemerides(
    selected["Temp Desig"].tolist(),
    obs_code="Y28",
    obj_type="NEOCP",
)
figures = plot_selected_objects(ephemerides, obs_code="Y28", altitude_min=10)

manual_selection = select_candidate_objects(
    ranked,
    selection_mode="manual",
    object_names=ranked["Temp Desig"].head(2).tolist(),
)
```

`process_mpc_data` analyzes today's UTC date by default. The selected date must
have MPC rows; rows from the following UTC date are used only to complete
visibility windows crossing midnight. No other date is substituted if the MPC
has no ephemeris for the selected day. Pass `reference_date` to analyze another
date:

```python
from cipo import process_mpc_data

objects = process_mpc_data(
    interactive_mode=False,
)
```

### Interactive Mode

```python
from cipo import process_mpc_data

# Retrieve and enter interactive mode to inspect specific objects
df = process_mpc_data(
    obs_code='Y28',
    obj_type='NEOCP',
    interactive_mode=True
)
# User can then enter a provisional designation to view details
```

### Calculate Lunar Observation Windows

```python
from cipo import calculate_observation_windows

# Find New Moon observation windows (7 days before/after) for the next year
# OASI/Y28: WGS84 geodetic coordinates; west longitude is negative.
windows = calculate_observation_windows(
    latitude=-8.7887,   # OASI/Y28 geodetic latitude (degrees)
    longitude=-38.6874, # East-positive; MPC lists 321.3126° W
    start_year=2026,
    num_years=1
)

for start, new_moon, end in windows:
    print(
        f"Window: {start:%Y/%m/%d} to {end:%Y/%m/%d} "
        f"(New Moon: {new_moon:%Y/%m/%d})"
    )
```

### Date and time formatting

Dates shown in CIPO's observation-window labels and plot axes use
`YYYY/MM/DD` (year/month/day). MPC ephemeris input keeps the source format
`YYYY MM DD`, and APIs continue to return date or timestamp objects rather than
formatted strings where applicable. Ephemeris and plot times are UTC.

## Configuration

Edit [src/cipo/config.py](src/cipo/config.py) to customize default parameters:

```python
# User Configuration
OBS_CODE = 'Y28'                # Your observatory's MPC code
OBJ_TYPE = 'NEOCP'              # 'NEOCP' or 'PCCP'
ALTITUDE_MIN = 10               # Minimum altitude (degrees)
DURATION_MIN = 30               # Minimum duration (minutes)
SUN_ALT_LIMIT = -18             # Sun altitude for astronomical night
MAGNITUDE_MAX = 20.0            # Inclusive MPC V-magnitude selection limit

# Program Configuration
USE_CACHE = True                # Cache ephemeris locally
CACHE_DIR = "./cache"           # Cache directory
REQUESTS_TIMEOUT = 15           # Network timeout (seconds)
SELENIUM_IMPLICIT_WAIT = 10     # Browser implicit wait (seconds)
```

## Data Sources

- **Minor Planet Center** (https://minorplanetcenter.net/): NEOCP and PCCP confirmation pages
- **JPL Ephemeris (DE421)**: For lunar phase calculations (included in Skyfield)
- **Observatory Codes**: MPC-registered three-character codes (e.g., Y28, 500, 688)

## Module Overview

### `config.py`
Central configuration for observatory, observation criteria, and plotting parameters.

### `downloader.py`
- `fetch_mpc_data()`: Fetch ephemeris text via Selenium with caching
- `_download_mpc_table()`: Download summary table of unconfirmed objects
- `MPCDriver`: Singleton manager for ChromeDriver (headless browser)

### `parser.py`
- `parse_mpc_data()`: Extract ephemeris tables using position-based column parsing with fallback strategies

### `filter.py`
- `filter_visible_objects()`: Filter objects by altitude and duration criteria during astronomical night
  - Interpolates altitude and twilight crossings between MPC rows no more than
    two hours apart. `Visible_Minutes` is the summed duration of qualifying
    windows; `Window_Start_UTC` and `Window_End_UTC` describe the qualifying
    window with the highest altitude. These values are estimates limited by
    the cadence and precision of the MPC ephemeris table. When a reference UTC
    date is selected, windows must start on that date, but following-day MPC
    rows are included so a window crossing midnight is not truncated.

### `main.py`
High-level workflows:
- `analyze_ephemeris_objects()`: Fetch, parse, filter, and plot ephemeris data
- `get_prioritized_observable_objects()`: Fetch, filter, and rank observable
  candidates by altitude, magnitude, and visible duration
- `process_mpc_data()`: Visibility analysis with optional date filtering,
  plotting, and interactive inspection

### `visibility.py`
- `calculate_observation_windows()`: Identify New Moon observation windows for given location and year range

### `graphics.py`
Advanced plotting utilities (optional module for extended visualization):
- `plot_visibility_from_mpc()` and `plot_object_altitude()`: Generate altitude
  curves with Sun/Moon overlays. When MPC `Sun Alt` samples are present, the
  shaded astronomical-night interval uses those same samples and interpolated
  crossings as the visibility filter; Astropy is used for twilight only when
  MPC Sun-altitude data is unavailable.
- Coordinate conversion utilities (RA/Dec ↔ degrees)
- Manual astronomical altitude calculations

## Workflow: From Unconfirmed to Observable

1. **Retrieve unconfirmed objects**: `fetch_mpc_data(obs_code='Y28', obj_type='NEOCP')`
   - Uses Selenium to interact with MPC form
   - Caches results for reuse
   
2. **Parse ephemeris**: `parse_mpc_data(text)`
   - Extracts Date, UT, RA, Dec, altitude, magnitude for each object
   - Handles formatting variations
   
3. **Filter by visibility**: `filter_visible_objects(ephem_dict, altitude_min=10, time_min_minutes=30)`
   - Interpolates continuous visibility windows from MPC altitude and Sun-altitude samples
   - Removes rows during daylight or below altitude limit
   
4. **Display & analyze**: `analyze_ephemeris_objects(..., plot=True)`
   - Returns summary DataFrame
   - Plots altitude curves for selected night interval

## Key Scientific Assumptions

- **Time scale**: UTC throughout (MPC standard)
- **Coordinate frame**: J2000 equatorial (RA/Dec in ephemeris tables)
- **Astronomical night**: Sun below -18° altitude
- **Geodetic coordinates**: OASI/Y28 is approximately 8.7887° S, 38.6874° W,
  derived from the official MPC parallax factors and converted to WGS84 latitude.
- **Horizontal coordinates**: Altitude (0° = horizon, 90° = zenith) and azimuth computed in local frame
- **Refraction**: Not applied in altitude calculations (use Astropy for refined results)

## Caching Strategy

By default, CIPO caches ephemeris data to `./cache/` to reduce MPC server load:

```
cache/
├── ephem_NEOCP_Y28.pkl
└── ephem_PCCP_Y28.pkl
```

To refresh, delete the cache file or set `USE_CACHE=False` in config.

## Troubleshooting

### "No ephemeris available for today"
- Observatory code may not be registered with MPC or has no reported observations
- Check observatory code: https://minorplanetcenter.net/iau/lists/ObsCodes.html
- Try again later if the confirmation page has not received observations yet

### Chrome/Selenium errors
- Ensure Chrome/Chromium is installed: `google-chrome --version`
- Or install via webdriver-manager (automatic): `pip install webdriver-manager`

### Parsing failures
- MPC page layout may have changed; parser uses fallback strategies but may need updates
- Check raw page text: `text = fetch_mpc_data('NEOCP', 'Y28'); print(text[:1000])`

### Slow performance
- Enable caching (`USE_CACHE=True` in config)
- Increase `SELENIUM_IMPLICIT_WAIT` and `SELENIUM_PAGE_LOAD_WAIT` if page takes time to load

## Example: Complete Analysis

```python
from cipo import analyze_ephemeris_objects, calculate_observation_windows

# Get lunar observation windows for 2026
windows = calculate_observation_windows(-8.7887, -38.6874, 2026, 1)
print(f"Dark windows: {len(windows)}")

# Analyze visible objects during the first dark window
start, _, end = windows[0]
print(f"\nObjects visible during {start} to {end}:")

df = analyze_ephemeris_objects(
    obs_code='Y28',
    obj_type='NEOCP',
    altitude_min=20,
    duration_min=60,
    plot=True
)

if not df.empty:
    print("\nTop 5 highest-altitude objects:")
    print(df.nlargest(5, 'Max_Alt')[['Temp Desig', 'R.A.', 'Decl.', 'Max_Alt']])
else:
    print("No visible objects found.")
```

## Contributing

Contributions are welcome! Please:
1. Ensure all functions have docstrings
2. Add type hints
3. Run tests and validate against live MPC data
4. Update documentation if behavior changes

## License

[Add license information here]

## References

- Minor Planet Center: https://minorplanetcenter.net/
- Skyfield Astronomy Library: https://rhodesmill.org/skyfield/
- JPL Horizons System: https://ssd.jpl.nasa.gov/horizons/
- MPC Observatory Codes: https://minorplanetcenter.net/iau/lists/ObsCodes.html

## Authors

- **Lucas Correa de Souza** (lucascorreasouza@id.uff.br)
- **Mario De Pra** (depra@on.br)

## Citation

If you use CIPO in your research, please cite:

```
Correa de Souza, L., & De Pra, M. (2026). CIPO: Confirming Interplanetary Object Observatory. 
https://github.com/[repository]
```

---

**Last updated**: 2026-09-01  
**Version**: 0.1.0
