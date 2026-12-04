# CIPO

### Confirming Interplanetary Object Observatory

CIPO is a Python package for retrieving and analyzing provisional targets from the
[Minor Planet Center](https://minorplanetcenter.net/) (MPC). It supports the
**NEO Confirmation Page (NEOCP)** and **Possible Comet Confirmation Page (PCCP)**,
with observatory-aware visibility calculations, candidate ranking, and altitude
charts.

> [!IMPORTANT]
> CIPO handles unconfirmed objects. Temporary designations are identifiers, not
> final MPC classifications or confirmed orbits. Treat ephemerides and visibility
> estimates as planning data and verify targets with authoritative MPC services
> before observing.

---

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Candidate Workflows](#candidate-workflows)
- [Observing Windows](#observing-windows)
- [Notebooks](#notebooks)
- [Configuration](#configuration)
- [Data and Scientific Assumptions](#data-and-scientific-assumptions)
- [Caching](#caching)
- [Troubleshooting](#troubleshooting)
- [Project Structure](#project-structure)
- [Contributing](#contributing)
- [References](#references)
- [Authors](#authors)

---

## Features

- Retrieve NEOCP or PCCP ephemerides for an MPC observatory code
- Cache ephemerides locally to reduce requests to MPC
- Parse provisional ephemeris tables with fixed-width-column and fallback strategies
- Calculate altitude, astronomical-night, and continuous visibility intervals
- Filter candidates by altitude, duration, magnitude, and UTC date
- Rank candidates by maximum altitude, brightness, and visibility duration
- Select candidates manually or by numeric conditions
- Plot individual or grouped object-altitude curves with Sun and Moon context
- Calculate lunar dark-sky windows for a geographic observing site

## Requirements

- Python 3.13 or newer
- Google Chrome or Chromium for Selenium-based MPC retrieval
- Network access to the Minor Planet Center
- A valid three-character or numeric MPC observatory code

## Installation

Clone the repository and enter the project directory:

```bash
git clone https://github.com/LucasFloyd314/cipo.git
cd cipo
```

### Recommended: uv

```bash
uv sync
```

For the development environment:

```bash
uv sync --extra dev
```

### Alternative: pip

```bash
python -m pip install -e .
```

For notebook support:

```bash
python -m pip install -e ".[dev]"
```

---

## Quick Start

Analyze today's MPC candidates for OASI (MPC observatory code `Y28`):

```python
from cipo import analyze_ephemeris_objects

visible = analyze_ephemeris_objects(
    obs_code="Y28",
    obj_type="NEOCP",
    altitude_min=10,
    duration_min=30,
    plot=True,
)

print(
    visible[
        [
            "Temp Desig",
            "R.A.",
            "Decl.",
            "V",
            "Max_Alt",
            "Visible_Minutes",
        ]
    ]
)
```

The result is a pandas `DataFrame`. An empty result may mean that no ephemeris
was available, no object met the filters, or the selected date was not present
in the MPC response.

## Candidate Workflows

### Rank candidate objects

This workflow applies magnitude and visibility filters and sorts the remaining
candidates:

```python
from cipo import get_prioritized_observable_objects

candidates = get_prioritized_observable_objects(
    obs_code="Y28",
    obj_type="NEOCP",
    magnitude_max=18,
    altitude_min=10,
    duration_min=30,
)

print(candidates)
```

By default, the candidate date is the current UTC date. The ranking priority is:

1. Maximum altitude, descending
2. V magnitude, ascending
3. Visible duration, descending

### Select candidates and plot them

Candidates can be selected by an exact temporary designation or by a numeric
column condition:

```python
from cipo import (
    get_prioritized_observable_objects,
    get_selected_object_ephemerides,
    plot_selected_objects,
    select_candidate_objects,
)

candidates = get_prioritized_observable_objects(
    obs_code="Y28",
    obj_type="NEOCP",
    magnitude_max=20,
    altitude_min=10,
    duration_min=30,
)

selected = select_candidate_objects(
    candidates,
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

figures = plot_selected_objects(
    ephemerides,
    obs_code="Y28",
    altitude_min=10,
)
```

For manual selection:

```python
selected = select_candidate_objects(
    candidates,
    selection_mode="manual",
    object_names=candidates["Temp Desig"].head(2).tolist(),
)
```

`select_and_plot_objects` provides a convenience wrapper for magnitude or
designation selection:

```python
from cipo import select_and_plot_objects

ephemerides, figures = select_and_plot_objects(
    obs_code="Y28",
    obj_type="NEOCP",
    magnitude_max=18,
)
```

Magnitude selection alone does not guarantee visibility.

### Inspect a specific UTC date

```python
from datetime import date
from cipo import process_mpc_data

objects = process_mpc_data(
    obs_code="Y28",
    obj_type="NEOCP",
    reference_date=date(2026, 12, 4),
    interactive_mode=False,
)
```

If `reference_date` is omitted, CIPO uses the current UTC date. Windows must
start on the selected UTC date, but MPC rows from the following UTC date may be
used to complete a visibility window that crosses midnight.

---

## Observing Windows

Calculate dark-sky windows around new moons for a geographic observing site:

```python
from cipo import calculate_observation_windows

windows = calculate_observation_windows(
    latitude=-8.7887,
    longitude=-38.6874,
    start_year=2026,
    num_years=1,
)

for start, new_moon, end in windows:
    print(
        f"Window: {start:%Y/%m/%d} to {end:%Y/%m/%d}; "
        f"new moon: {new_moon:%Y/%m/%d}"
    )
```

For longitude, CIPO follows the east-positive convention: OASI/Y28 uses
`38.6874° W` as `-38.6874`.

---

## Notebooks

The [notebooks](notebooks/) directory contains executable examples:

| Notebook | Purpose |
| --- | --- |
| [observable_objects.ipynb](notebooks/observable_objects.ipynb) | Magnitude-based selection, candidate ranking, and grouped plots |
| [objetos_observaveis_pt.ipynb](notebooks/objetos_observaveis_pt.ipynb) | Portuguese version of the candidate-selection workflow |
| [visibility_test.ipynb](notebooks/visibility_test.ipynb) | Site-specific visibility testing |

Notebook parameters are not hidden in source modules. Most examples expose the
observatory code, object-page type, altitude limit, duration, and date near the
top of the notebook.

A complete alphabetical API index is available in
[FUNCTION_INDEX.md](FUNCTION_INDEX.md).

---

## Configuration

The central defaults are in [src/cipo/config.py](src/cipo/config.py):

```python
# Site and candidate defaults
OBS_CODE = "Y28"
OBJ_TYPE = "NEOCP"
ALTITUDE_MIN = 10
DURATION_MIN = 30
SUN_ALT_LIMIT = -18
MAGNITUDE_MAX = 20.0

# Network and cache defaults
USE_CACHE = True
CACHE_DIR = "./cache"
REQUESTS_TIMEOUT = 15
SELENIUM_IMPLICIT_WAIT = 10
SELENIUM_PAGE_LOAD_WAIT = 15
```

You can pass observatory and filtering parameters directly to public functions
instead of editing the module.

## Data and Scientific Assumptions

- **Source:** the MPC NEOCP/PCCP confirmation pages
- **Time scale:** UTC for ephemerides and visibility calculations
- **Equatorial frame:** J2000 right ascension and declination
- **Horizontal frame:** local altitude and azimuth
- **Astronomical night:** Sun altitude below `-18°`
- **Refraction:** not applied by CIPO's core altitude calculations
- **Observatory coordinates:** Y28/OASI is approximately `-8.7887°` latitude and
  `-38.6874°` longitude in the WGS84 geodetic system
- **Altitude interpolation:** MPC rows are interpolated where appropriate; results
  are estimates limited by ephemeris cadence and source precision
- **Window duration:** summed qualifying minutes across separate continuous
  visibility intervals
- **Date format:** labels and plot axes use `YYYY/MM/DD`; MPC input remains
  `YYYY MM DD`

The MPC ephemerides describe unconfirmed targets. CIPO does not turn a
temporary designation into a confirmed designation, object type, or orbital
classification.

## Caching

Caching is enabled by default and stores ephemerides below `CACHE_DIR`:

```text
cache/
├── ephem_NEOCP_Y28.pkl
└── ephem_PCCP_Y28.pkl
```

To disable caching for one workflow, use `use_cache=False` where supported.
To refresh cached data manually, delete the relevant file or set:

```python
USE_CACHE = False
```

---

## Troubleshooting

### No ephemeris is available

- Verify that the MPC observatory code exists and is valid.
- Try the opposite confirmation-page type: `NEOCP` or `PCCP`.
- The selected UTC date may not have MPC rows yet.
- An MPC update or network request may still be in progress.

The MPC observatory-code registry is available at:
<https://minorplanetcenter.net/iau/lists/ObsCodes.html>

### Selenium or Chrome fails

Confirm that Chrome or Chromium is installed:

```bash
google-chrome --version
```

You can increase browser wait times in [src/cipo/config.py](src/cipo/config.py),
but this may not resolve a missing browser or network restriction.

### MPC parsing fails

- MPC table markup or fixed-width formatting may have changed.
- Check the raw response from `fetch_mpc_data()` before filtering.
- Add or update fixture-backed tests when changing the parser.

```python
from cipo import fetch_mpc_data

text = fetch_mpc_data("NEOCP", "Y28")
print(text[:1000] if text else "No data")
```

### Live requests are slow

- Keep `USE_CACHE=True` unless fresh data is required.
- Avoid repeated calls from loops or notebooks.
- Check the Selenium page-load and implicit-wait settings.

## Project Structure

```text
cipo/
├── src/cipo/
│   ├── config.py       # Defaults and observatory settings
│   ├── downloader.py   # MPC retrieval and Selenium cache
│   ├── parser.py       # Ephemeris text parsing
│   ├── filter.py       # Visibility and date filtering
│   ├── graphics.py     # Altitude and ephemeris plots
│   ├── visibility.py   # Lunar and observing-window calculations
│   └── main.py         # High-level public workflows
├── notebooks/          # Reproducible examples
├── pyproject.toml      # Package metadata and dependencies
└── FUNCTION_INDEX.md   # Alphabetical API index
```

## Contributing

Contributions are welcome. For code changes:

1. Keep I/O separate from parsing and visibility calculations.
2. Preserve UTC and east-positive longitude assumptions.
3. Add clear type hints and public API docstrings.
4. Use fixture-backed tests for MPC parsing and date boundaries.
5. Update [FUNCTION_INDEX.md](FUNCTION_INDEX.md) when public functions change.
6. Validate notebooks as JSON and rerun representative cells.

## References

- [Minor Planet Center](https://minorplanetcenter.net/)
- [MPC Observatory Codes](https://minorplanetcenter.net/iau/lists/ObsCodes.html)
- [Skyfield](https://rhodesmill.org/skyfield/)
- [Astropy](https://www.astropy.org/)
- [JPL Horizons](https://ssd.jpl.nasa.gov/horizons/)

## Authors

- **Lucas Correa de Souza** — <lucascorreasouza@id.uff.br>
- **Mario De Pra** — <depra@on.br>

## Citation

If CIPO contributes to your research, please cite:

```text
Correa de Souza, L., & De Pra, M. (2026).
CIPO: Confirming Interplanetary Object Observatory.
https://github.com/LucasFloyd314/cipo
```

---

**Version:** 0.1.1
