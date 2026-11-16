import unittest
from datetime import timedelta
from unittest.mock import patch

import matplotlib.dates as mdates
import pandas as pd

from cipo.graphics import _plot_object_altitude_group
from cipo.main import (
    get_selected_object_ephemerides,
    plot_selected_objects,
    select_and_plot_objects,
    select_candidate_objects,
)


def _ephemeris(magnitude):
    return pd.DataFrame({"V": [str(magnitude), str(magnitude)]})


class ObjectSelectionTests(unittest.TestCase):
    def setUp(self):
        self.ephemerides = {
            f"OBJ{index}": _ephemeris(18 + index)
            for index in range(7)
        }
        self.fetch_patcher = patch(
            "cipo.main.fetch_mpc_data",
            return_value="MPC response",
        )
        self.parse_patcher = patch(
            "cipo.main.parse_mpc_data",
            return_value=self.ephemerides,
        )
        self.plot_patcher = patch(
            "cipo.main._plot_object_altitude_group",
            side_effect=lambda group, **_kwargs: list(group),
        )
        self.fetch = self.fetch_patcher.start()
        self.parse = self.parse_patcher.start()
        self.plot = self.plot_patcher.start()
        self.addCleanup(self.fetch_patcher.stop)
        self.addCleanup(self.parse_patcher.stop)
        self.addCleanup(self.plot_patcher.stop)

    def test_magnitude_selection_plots_unique_groups_of_up_to_three(self):
        selected, selected_ephemerides, figures = select_and_plot_objects(
            selection_mode="magnitude",
            magnitude_max=22,
        )

        self.assertEqual(selected["Temp Desig"].tolist(), [
            "OBJ0", "OBJ1", "OBJ2", "OBJ3", "OBJ4",
        ])
        self.assertEqual(list(selected_ephemerides), selected["Temp Desig"].tolist())
        self.assertEqual([len(figure) for figure in figures], [3, 2])
        plotted_names = [
            name
            for call in self.plot.call_args_list
            for name in call.args[0]
        ]
        self.assertEqual(plotted_names, selected["Temp Desig"].tolist())
        self.assertEqual(len(plotted_names), len(set(plotted_names)))
        self.fetch.assert_called_once_with("NEOCP", "Y28", use_cache=False)
        self.parse.assert_called_once_with("MPC response")

    def test_manual_selection_preserves_order_and_removes_duplicates(self):
        selected, selected_ephemerides, figures = select_and_plot_objects(
            selection_mode="manual",
            object_names=["OBJ5", "OBJ1", "obj5"],
        )

        self.assertEqual(selected["Temp Desig"].tolist(), ["OBJ5", "OBJ1"])
        self.assertEqual(list(selected_ephemerides), ["OBJ5", "OBJ1"])
        self.assertEqual([len(figure) for figure in figures], [2])
        self.assertEqual(list(self.plot.call_args.args[0]), ["OBJ5", "OBJ1"])

    def test_manual_selection_reports_unknown_designations(self):
        with self.assertRaisesRegex(KeyError, "NOT-ON-MPC"):
            select_and_plot_objects(
                selection_mode="manual",
                object_names=["NOT-ON-MPC"],
            )

    def test_invalid_selection_mode_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "selection_mode"):
            select_and_plot_objects(selection_mode="unknown")

    def test_select_candidate_objects_manually_preserves_order(self):
        candidates = pd.DataFrame({
            "Temp Desig": ["OBJ1", "OBJ2", "OBJ3"],
            "V": [19.0, 18.0, 17.0],
        })

        selected = select_candidate_objects(
            candidates,
            selection_mode="manual",
            object_names=["obj3", "OBJ1", "OBJ3"],
        )

        self.assertEqual(selected["Temp Desig"].tolist(), ["OBJ3", "OBJ1"])

    def test_select_candidate_objects_filters_numeric_parameter(self):
        candidates = pd.DataFrame({
            "Temp Desig": ["OBJ1", "OBJ2", "OBJ3"],
            "V": [19.0, 18.0, 17.0],
            "Max_Alt": [20, 40, 60],
        })

        selected = select_candidate_objects(
            candidates,
            selection_mode="parameter",
            parameter="Max_Alt",
            operator=">=",
            threshold=40,
        )

        self.assertEqual(selected["Temp Desig"].tolist(), ["OBJ2", "OBJ3"])

    def test_select_candidate_objects_accepts_empty_candidate_table(self):
        candidates = pd.DataFrame()

        selected = select_candidate_objects(
            candidates,
            selection_mode="parameter",
            parameter="V",
            operator="<=",
            threshold=18,
        )

        self.assertTrue(selected.empty)

    def test_get_selected_object_ephemerides_fetches_once_for_many(self):
        with patch(
            "cipo.main.fetch_mpc_data",
            return_value="MPC response",
        ) as fetch, patch(
            "cipo.main.parse_mpc_data",
            return_value=self.ephemerides,
        ) as parse:
            selected = get_selected_object_ephemerides(
                ["OBJ5", "OBJ1", "obj5"],
            )

        self.assertEqual(list(selected), ["OBJ5", "OBJ1"])
        self.assertEqual(len(selected), 2)
        fetch.assert_called_once_with("NEOCP", "Y28", use_cache=False)
        parse.assert_called_once_with("MPC response")

    def test_plot_selected_objects_uses_unique_groups_of_three(self):
        ephemerides = {
            f"OBJ{index}": _ephemeris(index)
            for index in range(7)
        }

        figures = plot_selected_objects(ephemerides)

        self.assertEqual([len(figure) for figure in figures], [3, 3, 1])
        plotted_names = [
            name
            for call in self.plot.call_args_list
            for name in call.args[0]
        ]
        self.assertEqual(plotted_names, list(ephemerides))
        self.assertEqual(len(plotted_names), len(set(plotted_names)))

    def test_group_chart_uses_site_solar_night_not_object_sampling(self):
        ephemeris = pd.DataFrame({
            "Date": ["2026 11 16", "2026 11 17"],
            "UT": ["23", "00"],
            "R.A. (J2000)": ["10 00 00", "10 10 00"],
            "Decl": ["+00 00 00", "+00 10 00"],
            "V": ["18", "18"],
            "Sun Alt": ["-2", "-3"],
        })
        night_start = pd.Timestamp("2026-11-16 22:00:00", tz="UTC").to_pydatetime()
        night_end = pd.Timestamp("2026-11-17 07:00:00", tz="UTC").to_pydatetime()

        with patch(
            "cipo.graphics._compute_night_bounds",
            return_value=(night_start, night_end),
        ) as compute_night, patch(
            "cipo.graphics._calculate_object_altitude_curve",
            return_value=[20.0] * 67,
        ), patch(
            "cipo.graphics.get_body"
        ) as get_body, patch(
            "cipo.graphics.plt.show"
        ):
            get_body.return_value.transform_to.return_value.alt.deg = [30.0] * 67
            figure = _plot_object_altitude_group(
                {"OBJ1": ephemeris},
                obs_code="Y28",
                reference_date="2026/11/16",
                altitude_min=10,
                step_minutes=10,
            )

        self.assertIsNotNone(figure)
        self.assertEqual(compute_night.call_args.args[1:3], ("Y28", -18.0))
        self.assertNotIn("ephemeris_data", compute_night.call_args.kwargs)
        ax = figure.axes[0]
        self.assertAlmostEqual(
            ax.get_xlim()[0],
            mdates.date2num(night_start - timedelta(hours=1)),
        )
        self.assertAlmostEqual(
            ax.get_xlim()[1],
            mdates.date2num(night_end + timedelta(hours=1)),
        )
        self.assertIn(
            "Astronomical night (Astropy Sun Alt <= -18 degrees)",
            [item.get_text() for item in ax.get_legend().get_texts()],
        )


if __name__ == "__main__":
    unittest.main()
