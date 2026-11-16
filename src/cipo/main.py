"""High-level workflows for retrieving and analyzing MPC ephemerides."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from math import isfinite

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy import units as u
from astropy.coordinates import AltAz, EarthLocation, SkyCoord
from astropy.time import Time

from .config import (
    DEFAULT_ALT_MIN,
    DEFAULT_DUR_MIN,
    DEFAULT_MAGNITUDE_MAX,
    DEFAULT_OBJ_TYPE,
    DEFAULT_OBS_CODE,
)
from .downloader import _download_mpc_table, _get_mpc_url, fetch_mpc_data  # noqa: F401
from .filter import _filter_ephemerides_by_date, filter_visible_objects
from .graphics import (
    _plot_object_altitude_group,
    get_object_ephemeris,
    plot_object_altitude,
    plot_visibility_from_mpc,
)
from .parser import get_mpc_ephemeris_max_date, parse_mpc_data
from .visibility import calculate_oasi_observation_windows


def get_mpc_ephemeris_max_date_for_observatory(
    obs_code=DEFAULT_OBS_CODE,
    obj_type=DEFAULT_OBJ_TYPE,
    use_cache=False,
):
    """Fetch MPC ephemerides and return their latest available UTC date."""
    text = fetch_mpc_data(obj_type, obs_code, use_cache=use_cache)
    return get_mpc_ephemeris_max_date(text)


def get_oasi_observation_windows(
    reference_date=None,
    obs_code=DEFAULT_OBS_CODE,
    obj_type=DEFAULT_OBJ_TYPE,
    num_windows=2,
    use_cache=False,
):
    """Return upcoming OASI windows that fit within MPC availability.

    The windows are selected from ``reference_date`` onward and are limited to
    ``num_windows`` results. A window is eligible only when its end date is not
    later than the latest date returned by the MPC.
    """
    reference_date = reference_date or pd.Timestamp.utcnow().date()
    if hasattr(reference_date, 'date'):
        reference_date = reference_date.date()

    max_date = get_mpc_ephemeris_max_date_for_observatory(
        obs_code=obs_code,
        obj_type=obj_type,
        use_cache=use_cache,
    )
    if max_date is None:
        return []

    windows = calculate_oasi_observation_windows(reference_date.year, 2)
    return [
        window for window in windows
        if window['end_date'] >= reference_date and window['end_date'] <= max_date
    ][:num_windows]


def analyze_ephemeris_objects(
    obs_code=DEFAULT_OBS_CODE,
    obj_type=DEFAULT_OBJ_TYPE,
    altitude_min=DEFAULT_ALT_MIN,
    duration_min=DEFAULT_DUR_MIN,
    plot=True,
    plot_all=False,
    show_object_names=False,
    use_cache=False,
    print_visible=True,
    reference_date=None,
):
    """Retrieve, filter, and optionally plot MPC ephemerides.

    Args:
        reference_date: Optional UTC calendar date. When provided, visibility
            windows must start on that date; following-day MPC rows can complete
            a window that crosses UTC midnight. Plots remain limited to the
            requested date.
    """
    text = fetch_mpc_data(obj_type, obs_code, use_cache=False)
    if not text:
        return pd.DataFrame()

    ephem_dict = parse_mpc_data(text)
    if not ephem_dict:
        print("No ephemeris data could be parsed.")
        return pd.DataFrame()

    plot_ephem_dict = _filter_ephemerides_by_date(ephem_dict, reference_date)
    if not plot_ephem_dict:
        print(f"No MPC ephemeris rows are available for {pd.Timestamp(reference_date).date()}.")
        return pd.DataFrame()

    df_visible = filter_visible_objects(
        ephem_dict,
        altitude_min,
        duration_min,
        reference_date=reference_date,
    )
    if df_visible.empty and not (plot and plot_all):
        print("No visible objects found with the current criteria.")
        return df_visible

    df_visible = df_visible[df_visible['Visible_Minutes'] > 0]
    if df_visible.empty and not (plot and plot_all):
        print("No objects meet the minimum duration requirement.")
        return df_visible

    if not df_visible.empty:
        df_visible = df_visible.sort_values('Max_Alt', ascending=False)

    if not df_visible.empty and print_visible:
        print("\n=== VISIBLE OBJECTS (duration > 0) ===")
        columns = [
            'Temp Desig', 'R.A.', 'Decl.', 'V', 'Visible_Minutes',
            'Max_Alt', 'Max_Alt_Time_UTC',
        ]
        print(df_visible[columns].to_string(index=False))

    if plot:
        plot_visibility_from_mpc(
            obs_code=obs_code,
            obj_type=obj_type,
            alt_min=altitude_min,
            dur_min=duration_min,
            plot_legend=False,
            show_object_names=show_object_names,
            plot_sun_moon=True,
            start_hour=0,
            n_hours=24,
            step_minutes=10,
            plot_all=plot_all,
            ephem_dict=plot_ephem_dict,
            night_ephem_dict=ephem_dict,
        )

    return df_visible


def get_prioritized_observable_objects(
    obs_code=DEFAULT_OBS_CODE,
    obj_type=DEFAULT_OBJ_TYPE,
    magnitude_max=18.0,
    altitude_min=10.0,
    duration_min=DEFAULT_DUR_MIN,
    reference_date=None,
):
    """Fetch and rank objects that meet visibility, magnitude, and altitude limits.

    The result includes only objects with ``V <= magnitude_max``, maximum
    altitude strictly greater than ``altitude_min``, and a visibility window
    of at least ``duration_min`` minutes during astronomical night. Candidates
    are ordered by maximum altitude (descending), magnitude (ascending), and
    visible duration (descending). The default date is today in UTC.

    Args:
        obs_code: Active MPC observatory code.
        obj_type: MPC confirmation page, either ``NEOCP`` or ``PCCP``.
        magnitude_max: Inclusive upper limit for the MPC V magnitude.
        altitude_min: Strict lower limit for maximum object altitude, in degrees.
        duration_min: Minimum visibility-window duration, in minutes.
        reference_date: UTC calendar date on which a visibility window must
            start. Following-day rows may complete a window across midnight.
            Defaults to today in UTC.

    Returns:
        pandas.DataFrame: Ranked candidates with a one-based ``Prioridade``
        column. An empty result preserves the visibility-analysis columns.
    """
    if reference_date is None:
        reference_date = pd.Timestamp.now(tz="UTC").date()

    visible_objects = analyze_ephemeris_objects(
        obs_code=obs_code,
        obj_type=obj_type,
        altitude_min=altitude_min,
        duration_min=duration_min,
        plot=False,
        print_visible=False,
        reference_date=reference_date,
    )
    if visible_objects.empty:
        empty_result = visible_objects.copy()
        empty_result.insert(0, "Prioridade", pd.Series(dtype="int64"))
        return empty_result

    ranked_objects = visible_objects.copy()
    for column in ("V", "Max_Alt", "Visible_Minutes"):
        ranked_objects[column] = pd.to_numeric(ranked_objects[column], errors="coerce")

    eligible = (
        (ranked_objects["V"] <= magnitude_max)
        & (ranked_objects["Max_Alt"] > altitude_min)
    )
    ranked_objects = ranked_objects.loc[eligible].copy()
    ranked_objects = ranked_objects.sort_values(
        by=["Max_Alt", "V", "Visible_Minutes"],
        ascending=[False, True, False],
        kind="stable",
    ).reset_index(drop=True)
    ranked_objects.insert(
        0,
        "Prioridade",
        range(1, len(ranked_objects) + 1),
    )
    return ranked_objects


def select_and_plot_objects(
    selection_mode: str = "magnitude",
    object_names: Sequence[str] | str | None = None,
    magnitude_max: float = DEFAULT_MAGNITUDE_MAX,
    obs_code: str = DEFAULT_OBS_CODE,
    obj_type: str = DEFAULT_OBJ_TYPE,
    reference_date: date | datetime | str | None = None,
    altitude_min: float = DEFAULT_ALT_MIN,
    use_cache: bool = False,
    step_minutes: int = 10,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame], list[plt.Figure]]:
    """Select MPC objects by magnitude or designation and plot them in groups.

    The MPC response is fetched and parsed once. Magnitude selection includes
    objects whose first available MPC ``V`` value is at most ``magnitude_max``.
    Manual selection preserves the supplied designation order. Each object is
    plotted exactly once, in charts containing no more than three objects.

    Args:
        selection_mode: ``"magnitude"`` or ``"manual"``.
        object_names: Designation or sequence of designations for manual mode.
            A comma-separated string is also accepted.
        magnitude_max: Inclusive MPC V-magnitude limit for magnitude mode.
        obs_code: MPC observatory code.
        obj_type: MPC confirmation page, either ``"NEOCP"`` or ``"PCCP"``.
        reference_date: UTC date to display; defaults to today's UTC date.
        altitude_min: Altitude threshold shown on the charts, in degrees.
        use_cache: Whether to use the downloader cache.
        step_minutes: Time interval for chart calculations, in minutes.

    Returns:
        A tuple containing the selection table (designation and V magnitude),
        selected MPC ephemerides keyed by designation, and generated figures.

    Raises:
        ValueError: If the mode, magnitude limit, or manual selection is invalid,
            or if the MPC response contains no parseable ephemerides.
        KeyError: If a manually requested designation is absent from the MPC
            response.
    """
    mode = str(selection_mode).strip().lower()
    if mode not in {"magnitude", "manual"}:
        raise ValueError("selection_mode must be 'magnitude' or 'manual'.")

    text = fetch_mpc_data(obj_type, obs_code, use_cache=use_cache)
    if not text:
        raise ValueError("The MPC ephemeris request returned no data.")
    ephemerides = parse_mpc_data(text)
    if not ephemerides:
        raise ValueError("No ephemerides could be parsed from the MPC response.")

    available = {
        str(name).strip().upper(): (name, dataframe)
        for name, dataframe in ephemerides.items()
    }
    if mode == "manual":
        if isinstance(object_names, str):
            requested_names = object_names.split(",")
        elif object_names is not None:
            requested_names = list(object_names)
        else:
            requested_names = []
        requested_names = [str(name).strip() for name in requested_names if str(name).strip()]
        if not requested_names:
            raise ValueError(
                "Provide at least one object designation in manual mode."
            )

        selected = []
        seen = set()
        missing = []
        for requested_name in requested_names:
            normalized = requested_name.upper()
            if normalized in seen:
                continue
            seen.add(normalized)
            if normalized not in available:
                missing.append(requested_name)
            else:
                selected.append(available[normalized])
        if missing:
            raise KeyError(
                "Objects not found in the MPC ephemeris response: "
                + ", ".join(missing)
            )
    else:
        try:
            magnitude_max = float(magnitude_max)
        except (TypeError, ValueError) as error:
            raise ValueError("magnitude_max must be a finite number.") from error
        if not isfinite(magnitude_max):
            raise ValueError("magnitude_max must be a finite number.")

        selected = []
        for name, dataframe in ephemerides.items():
            if dataframe.empty or "V" not in dataframe.columns:
                continue
            magnitude = pd.to_numeric(dataframe["V"], errors="coerce").dropna()
            if not magnitude.empty and magnitude.iloc[0] <= magnitude_max:
                selected.append((name, dataframe))
        selected.sort(
            key=lambda item: (
                float(pd.to_numeric(item[1]["V"], errors="coerce").dropna().iloc[0]),
                str(item[0]).upper(),
            )
        )

    selection = pd.DataFrame([
        {
            "Temp Desig": name,
            "V": (
                pd.to_numeric(dataframe["V"], errors="coerce").dropna().iloc[0]
                if "V" in dataframe.columns
                and not pd.to_numeric(dataframe["V"], errors="coerce").dropna().empty
                else float("nan")
            ),
        }
        for name, dataframe in selected
    ], columns=["Temp Desig", "V"])
    selected_ephemerides = {
        name: dataframe.copy()
        for name, dataframe in selected
    }
    figures = plot_selected_objects(
        selected_ephemerides,
        obs_code=obs_code,
        reference_date=reference_date,
        altitude_min=altitude_min,
        step_minutes=step_minutes,
    )
    return selection, selected_ephemerides, figures


def select_candidate_objects(
    candidates: pd.DataFrame,
    selection_mode: str,
    object_names: Sequence[str] | str | None = None,
    parameter: str | None = None,
    operator: str = "<=",
    threshold: float | None = None,
) -> pd.DataFrame:
    """Select rows from a visibility-filtered candidate table.

    Manual selection follows the requested designation order. Parameter
    selection compares a numeric candidate-table column with a threshold.
    """
    if not isinstance(candidates, pd.DataFrame):
        raise ValueError("candidates must be a pandas DataFrame.")
    if candidates.empty and "Temp Desig" not in candidates:
        return candidates.copy()
    if "Temp Desig" not in candidates:
        raise ValueError("candidates must be a DataFrame with a 'Temp Desig' column.")

    mode = str(selection_mode).strip().lower()
    if mode == "manual":
        if isinstance(object_names, str):
            requested = object_names.split(",")
        elif object_names is not None:
            requested = list(object_names)
        else:
            requested = []
        requested = [str(name).strip() for name in requested if str(name).strip()]
        if not requested:
            raise ValueError("Provide at least one designation for manual selection.")

        by_name = {}
        for index, value in candidates["Temp Desig"].items():
            by_name.setdefault(str(value).strip().upper(), index)
        selected_indices = []
        missing = []
        seen = set()
        for name in requested:
            normalized = name.upper()
            if normalized in seen:
                continue
            seen.add(normalized)
            if normalized not in by_name:
                missing.append(name)
            else:
                selected_indices.append(by_name[normalized])
        if missing:
            raise KeyError(
                "Designations are not present in the filtered candidate table: "
                + ", ".join(missing)
            )
        return candidates.loc[selected_indices].copy().reset_index(drop=True)

    if mode != "parameter":
        raise ValueError("selection_mode must be 'manual' or 'parameter'.")
    if not parameter or parameter not in candidates.columns:
        raise ValueError(
            f"parameter must name a column in candidates; available columns: "
            f"{', '.join(map(str, candidates.columns))}."
        )
    if operator not in {"<", "<=", ">", ">=", "=="}:
        raise ValueError("operator must be one of '<', '<=', '>', '>=', or '=='.")
    try:
        numeric_threshold = float(threshold)
    except (TypeError, ValueError) as error:
        raise ValueError("threshold must be a finite number.") from error
    if not isfinite(numeric_threshold):
        raise ValueError("threshold must be a finite number.")

    numeric_values = pd.to_numeric(candidates[parameter], errors="coerce")
    comparisons = {
        "<": numeric_values.lt,
        "<=": numeric_values.le,
        ">": numeric_values.gt,
        ">=": numeric_values.ge,
        "==": numeric_values.eq,
    }
    return candidates.loc[comparisons[operator](numeric_threshold)].copy().reset_index(drop=True)


def get_selected_object_ephemerides(
    object_names: Sequence[str] | str,
    obs_code: str = DEFAULT_OBS_CODE,
    obj_type: str = DEFAULT_OBJ_TYPE,
    use_cache: bool = False,
) -> dict[str, pd.DataFrame]:
    """Fetch one MPC response and return ephemerides for selected designations."""
    if isinstance(object_names, str):
        requested_names = object_names.split(",")
    else:
        requested_names = list(object_names)
    requested_names = [str(name).strip() for name in requested_names if str(name).strip()]
    if not requested_names:
        return {}

    text = fetch_mpc_data(obj_type, obs_code, use_cache=use_cache)
    if not text:
        raise ValueError("The MPC ephemeris request returned no data.")
    parsed = parse_mpc_data(text)
    if not parsed:
        raise ValueError("No ephemerides could be parsed from the MPC response.")

    by_name = {
        str(name).strip().upper(): (name, dataframe)
        for name, dataframe in parsed.items()
    }
    selected = {}
    missing = []
    seen = set()
    for requested_name in requested_names:
        normalized = requested_name.upper()
        if normalized in seen:
            continue
        seen.add(normalized)
        result = by_name.get(normalized)
        if result is None:
            missing.append(requested_name)
        else:
            name, dataframe = result
            selected[name] = dataframe.copy()
    if missing:
        raise KeyError(
            "Objects not found in the MPC ephemeris response: "
            + ", ".join(missing)
        )
    return selected


def plot_selected_objects(
    ephemerides: Mapping[str, pd.DataFrame],
    obs_code: str = DEFAULT_OBS_CODE,
    reference_date: date | datetime | str | None = None,
    altitude_min: float = DEFAULT_ALT_MIN,
    step_minutes: int = 10,
) -> list[plt.Figure]:
    """Plot each selected object once in charts of up to three objects.

    Astronomical-night bounds are calculated from the Sun's altitude at the
    configured observatory, independently of the selected objects' MPC samples.
    """
    if not isinstance(ephemerides, Mapping):
        raise ValueError("ephemerides must map object designations to DataFrames.")
    items = list(ephemerides.items())
    figures = []
    for offset in range(0, len(items), 3):
        group = items[offset:offset + 3]
        figures.append(
            _plot_object_altitude_group(
                dict(group),
                obs_code=obs_code,
                reference_date=reference_date,
                altitude_min=altitude_min,
                step_minutes=step_minutes,
            )
        )
    return figures


def _extract_constant_coordinates(df_obj):
    """Extract the fixed RA/Dec represented by an MPC ephemeris row."""
    ra_tokens = str(df_obj['R.A. (J2000)'].iloc[0]).split()
    dec_tokens = str(df_obj['Decl'].iloc[0]).split()
    if len(ra_tokens) >= 3 and len(dec_tokens) >= 3:
        ra_parts = ra_tokens[:3]
        dec_parts = dec_tokens[:3]
    elif len(ra_tokens) >= 4 and len(dec_tokens) >= 2:
        ra_parts = ra_tokens[:3]
        dec_parts = [ra_tokens[3], *dec_tokens[:2]]
    else:
        return None

    try:
        ra = float(ra_parts[0]) + float(ra_parts[1]) / 60 + float(ra_parts[2]) / 3600
        sign = -1 if dec_parts[0].startswith('-') else 1
        degrees = abs(float(dec_parts[0])) + float(dec_parts[1]) / 60 + float(dec_parts[2]) / 3600
        return ra, sign * degrees
    except (TypeError, ValueError):
        return None


def process_mpc_data(
    obs_code=DEFAULT_OBS_CODE,
    obj_type=DEFAULT_OBJ_TYPE,
    interactive_mode=True,
    print_visible=True,
    reference_date=None,
    plot=False,
):
    """Run visibility analysis for today's UTC date by default.

    Args:
        obs_code: MPC observatory code used to retrieve ephemerides.
        obj_type: MPC confirmation page, either NEOCP or PCCP.
        interactive_mode: Prompt for object details when enabled.
        print_visible: Print the summary table when enabled.
        reference_date: UTC calendar date to analyze. Defaults to today in UTC.
        plot: Display the visibility plot when enabled.
    """
    if reference_date is None:
        reference_date = pd.Timestamp.now(tz="UTC").date()

    df_visible = analyze_ephemeris_objects(
        obs_code=obs_code,
        obj_type=obj_type,
        altitude_min=DEFAULT_ALT_MIN,
        duration_min=DEFAULT_DUR_MIN,
        plot=plot,
        print_visible=print_visible,
        reference_date=reference_date,
    )
    if df_visible.empty:
        return df_visible

    if interactive_mode:
        print("\n--- Interactive mode ---")
        while True:
            target = input("Enter 'Temp Desig' to see details (or '0' to exit): ").strip()
            if target == '0':
                break
            obj_row = df_visible[df_visible['Temp Desig'] == target]
            if not obj_row.empty:
                print(obj_row.iloc[0].to_string())
            else:
                print(f"Object '{target}' not found in the visible list.")

    return df_visible
