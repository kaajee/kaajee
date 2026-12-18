import contextlib
import io
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import update_contributions as contributions


START = date(2024, 2, 28)
DAY_COUNT = 366
SVG = {"svg": "http://www.w3.org/2000/svg"}


def example_days(start=START, length=DAY_COUNT):
    counts = {0: (1, 1), 1: (2, 2), length - 1: (12, 4)}
    return [
        contributions.ContributionDay(
            start + timedelta(days=offset), *counts.get(offset, (0, 0))
        )
        for offset in range(length)
    ]


def graphql_response(days):
    level_names = {level: name for name, level in contributions.LEVELS.items()}
    return {
        "data": {
            "user": {
                "contributionsCollection": {
                    "contributionCalendar": {
                        "totalContributions": sum(day.count for day in days),
                        "weeks": [
                            {
                                "contributionDays": [
                                    {
                                        "date": day.date.isoformat(),
                                        "contributionCount": day.count,
                                        "contributionLevel": level_names[day.level],
                                    }
                                    for day in days[offset:offset + 7]
                                ]
                            }
                            for offset in range(0, len(days), 7)
                        ],
                    }
                }
            }
        }
    }


def public_response(days):
    total = sum(day.count for day in days)
    cells = []
    for day in reversed(days):
        cell_id = f"day-{day.date}"
        count_text = f"{day.count:,}" if day.count else "No"
        noun = "contribution" if day.count == 1 else "contributions"
        cells.append(
            f'<td id="{cell_id}" data-date="{day.date}" data-level="{day.level}"></td>'
            f'<tool-tip for="{cell_id}">{count_text} {noun} on {day.date}.</tool-tip>'
        )
    return (
        f'<h2 id="js-contribution-activity-description">{total:,} contributions in the last year</h2>'
        f'<div data-from="{days[0].date} 00:00:00 UTC" data-to="{days[-1].date} 23:59:59 UTC">'
        + "".join(cells)
        + "</div>"
    )


def rects_by_date(xml):
    root = ET.fromstring(xml)
    return {
        element.attrib["data-date"]: element
        for element in root.findall(".//svg:rect", SVG)
        if "data-date" in element.attrib
    }


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.days = example_days()

    def test_graphql_preserves_dates_counts_and_levels(self):
        calendar = contributions.parse_graphql(graphql_response(self.days))
        self.assertEqual(calendar.days, tuple(self.days))
        self.assertEqual(calendar.total, 15)
        self.assertIn(date(2024, 2, 29), [day.date for day in calendar.days])

    def test_public_calendar_sorted_and_verified(self):
        calendar = contributions.parse_public_calendar(public_response(self.days))
        self.assertEqual(calendar.days, tuple(self.days))
        self.assertEqual(calendar.total, 15)

    def test_public_calendar_rejects_missing_tooltip(self):
        html = public_response(self.days).replace('for="day-2024-02-29"', 'for="missing"')
        with self.assertRaises(contributions.CalendarError):
            contributions.parse_public_calendar(html)

    def test_public_calendar_rejects_wrong_total_or_declared_range(self):
        html = public_response(self.days)
        with self.assertRaises(contributions.CalendarError):
            contributions.parse_public_calendar(html.replace("15 contributions", "16 contributions"))
        with self.assertRaises(contributions.CalendarError):
            contributions.parse_public_calendar(html.replace("2024-02-28 00", "2024-02-27 00"))

    def test_rejects_missing_duplicate_or_inconsistent_days(self):
        bad_data = [
            self.days[:20] + self.days[21:],
            self.days[:20] + [self.days[19]] + self.days[21:],
            [contributions.ContributionDay(START, -1, 0)] + self.days[1:],
            [contributions.ContributionDay(START, 1, 5)] + self.days[1:],
            [contributions.ContributionDay(START, 1, 0)] + self.days[1:],
            [contributions.ContributionDay(START, 0, 1)] + self.days[1:],
        ]
        for days in bad_data:
            with self.subTest(days=days[:2]), self.assertRaises(contributions.CalendarError):
                contributions.build_calendar(days, sum(day.count for day in days))

    def test_rejects_graphql_errors_or_unknown_level(self):
        with self.assertRaises(contributions.CalendarError):
            contributions.parse_graphql({"errors": [{"message": "Token not permitted"}]})
        payload = graphql_response(self.days)
        chart = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        chart["weeks"][0]["contributionDays"][0]["contributionLevel"] = "INVALID"
        with self.assertRaises(contributions.CalendarError):
            contributions.parse_graphql(payload)

    def test_rejects_stale_calendar_and_uses_public_fallback(self):
        stale = contributions.build_calendar(self.days, 15)
        today = datetime.now(timezone.utc).date()
        recent = contributions.build_calendar(
            example_days(today - timedelta(days=365)), 15
        )
        with self.assertRaises(contributions.CalendarError):
            contributions.check_freshness(stale)
        with (
            patch.object(contributions, "fetch_graphql", return_value=stale),
            patch.object(contributions, "fetch_public_calendar", return_value=recent) as fallback,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(contributions.load_calendar("kaajee", "auto", "token"), recent)
        fallback.assert_called_once_with("kaajee")

    def test_public_source_does_not_query_graphql(self):
        today = datetime.now(timezone.utc).date()
        recent = contributions.build_calendar(example_days(today - timedelta(days=365)), 15)
        with (
            patch.object(contributions, "fetch_graphql") as graphql,
            patch.object(contributions, "fetch_public_calendar", return_value=recent),
        ):
            self.assertEqual(contributions.load_calendar("kaajee", "public", "token"), recent)
        graphql.assert_not_called()

    def test_local_cli_ignores_personal_token(self):
        calendar = contributions.build_calendar(self.days, 15)
        args = ["update_contributions.py", "--username", "kaajee", "--output-dir", "unused"]
        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "personal-token"}, clear=True),
            patch.object(sys, "argv", args),
            patch.object(contributions, "load_calendar", return_value=calendar) as load,
            patch.object(contributions, "write_calendars"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(contributions.main(), 0)
        load.assert_called_once_with("kaajee", "auto", None)

    def test_actions_cli_uses_repository_token(self):
        calendar = contributions.build_calendar(self.days, 15)
        args = ["update_contributions.py", "--username", "kaajee", "--output-dir", "unused"]
        with (
            patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GITHUB_TOKEN": "repository-token"}, clear=True),
            patch.object(sys, "argv", args),
            patch.object(contributions, "load_calendar", return_value=calendar) as load,
            patch.object(contributions, "write_calendars"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(contributions.main(), 0)
        load.assert_called_once_with("kaajee", "auto", "repository-token")


class RenderingTests(unittest.TestCase):
    def setUp(self):
        self.calendar = contributions.build_calendar(example_days(), 15)

    def test_partial_weeks_and_leap_day_positions(self):
        rects = rects_by_date(contributions.render_svg(self.calendar, "light"))
        self.assertEqual(len(rects), DAY_COUNT)
        wednesday = rects["2024-02-28"]
        thursday = rects["2024-02-29"]
        sunday = rects["2024-03-03"]
        self.assertEqual(wednesday.attrib["x"], "42")
        self.assertEqual(int(thursday.attrib["y"]) - int(wednesday.attrib["y"]), 13)
        self.assertEqual(int(sunday.attrib["x"]) - int(wednesday.attrib["x"]), 13)
        self.assertEqual(sunday.attrib["y"], "56")
        self.assertNotIn("2024-02-25", rects)
        self.assertNotIn("2025-03-01", rects)

    def test_theme_changes_colors_not_calendar(self):
        light = contributions.render_svg(self.calendar, "light")
        dark = contributions.render_svg(self.calendar, "dark")
        light_rects = rects_by_date(light)
        dark_rects = rects_by_date(dark)
        self.assertEqual(light_rects.keys(), dark_rects.keys())
        for day in self.calendar.days:
            key = day.date.isoformat()
            for name in ("data-count", "data-level", "x", "y"):
                self.assertEqual(light_rects[key].attrib[name], dark_rects[key].attrib[name])
            self.assertEqual(int(light_rects[key].attrib["data-count"]), day.count)
            self.assertNotEqual(light_rects[key].attrib["fill"], dark_rects[key].attrib["fill"])
        for document in (light, dark):
            root = ET.fromstring(document)
            self.assertIn("15 contributions", root.find("svg:desc", SVG).text)
            text = [element.text for element in root.findall(".//svg:text", SVG)]
            self.assertIn("Mar", text)
            self.assertIn("Feb", text)

    def test_output_pair_and_failed_render_preserves_previous_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            output_dir = Path(temp)
            contributions.write_calendars(self.calendar, output_dir)
            paths = sorted(output_dir.glob("*.svg"))
            self.assertEqual(
                [path.name for path in paths],
                ["contributions-dark.svg", "contributions-light.svg"],
            )
            previous = [path.read_text() for path in paths]
            with patch.object(
                contributions,
                "render_svg",
                side_effect=["<svg/>", contributions.CalendarError("render failed")],
            ):
                with self.assertRaises(contributions.CalendarError):
                    contributions.write_calendars(self.calendar, output_dir)
            self.assertEqual(previous, [path.read_text() for path in paths])


if __name__ == "__main__":
    unittest.main()
