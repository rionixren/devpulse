import click
import json
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict

from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from .git_analyzer import find_repos, get_git_log, get_current_user, get_file_language

console = Console()
CONFIG_DIR = Path.home() / ".devpulse"
CONFIG_FILE = CONFIG_DIR / "config.json"


def load_config():
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text())
    return {"repos": []}


def save_config(config):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(config, indent=2))


def get_all_commits(since=None):
    """Get commits from all registered repos."""
    config = load_config()
    all_commits = []
    author = None

    for repo_path in config.get("repos", []):
        repo = Path(repo_path)
        if not repo.exists():
            continue
        if not author:
            author = get_current_user(repo)
        commits = get_git_log(repo, since=since, author=author)
        all_commits.extend(commits)

    # Sort by date descending
    all_commits.sort(key=lambda c: c["date"], reverse=True)
    return all_commits


@click.group()
def cli():
    """devpulse: Developer productivity insights from your git history."""
    pass


@cli.command()
@click.argument("directory", type=click.Path(exists=True))
def scan(directory):
    """Scan a directory for git repos and register them."""
    repos = find_repos(directory)

    if not repos:
        console.print(f"[red]No git repos found in {directory}[/red]")
        return

    config = load_config()
    existing = set(config.get("repos", []))
    new_repos = [str(r) for r in repos if str(r) not in existing]

    config["repos"] = list(existing | set(str(r) for r in repos))
    save_config(config)

    console.print(f"[green]✓[/green] Found {len(repos)} repos, {len(new_repos)} new")
    for r in repos[:10]:
        status = "[green]+ new[/green]" if str(r) in new_repos else "[dim]existing[/dim]"
        console.print(f"  {r.name} {status}")
    if len(repos) > 10:
        console.print(f"  [dim]... and {len(repos) - 10} more[/dim]")


@cli.command()
def today():
    """Show today's activity."""
    today_str = datetime.now().strftime("%Y-%m-%d")
    commits = get_all_commits(since=today_str)

    if not commits:
        console.print("[dim]No commits today yet. Get coding![/dim]")
        return

    total_ins = sum(c["insertions"] for c in commits)
    total_dels = sum(c["deletions"] for c in commits)

    console.print(Panel(
        f"[bold]Commits:[/bold] {len(commits)}  |  "
        f"[green]+{total_ins}[/green] / [red]-{total_dels}[/red] lines",
        title=f"Today ({today_str})"
    ))

    table = Table()
    table.add_column("Time", style="cyan")
    table.add_column("Repo", style="green")
    table.add_column("Message")
    table.add_column("Changes", justify="right")

    for c in commits:
        try:
            dt = datetime.fromisoformat(c["date"])
            time_str = dt.strftime("%H:%M")
        except ValueError:
            time_str = "?"

        table.add_row(
            time_str,
            c["repo"],
            c["message"][:50],
            f"[green]+{c['insertions']}[/green]/[red]-{c['deletions']}[/red]"
        )

    console.print(table)


@cli.command()
def week():
    """Show this week's summary."""
    now = datetime.now()
    week_start = now - timedelta(days=now.weekday())
    since = week_start.strftime("%Y-%m-%d")

    commits = get_all_commits(since=since)

    if not commits:
        console.print("[dim]No commits this week.[/dim]")
        return

    # Group by day
    by_day = defaultdict(list)
    by_repo = defaultdict(int)
    total_ins = 0
    total_dels = 0

    for c in commits:
        try:
            dt = datetime.fromisoformat(c["date"])
            day_name = dt.strftime("%a")
            by_day[day_name].append(c)
        except ValueError:
            pass
        by_repo[c["repo"]] += 1
        total_ins += c["insertions"]
        total_dels += c["deletions"]

    top_repo = max(by_repo.items(), key=lambda x: x[1])

    console.print(Panel(
        f"[bold]Total Commits:[/bold] {len(commits)}\n"
        f"[bold]Active Repos:[/bold] {len(by_repo)}\n"
        f"[bold]Most Active:[/bold] {top_repo[0]} ({top_repo[1]} commits)\n"
        f"[bold]Lines Changed:[/bold] [green]+{total_ins}[/green] / [red]-{total_dels}[/red]",
        title=f"Weekly Summary ({week_start.strftime('%b %d')} - {now.strftime('%b %d')})"
    ))

    # Day-by-day breakdown
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    max_day = max(len(v) for v in by_day.values()) if by_day else 1

    table = Table(title="Daily Activity")
    table.add_column("Day", style="cyan")
    table.add_column("Commits", justify="right")
    table.add_column("Activity")

    for day in days:
        count = len(by_day.get(day, []))
        bar_len = int((count / max_day) * 20) if max_day > 0 else 0
        bar = "█" * bar_len
        table.add_row(day, str(count), f"[green]{bar}[/green]")

    console.print(table)


@cli.command()
def patterns():
    """Show productivity patterns by time of day."""
    commits = get_all_commits(since="3 months ago")

    if not commits:
        console.print("[dim]Not enough data. Keep coding![/dim]")
        return

    # Group by hour
    by_hour = defaultdict(int)
    for c in commits:
        try:
            dt = datetime.fromisoformat(c["date"])
            by_hour[dt.hour] += 1
        except ValueError:
            pass

    max_count = max(by_hour.values()) if by_hour else 1

    table = Table(title="Productivity by Time of Day (last 3 months)")
    table.add_column("Hour", style="cyan", justify="right")
    table.add_column("Commits", justify="right")
    table.add_column("Activity")

    for hour in range(24):
        count = by_hour.get(hour, 0)
        bar_len = int((count / max_count) * 30) if max_count > 0 else 0
        bar = "█" * bar_len
        time_label = f"{hour:02d}:00"

        if 6 <= hour < 12:
            style = "yellow"
        elif 12 <= hour < 18:
            style = "green"
        elif 18 <= hour < 22:
            style = "blue"
        else:
            style = "dim"

        table.add_row(time_label, str(count), f"[{style}]{bar}[/{style}]")

    console.print(table)


@cli.command()
def languages():
    """Show language breakdown by files changed."""
    commits = get_all_commits(since="1 month ago")

    if not commits:
        console.print("[dim]No recent commits to analyze.[/dim]")
        return

    lang_count = defaultdict(int)
    for c in commits:
        for f in c.get("files", []):
            lang = get_file_language(f)
            if lang != "Other":
                lang_count[lang] += 1

    if not lang_count:
        console.print("[dim]No language data available.[/dim]")
        return

    total = sum(lang_count.values())
    sorted_langs = sorted(lang_count.items(), key=lambda x: x[1], reverse=True)

    table = Table(title="Languages (last month, by files changed)")
    table.add_column("Language", style="cyan")
    table.add_column("Files", justify="right")
    table.add_column("Percentage", justify="right")
    table.add_column("Bar")

    for lang, count in sorted_langs[:15]:
        pct = (count / total) * 100
        bar_len = int(pct / 3)
        bar = "█" * bar_len
        table.add_row(lang, str(count), f"{pct:.1f}%", f"[green]{bar}[/green]")

    console.print(table)


@cli.command()
def streak():
    """Show coding streak information."""
    commits = get_all_commits(since="1 year ago")

    if not commits:
        console.print("[dim]No commits found.[/dim]")
        return

    # Get unique commit dates
    dates = set()
    for c in commits:
        try:
            dt = datetime.fromisoformat(c["date"])
            dates.add(dt.date())
        except ValueError:
            pass

    if not dates:
        console.print("[dim]No valid dates found.[/dim]")
        return

    sorted_dates = sorted(dates, reverse=True)

    # Current streak
    current_streak = 0
    today = datetime.now().date()
    check_date = today

    for d in sorted_dates:
        if d == check_date or d == check_date - timedelta(days=1):
            current_streak += 1
            check_date = d - timedelta(days=1)
        else:
            break

    # Longest streak
    longest = 1
    current = 1
    for i in range(1, len(sorted_dates)):
        if (sorted_dates[i - 1] - sorted_dates[i]).days == 1:
            current += 1
            longest = max(longest, current)
        else:
            current = 1

    console.print(Panel(
        f"[bold]Current Streak:[/bold] {'🔥 ' * min(current_streak, 5)}{current_streak} days\n"
        f"[bold]Longest Streak:[/bold] {longest} days\n"
        f"[bold]Active Days (year):[/bold] {len(dates)}\n"
        f"[bold]Consistency:[/bold] {len(dates)/365*100:.1f}%",
        title="Coding Streak"
    ))


if __name__ == "__main__":
    cli()
