#!/usr/bin/env python3
"""
Pulls all analytics endpoints and renders a rich terminal report.

Requires the server to be running with at least some search activity recorded.
Run 03_semantic_search.py first to generate search events.

Usage:
  python 04_analytics_report.py
  python 04_analytics_report.py --days 30
"""

import argparse
from datetime import datetime

import requests
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from config import BASE_URL, EMAIL, PASSWORD

console = Console()


# ─── Auth ─────────────────────────────────────────────────────────────────────

def get_access_token() -> str:
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": EMAIL, "password": PASSWORD})
    r.raise_for_status()
    return r.json()["data"]["accessToken"]


# ─── Fetch ────────────────────────────────────────────────────────────────────

def fetch(token: str, path: str) -> dict:
    r = requests.get(
        f"{BASE_URL}{path}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json().get("data", {})


# ─── Render helpers ───────────────────────────────────────────────────────────

def render_overview(data: dict) -> Panel:
    table = Table(show_header=False, box=None, padding=(0, 3))
    table.add_column(style="dim")
    table.add_column(style="bold white", justify="right")

    rows = [
        ("Total searches",    data.get("totalSearches",   0)),
        ("Unique queries",    data.get("uniqueQueries",   0)),
        ("Avg latency",      f"{data.get('avgLatency', 0):.0f} ms"),
        ("Zero-result rate", f"{data.get('zeroResultRate', 0) * 100:.1f}%"),
        ("Active projects",   data.get("activeProjects",  0)),
    ]
    for label, value in rows:
        table.add_row(label, str(value))

    return Panel(table, title="[bold]Overview", border_style="cyan")


def render_searches_over_time(rows: list) -> Panel:
    table = Table(show_header=True, header_style="bold", box=box.SIMPLE, padding=(0, 2))
    table.add_column("Date",    style="dim")
    table.add_column("Searches", justify="right", style="cyan")
    table.add_column("Bar", no_wrap=True)

    if not rows:
        table.add_row("—", "—", "[dim]No data yet[/dim]")
    else:
        max_count = max((r.get("count", 0) for r in rows), default=1)
        for row in rows[-14:]:  # last 14 days
            date    = row.get("date", "")[:10]
            count   = row.get("count", 0)
            bar_len = int(count / max_count * 20) if max_count else 0
            bar     = "[green]" + "█" * bar_len + "[/green]" + "░" * (20 - bar_len)
            table.add_row(date, str(count), bar)

    return Panel(table, title="[bold]Searches Over Time", border_style="blue")


def render_top_queries(rows: list, title: str, key: str = "query") -> Panel:
    table = Table(show_header=True, header_style="bold", box=box.SIMPLE, padding=(0, 2))
    table.add_column("#",       style="dim",    width=4)
    table.add_column("Query",   style="white")
    table.add_column("Count",   style="yellow", justify="right")

    if not rows:
        table.add_row("—", "[dim]No data yet[/dim]", "—")
    else:
        for i, row in enumerate(rows[:10], 1):
            table.add_row(str(i), row.get(key, "—"), str(row.get("count", 0)))

    return Panel(table, title=f"[bold]{title}", border_style="magenta")


def render_heatmap(data: dict) -> Panel:
    # heatmap keyed by hour (0-23) and day-of-week (0=Mon…6=Sun)
    days   = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    hours  = list(range(0, 24, 3))  # sample every 3 hours for width
    shades = " ░▒▓█"

    cells  = data.get("cells", {})
    max_v  = max((v for v in cells.values() if isinstance(v, (int, float))), default=1) or 1

    table = Table(show_header=True, header_style="dim", box=None, padding=(0, 0))
    table.add_column("", width=4, style="dim")
    for h in hours:
        table.add_column(f"{h:02d}", width=3, justify="center")

    for day_i, day in enumerate(days):
        row_cells = []
        for h in hours:
            key = f"{day_i}-{h}"
            v   = cells.get(key, 0)
            shade = shades[int(v / max_v * (len(shades) - 1))] if max_v else " "
            row_cells.append(f"[green]{shade}[/green]" if shade != " " else "[dim]·[/dim]")
        table.add_row(day, *row_cells)

    return Panel(table, title="[bold]Activity Heatmap  [dim](hour × weekday)[/dim]", border_style="green")


def render_billing(billing: dict, usage: dict) -> Panel:
    plan   = billing.get("plan", "FREE")
    limits = billing.get("limits", {})

    table = Table(show_header=False, box=None, padding=(0, 3))
    table.add_column(style="dim")
    table.add_column(style="bold white", justify="right")
    table.add_column(style="dim", justify="right")

    def pct(used, limit):
        if not limit:
            return "unlimited"
        p = used / limit * 100
        color = "red" if p > 80 else "yellow" if p > 50 else "green"
        return f"[{color}]{p:.0f}%[/{color}]"

    metrics = [
        ("Plan",         plan,                                        ""),
        ("Searches",     usage.get("searches", 0),                   pct(usage.get("searches", 0), limits.get("searches"))),
        ("Vectors",      usage.get("vectors", 0),                    pct(usage.get("vectors", 0), limits.get("vectors"))),
        ("Projects",     usage.get("projects", 0),                   pct(usage.get("projects", 0), limits.get("projects"))),
        ("Team members", usage.get("teamMembers", 0),                pct(usage.get("teamMembers", 0), limits.get("teamMembers"))),
    ]
    for label, value, percent in metrics:
        table.add_row(label, str(value), str(percent))

    return Panel(table, title="[bold]Billing & Usage", border_style="yellow")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7, help="Rolling window for time-series data")
    args = parser.parse_args()

    console.print(Panel.fit(
        "[bold cyan]VectorSearchCore[/bold cyan]  ·  Analytics Report",
        subtitle=f"[dim]04_analytics_report.py  ·  last {args.days} days[/dim]",
    ))

    with console.status("Authenticating..."):
        token = get_access_token()
    console.print("[green]✓[/green] Authenticated\n")

    with console.status("Fetching analytics..."):
        overview     = fetch(token, "/api/analytics")
        over_time    = fetch(token, f"/api/analytics/searches-over-time?days={args.days}")
        top_queries  = fetch(token, "/api/analytics/top-queries?limit=10")
        zero_results = fetch(token, "/api/analytics/zero-results?limit=10")
        heatmap      = fetch(token, f"/api/analytics/heatmap?days={args.days}")
        billing      = fetch(token, "/api/billing")
        usage        = fetch(token, "/api/billing/usage")

    console.print(Columns([render_overview(overview), render_billing(billing, usage)], equal=True))
    console.print()
    console.print(render_searches_over_time(over_time.get("rows", [])))
    console.print()
    console.print(Columns([
        render_top_queries(top_queries.get("queries",     []), "Top Queries"),
        render_top_queries(zero_results.get("queries",    []), "Zero-Result Queries"),
    ], equal=True))
    console.print()
    console.print(render_heatmap(heatmap))
    console.print(f"\n[dim]Report generated at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}[/dim]")


if __name__ == "__main__":
    main()
