"""Git repository scanning and log parsing."""

import subprocess
import os
from pathlib import Path
from datetime import datetime


def find_repos(root_dir):
    """Find all git repositories under a directory."""
    root = Path(root_dir).expanduser().resolve()
    repos = []

    for dirpath, dirnames, filenames in os.walk(root):
        if ".git" in dirnames:
            repos.append(Path(dirpath))
            dirnames.remove(".git")  # Don't descend into .git
            # Don't descend into nested repos
            dirnames[:] = [d for d in dirnames if not (Path(dirpath) / d / ".git").exists()]

    return repos


def get_git_log(repo_path, since=None, author=None):
    """Get git log entries for a repo.
    
    Returns list of dicts with: hash, date, message, files_changed, insertions, deletions
    """
    cmd = ["git", "log", "--format=%H|%aI|%s", "--numstat"]

    if since:
        cmd.append(f"--since={since}")
    if author:
        cmd.append(f"--author={author}")

    try:
        result = subprocess.run(
            cmd, cwd=str(repo_path), capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            return []
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return []

    commits = []
    current_commit = None

    for line in result.stdout.split("\n"):
        line = line.strip()
        if not line:
            continue

        if "|" in line and line.count("|") >= 2:
            # This is a commit header line
            parts = line.split("|", 2)
            if len(parts) == 3 and len(parts[0]) == 40:
                if current_commit:
                    commits.append(current_commit)
                current_commit = {
                    "hash": parts[0],
                    "date": parts[1],
                    "message": parts[2],
                    "repo": repo_path.name,
                    "repo_path": str(repo_path),
                    "insertions": 0,
                    "deletions": 0,
                    "files": [],
                }
                continue

        # Numstat line: insertions\tdeletions\tfilename
        if current_commit and "\t" in line:
            parts = line.split("\t")
            if len(parts) >= 3:
                try:
                    ins = int(parts[0]) if parts[0] != "-" else 0
                    dels = int(parts[1]) if parts[1] != "-" else 0
                    current_commit["insertions"] += ins
                    current_commit["deletions"] += dels
                    current_commit["files"].append(parts[2])
                except ValueError:
                    pass

    if current_commit:
        commits.append(current_commit)

    return commits


def get_current_user(repo_path=None):
    """Get the current git user name."""
    cmd = ["git", "config", "user.name"]
    cwd = str(repo_path) if repo_path else None
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
        return result.stdout.strip()
    except FileNotFoundError:
        return None


def get_file_language(filepath):
    """Determine language from file extension."""
    ext_map = {
        ".py": "Python",
        ".js": "JavaScript",
        ".ts": "TypeScript",
        ".jsx": "React JSX",
        ".tsx": "React TSX",
        ".go": "Go",
        ".rs": "Rust",
        ".java": "Java",
        ".c": "C",
        ".cpp": "C++",
        ".h": "C/C++ Header",
        ".cs": "C#",
        ".rb": "Ruby",
        ".php": "PHP",
        ".swift": "Swift",
        ".kt": "Kotlin",
        ".html": "HTML",
        ".css": "CSS",
        ".scss": "SCSS",
        ".sql": "SQL",
        ".sh": "Shell",
        ".yml": "YAML",
        ".yaml": "YAML",
        ".json": "JSON",
        ".md": "Markdown",
        ".toml": "TOML",
    }
    ext = Path(filepath).suffix.lower()
    return ext_map.get(ext, "Other")
