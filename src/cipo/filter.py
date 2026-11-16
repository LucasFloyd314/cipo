from __future__ import annotations

import pandas as pd

from .config import DEFAULT_ALT_MIN, DEFAULT_DUR_MIN, SUN_ALT_LIMIT


def _normalize_visibility_dataframe(df):
    """Prepare a parsed MPC DataFrame for visibility checks."""
    if df is None or df.empty:
        return pd.DataFrame()

    df_proc = df.copy()
    if 'Date' in df_proc.columns and 'UT' in df_proc.columns:
        date_values = pd.to_datetime(
            df_proc['Date'].astype(str).str.strip(),
            format='%Y %m %d',
            errors='coerce',
        )
        ut_values = df_proc['UT'].astype(str).str.strip().str.replace('*', '', regex=False)
        hour_only = ut_values.str.fullmatch(r'\d{1,2}')
        hhmm = ut_values.str.fullmatch(r'\d{3,4}')
        decimal_hour = ut_values.str.fullmatch(r'\d{1,2}\.\d+')
        time_offsets = pd.Series(pd.NaT, index=df_proc.index, dtype='timedelta64[ns]')

        whole_hours = pd.to_numeric(ut_values[hour_only], errors='coerce')
        valid_hours = whole_hours.between(0, 23)
        time_offsets.loc[whole_hours.index[valid_hours]] = pd.to_timedelta(
            whole_hours.loc[valid_hours],
            unit='h',
        )

        hhmm_values = ut_values[hhmm].str.zfill(4)
        hhmm_hours = pd.to_numeric(hhmm_values.str[:2], errors='coerce')
        hhmm_minutes = pd.to_numeric(hhmm_values.str[2:], errors='coerce')
        valid_hhmm = hhmm_hours.le(23) & hhmm_minutes.le(59)
        hhmm_index = hhmm_values.index[valid_hhmm]
        time_offsets.loc[hhmm_index] = pd.to_timedelta(
            hhmm_hours.loc[hhmm_index] * 60 + hhmm_minutes.loc[hhmm_index],
            unit='m',
        )

        fractional_hours = pd.to_numeric(ut_values[decimal_hour], errors='coerce')
        valid_fractional_hours = fractional_hours.ge(0) & fractional_hours.lt(24)
        fractional_index = fractional_hours.index[valid_fractional_hours]
        time_offsets.loc[fractional_index] = pd.to_timedelta(
            fractional_hours.loc[fractional_index],
            unit='h',
        )

        df_proc['Datetime_UTC'] = date_values + time_offsets
    else:
        df_proc['Datetime_UTC'] = pd.NaT

    if 'Object Alt' in df_proc.columns:
        df_proc['Object Alt'] = pd.to_numeric(df_proc['Object Alt'], errors='coerce')
    if 'Sun Alt' in df_proc.columns:
        df_proc['Sun Alt'] = pd.to_numeric(df_proc['Sun Alt'], errors='coerce')

    required = ['Datetime_UTC', 'R.A. (J2000)', 'Decl', 'V']
    if 'Object Alt' not in df_proc.columns:
        required.append('Object Alt')
    if 'Sun Alt' not in df_proc.columns:
        required.append('Sun Alt')

    df_proc = df_proc.dropna(subset=[col for col in required if col in df_proc.columns])
    return df_proc


def _normalize_reference_date(reference_date):
    """Return a UTC-midnight timestamp for a reference calendar date."""
    if reference_date is None:
        return None

    timestamp = pd.Timestamp(reference_date)
    if pd.isna(timestamp):
        raise ValueError("reference_date must be a valid date or datetime")
    if timestamp.tzinfo is not None:
        timestamp = timestamp.tz_convert("UTC").tz_localize(None)
    return timestamp.normalize()


def _filter_ephemerides_by_date(
    ephem_dict,
    reference_date,
    include_following_day=False,
):
    """Keep MPC rows from a UTC date, optionally including the following day."""
    if reference_date is None:
        return ephem_dict

    timestamp = _normalize_reference_date(reference_date)
    date_labels = {timestamp.strftime("%Y %m %d")}
    if include_following_day:
        date_labels.add(
            (timestamp + pd.Timedelta(days=1)).strftime("%Y %m %d")
        )

    selected = {}
    for object_name, dataframe in ephem_dict.items():
        if dataframe is None or dataframe.empty or "Date" not in dataframe.columns:
            continue
        matching_rows = dataframe.loc[
            dataframe["Date"].astype(str).str.strip().isin(date_labels)
        ].copy()
        if not matching_rows.empty:
            selected[object_name] = matching_rows
    return selected


def _visibility_fraction_interval(value_start, value_end, limit, above):
    """Return the portion of a linear MPC sample interval meeting a limit."""
    start_matches = value_start >= limit if above else value_start <= limit
    end_matches = value_end >= limit if above else value_end <= limit

    if start_matches and end_matches:
        return 0.0, 1.0
    if not start_matches and not end_matches:
        return None

    crossing = (limit - value_start) / (value_end - value_start)
    if start_matches:
        return 0.0, crossing
    return crossing, 1.0


def filter_visible_objects(
    ephem_dict,
    altitude_min=None,
    time_min_minutes=None,
    reference_date=None,
):
    """
    Filter visible objects by altitude and duration criteria.

    Visibility boundaries are linearly interpolated between adjacent MPC rows
    that are no more than 2 hours apart. The returned maximum altitude is the
    highest interpolated value in the best qualifying window; this is an estimate
    at the cadence and precision of the MPC table, not a new ephemeris. This is
    a triage function for provisional MPC data and does not certify that a newly
    discovered object has a reliable orbit or a successful observing plan.

    Args:
        ephem_dict: Dictionary mapping object names to pandas DataFrames with
            ephemeris data.
        altitude_min: Minimum object altitude in degrees.
        time_min_minutes: Minimum continuous visibility duration in minutes.
        reference_date: Optional UTC date on which a visibility window must
            start. Rows from the following UTC date are used to complete
            windows that cross midnight.

    Returns:
        pandas.DataFrame with one row per visible object and columns:
        'Temp Desig', 'R.A.', 'Decl.', 'V', 'Visible_Minutes', 'Max_Alt',
        'Max_Alt_Time_UTC', 'Window_Start_UTC', 'Window_End_UTC'.
    """
    if altitude_min is None:
        altitude_min = DEFAULT_ALT_MIN
    if time_min_minutes is None:
        time_min_minutes = DEFAULT_DUR_MIN

    if not ephem_dict:
        return pd.DataFrame()

    reference_day = _normalize_reference_date(reference_date)
    ephem_dict = _filter_ephemerides_by_date(
        ephem_dict,
        reference_date,
        include_following_day=reference_day is not None,
    )
    if not ephem_dict:
        return pd.DataFrame()

    summary = []
    for obj_name, df in ephem_dict.items():
        df_proc = _normalize_visibility_dataframe(df)
        if df_proc.empty:
            continue

        required = ['Datetime_UTC', 'Object Alt', 'Sun Alt', 'R.A. (J2000)', 'Decl', 'V']
        if not all(col in df_proc.columns for col in required):
            continue

        df_proc = (
            df_proc.sort_values('Datetime_UTC')
            .drop_duplicates('Datetime_UTC', keep='last')
            .reset_index(drop=True)
        )
        windows = []

        for index in range(len(df_proc) - 1):
            first = df_proc.iloc[index]
            second = df_proc.iloc[index + 1]
            elapsed = (second['Datetime_UTC'] - first['Datetime_UTC']).total_seconds()
            if elapsed <= 0 or elapsed > pd.Timedelta(hours=2).total_seconds():
                continue

            altitude_interval = _visibility_fraction_interval(
                first['Object Alt'], second['Object Alt'], altitude_min, above=True
            )
            sun_interval = _visibility_fraction_interval(
                first['Sun Alt'], second['Sun Alt'], SUN_ALT_LIMIT, above=False
            )
            if altitude_interval is None or sun_interval is None:
                continue

            fraction_start = max(altitude_interval[0], sun_interval[0])
            fraction_end = min(altitude_interval[1], sun_interval[1])
            if fraction_end <= fraction_start:
                continue

            start = first['Datetime_UTC'] + pd.to_timedelta(
                elapsed * fraction_start, unit='s'
            )
            end = first['Datetime_UTC'] + pd.to_timedelta(
                elapsed * fraction_end, unit='s'
            )
            segment = {
                'index': index,
                'fraction_start': fraction_start,
                'fraction_end': fraction_end,
                'start': start,
                'end': end,
            }

            if (
                windows
                and abs((start - windows[-1]['end']).total_seconds()) < 1e-6
            ):
                windows[-1]['segments'].append(segment)
                windows[-1]['end'] = end
            else:
                windows.append({
                    'start': start,
                    'end': end,
                    'segments': [segment],
                })

        if reference_day is not None:
            following_day = reference_day + pd.Timedelta(days=1)
            windows = [
                window for window in windows
                if reference_day <= window['start'] < following_day
            ]

        valid_windows = [
            window
            for window in windows
            if (window['end'] - window['start']).total_seconds() / 60.0
            >= time_min_minutes
        ]
        if not valid_windows:
            continue

        total_min = sum(
            (window['end'] - window['start']).total_seconds() / 60.0
            for window in valid_windows
        )
        best_window = None
        best_max = None
        for window in valid_windows:
            for segment in window['segments']:
                index = segment['index']
                first = df_proc.iloc[index]
                second = df_proc.iloc[index + 1]
                elapsed = (
                    second['Datetime_UTC'] - first['Datetime_UTC']
                ).total_seconds()
                for fraction in (
                    segment['fraction_start'],
                    segment['fraction_end'],
                ):
                    altitude = first['Object Alt'] + (
                        second['Object Alt'] - first['Object Alt']
                    ) * fraction
                    timestamp = first['Datetime_UTC'] + pd.to_timedelta(
                        elapsed * fraction, unit='s'
                    )
                    is_mpc_sample = fraction in (0.0, 1.0)
                    candidate = (altitude, timestamp, is_mpc_sample)
                    if (
                        best_window is None
                        or altitude > best_max[0]
                        or (
                            altitude == best_max[0]
                            and is_mpc_sample
                            and not best_max[2]
                        )
                    ):
                        best_window = window
                        best_max = candidate

        if best_window is None or best_max is None:
            continue

        first_window_row = df_proc.iloc[best_window['segments'][0]['index']]

        summary.append({
            'Temp Desig': obj_name,
            'R.A.': first_window_row['R.A. (J2000)'],
            'Decl.': first_window_row['Decl'],
            'V': first_window_row['V'],
            'Visible_Minutes': round(total_min, 1),
            'Max_Alt': round(best_max[0], 1),
            'Max_Alt_Time_UTC': best_max[1],
            'Window_Start_UTC': best_window['start'],
            'Window_End_UTC': best_window['end'],
        })

    return pd.DataFrame(summary)
