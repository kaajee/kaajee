#!/usr/bin/env python3
"""Render GitHub's contribution calendar as light and dark SVGs."""

import argparse
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path


GRAPHQL_URL = "https://api.github.com/graphql"
GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""
LEVELS = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
THEMES = {
    "light": {
        "background": "#ffffff",
        "border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#57606a",
        "levels": ("#edf1ef", "#b9d9ca", "#81bca0", "#4d9177", "#246148"),
    },
    "dark": {
        "background": "#0d1117",
        "border": "#30363d",
        "text": "#e6edf3",
        "muted": "#a6b0b9",
        "levels": ("#202a2b", "#285343", "#407e60", "#70a883", "#a0d5a8"),
    },
}


class CalendarError(ValueError):
    """The contribution source did not return a usable calendar."""


@dataclass(frozen=True)
class ContributionDay:
    date: date
    count: int
    level: int


@dataclass(frozen=True)
class ContributionCalendar:
    days: tuple[ContributionDay, ...]
    total: int


def build_calendar(days, total):
    """Reject truncated, inconsistent or malformed calendars before rendering."""
    ordered = tuple(sorted(days, key=lambda day: day.date))
    # A year has 365–366 days; GitHub can pad the first week with six days.
    if not 365 <= len(ordered) <= 372:
        raise CalendarError("Expected a complete year of daily contributions.")
    for index, day in enumerate(ordered):
        if day.date != ordered[0].date + timedelta(days=index):
            raise CalendarError("Calendar dates must be unique and consecutive.")
        if (
            type(day.count) is not int
            or day.count < 0
            or type(day.level) is not int
            or not 0 <= day.level <= 4
            or (day.count == 0) != (day.level == 0)
        ):
            raise CalendarError("Invalid contribution count or level.")
    if type(total) is not int or total != sum(day.count for day in ordered):
        raise CalendarError("Daily contributions do not match the reported total.")
    return ContributionCalendar(ordered, total)


def parse_graphql(payload):
    """Read the requested GraphQL fields and discard all other response data."""
    try:
        if payload.get("errors"):
            raise CalendarError("GitHub GraphQL reported an error.")
        chart = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        days = [
            ContributionDay(
                date.fromisoformat(day["date"]),
                day["contributionCount"],
                LEVELS[day["contributionLevel"]],
            )
            for week in chart["weeks"]
            for day in week["contributionDays"]
        ]
        total = chart["totalContributions"]
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise CalendarError("Invalid GitHub GraphQL calendar response.") from exc
    return build_calendar(days, total)


class PublicCalendarParser(HTMLParser):
    """Collect daily counts, levels, and date bounds from GitHub's public grid."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tooltips = {}
        self.heading = ""
        self.bounds = None
        self.active_tooltip = None
        self.in_heading = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-from" in attrs and "data-to" in attrs:
            self.bounds = (attrs["data-from"][:10], attrs["data-to"][:10])
        if tag == "td" and "data-date" in attrs:
            cell_id = attrs.get("id")
            if not cell_id or cell_id in self.cells:
                raise CalendarError("Missing or duplicate calendar cell ID.")
            self.cells[cell_id] = (attrs["data-date"], attrs.get("data-level"))
        if tag == "tool-tip" and attrs.get("for"):
            self.active_tooltip = attrs["for"]
            if self.active_tooltip in self.tooltips:
                raise CalendarError("Duplicate daily contribution tooltip.")
            self.tooltips[self.active_tooltip] = ""
        if tag == "h2" and attrs.get("id") == "js-contribution-activity-description":
            self.in_heading = True

    def handle_data(self, data):
        if self.active_tooltip:
            self.tooltips[self.active_tooltip] += data
        if self.in_heading:
            self.heading += data

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.active_tooltip = None
        if tag == "h2":
            self.in_heading = False


def parse_public_calendar(html):
    """Parse the anonymous GitHub contribution-calendar response."""
    parser = PublicCalendarParser()
    parser.feed(html)
    parser.close()

    heading = re.search(r"([0-9][0-9,]*)\s+contributions?\b", parser.heading)
    if not heading or not parser.bounds:
        raise CalendarError("Missing public contribution total or date range.")

    try:
        days = []
        for cell_id, (day_date, level) in parser.cells.items():
            tooltip = parser.tooltips[cell_id].strip()
            count = re.match(r"(No|[0-9][0-9,]*) contributions? on\b", tooltip)
            if not count:
                raise CalendarError("Invalid contribution tooltip.")
            count_text = count.group(1)
            days.append(
                ContributionDay(
                    date.fromisoformat(day_date),
                    0 if count_text == "No" else int(count_text.replace(",", "")),
                    int(level),
                )
            )
        total = int(heading.group(1).replace(",", ""))
        start, end = (date.fromisoformat(bound) for bound in parser.bounds)
    except (KeyError, TypeError, ValueError) as exc:
        raise CalendarError("Invalid public contribution calendar response.") from exc

    calendar = build_calendar(days, total)
    if (calendar.days[0].date, calendar.days[-1].date) != (start, end):
        raise CalendarError("Calendar does not cover its declared date range.")
    return calendar


def request_text(url, headers=None, data=None):
    request = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": "GitHub profile contribution calendar", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode("utf-8")
    except (OSError, UnicodeError) as exc:
        # Do not print request details, response bodies, or authentication headers.
        raise CalendarError("Unable to retrieve the GitHub contribution calendar.") from exc


def fetch_graphql(username, token):
    body = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode()
    response = request_text(
        GRAPHQL_URL,
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        body,
    )
    try:
        return parse_graphql(json.loads(response))
    except json.JSONDecodeError as exc:
        raise CalendarError("GitHub GraphQL did not return valid JSON.") from exc


def fetch_public_calendar(username):
    # Use GitHub's anonymous native calendar, with no cookie or authorization.
    response = request_text(
        f"https://github.com/users/{username}/contributions",
        {"Accept": "text/html", "Accept-Language": "en-US,en;q=0.9"},
    )
    return parse_public_calendar(response)


def check_freshness(calendar):
    today = datetime.now(timezone.utc).date()
    if not today - timedelta(days=2) <= calendar.days[-1].date <= today:
        raise CalendarError("GitHub returned a calendar outside the current date range.")
    return calendar


def load_calendar(username, source, token):
    if source == "auto" and token:
        try:
            return check_freshness(fetch_graphql(username, token))
        except CalendarError:
            print(
                "GitHub GraphQL unavailable; using the public contribution calendar.",
                file=sys.stderr,
            )
    return check_freshness(fetch_public_calendar(username))


def render_svg(calendar, theme):
    """Render identical contribution data with a theme-specific color palette."""
    palette = THEMES[theme]
    width, height = 760, 174
    left, top, step, size = 42, 56, 13, 11
    first_date = calendar.days[0].date
    sunday = first_date - timedelta(days=(first_date.weekday() + 1) % 7)
    last_date = calendar.days[-1].date

    svg = ET.Element(
        "svg",
        xmlns="http://www.w3.org/2000/svg",
        viewBox=f"0 0 {width} {height}",
        width=str(width),
        height=str(height),
        role="img",
        **{"aria-labelledby": "title description"},
    )
    ET.SubElement(svg, "title", id="title").text = "GitHub contribution activity"
    ET.SubElement(svg, "desc", id="description").text = (
        f"{calendar.total:,} contributions from {first_date} through {last_date}. "
        "Darker or brighter green squares indicate more contributions."
    )
    ET.SubElement(
        svg,
        "rect",
        x="0.5",
        y="0.5",
        width=str(width - 1),
        height=str(height - 1),
        rx="7",
        fill=palette["background"],
        stroke=palette["border"],
    )
    labels = ET.SubElement(
        svg, "g", **{"font-family": "Segoe UI, Arial, sans-serif", "font-size": "10"}
    )
    heading = ET.SubElement(
        labels,
        "text",
        x="16",
        y="24",
        fill=palette["text"],
        **{"font-size": "13", "font-weight": "600"},
    )
    heading.text = "Contribution activity"
    total_label = ET.SubElement(
        labels, "text", x="744", y="24", fill=palette["muted"], **{"text-anchor": "end"}
    )
    total_label.text = f"{calendar.total:,} contributions · last year"

    for weekday, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        ET.SubElement(
            labels, "text", x="16", y=str(top + weekday * step + 9), fill=palette["muted"]
        ).text = label

    months = [day.date for day in calendar.days if day.date.day == 1]
    if first_date.day != 1 and (not months or (months[0] - sunday).days >= 14):
        months.insert(0, first_date)
    for month in months:
        x = left + ((month - sunday).days // 7) * step
        ET.SubElement(labels, "text", x=str(x), y="46", fill=palette["muted"]).text = (
            MONTHS[month.month - 1]
        )

    grid = ET.SubElement(svg, "g", id="calendar")
    for day in calendar.days:
        offset = (day.date - sunday).days
        week, weekday = divmod(offset, 7)
        square = ET.SubElement(
            grid,
            "rect",
            x=str(left + week * step),
            y=str(top + weekday * step),
            width=str(size),
            height=str(size),
            rx="2",
            fill=palette["levels"][day.level],
            **{
                "data-date": day.date.isoformat(),
                "data-count": str(day.count),
                "data-level": str(day.level),
            },
        )
        noun = "contribution" if day.count == 1 else "contributions"
        ET.SubElement(square, "title").text = f"{day.date}: {day.count} {noun}"

    ET.SubElement(labels, "text", x="16", y="162", fill=palette["muted"]).text = (
        "View contributions ↗"
    )
    ET.SubElement(
        labels, "text", x="644", y="162", fill=palette["muted"], **{"text-anchor": "end"}
    ).text = "Less"
    for level, color in enumerate(palette["levels"]):
        ET.SubElement(
            svg, "rect", x=str(651 + level * 13), y="153", width="10", height="10",
            rx="2", fill=color,
        )
    ET.SubElement(
        labels, "text", x="744", y="162", fill=palette["muted"], **{"text-anchor": "end"}
    ).text = "More"
    ET.indent(svg, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        svg, encoding="unicode"
    ) + "\n"


def write_calendars(calendar, output_dir):
    contents = {
        f"contributions-{theme}.svg": render_svg(calendar, theme)
        for theme in THEMES
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, content in contents.items():
        (output_dir / filename).write_text(content, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source", choices=("auto", "public"), default="auto")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", args.username):
        parser.error("--username must be a GitHub login")

    # Local credentials may grant access to private contributions. Only use the
    # repository-scoped token supplied by GitHub Actions in the normal workflow.
    token = os.getenv("GITHUB_TOKEN") if os.getenv("GITHUB_ACTIONS") == "true" else None
    try:
        calendar = load_calendar(args.username, args.source, token)
        write_calendars(calendar, args.output_dir)
    except (CalendarError, OSError) as exc:
        print(f"Calendar refresh failed: {exc}", file=sys.stderr)
        return 1
    print(f"Rendered {len(calendar.days)} days and {calendar.total:,} contributions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
