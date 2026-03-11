#!/usr/bin/env python3

import argparse
import os
import subprocess
import sys
from collections import Counter

# ── Constants ────────────────────────────────────────────────────────────────

GITHUB_SSH_PREFIX = "git@github.com:"
GITHUB_HTTPS_MARKER = "github.com/"
DEFAULT_BRANCHES = ("main", "master")
REMOTE_NAME = "origin"

COLUMN_SEPARATOR = "  "
HEADERS = ["repo", "dirty", "untracked", "remote", "unpushed", "behind"]

# ── ANSI ─────────────────────────────────────────────────────────────────────

RESET  = "\033[0m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
GREEN  = "\033[32m"
YELLOW = "\033[33m"
RED    = "\033[31m"

USE_COLOR = True  # set in main() before any output

def colorize(text, *codes):
    if not USE_COLOR:
        return str(text)
    return "".join(codes) + str(text) + RESET

# ── Git / GitHub helpers ──────────────────────────────────────────────────────

def run_git(args, cwd=None):
    try:
        result = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True)
        return result.stdout.strip(), result.stderr.strip(), result.returncode
    except PermissionError:
        return "", "", 1

def is_git_repo(path):
    _, _, rc = run_git(["rev-parse", "--git-dir"], path)
    return rc == 0

def get_github_user():
    """Return the GitHub username from git config or the gh CLI, or None."""
    stdout, _, rc = run_git(["config", "--global", "github.user"])
    if rc == 0 and stdout:
        return stdout
    try:
        result = subprocess.run(["gh", "api", "user", "--jq", ".login"],
                                capture_output=True, text=True, timeout=2)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return None

def _scan_dirs(directory, base, depth_remaining=None, on_visit=None):
    """Yield (rel_name, abs_path) for git repos under directory.
    on_visit: optional callback invoked with (directory) for each directory entered.
    """
    try:
        entries = sorted(os.listdir(directory))
    except PermissionError:
        return
    if on_visit is not None:
        on_visit(directory)
    for entry in entries:
        path = os.path.join(directory, entry)
        if not os.path.isdir(path):
            continue
        if is_git_repo(path):
            yield (os.path.relpath(path, base), path)
        elif depth_remaining is not None and depth_remaining != 0:
            next_depth = depth_remaining - 1 if depth_remaining > 0 else depth_remaining
            yield from _scan_dirs(path, base, next_depth, on_visit)

def find_repos(base, directory, depth_remaining=None, counter=None):
    """Return list of (rel_name, abs_path) for git repos under directory.
    Wraps _scan_dirs with optional progress reporting.
    counter: if provided, a [dirs_scanned] list that gets updated.
    """
    def _progress(path):
        counter[0] += 1
        msg = f"  Searching... {counter[0]} directories scanned"
        print(f"\r{msg:<60}", end="", flush=True, file=sys.stderr)

    on_visit = _progress if counter is not None else None
    return list(_scan_dirs(directory, base, depth_remaining, on_visit))

def get_remote_url(path):
    """Return the raw origin remote URL, or None."""
    stdout, _, rc = run_git(["remote", "get-url", REMOTE_NAME], cwd=path)
    return stdout if rc == 0 and stdout else None

def owner_from_github_url(remote_url):
    """Extract the GitHub owner from a remote URL, or return None."""
    if not remote_url:
        return None
    if remote_url.startswith(GITHUB_SSH_PREFIX):
        parts = remote_url[len(GITHUB_SSH_PREFIX):].split("/")
        return parts[0] if parts else None
    if GITHUB_HTTPS_MARKER in remote_url:
        return remote_url.split(GITHUB_HTTPS_MARKER, 1)[1].split("/")[0]
    return None

def _ahead_behind(ref, path, behind_ref=None):
    """Return (ahead, behind) commit counts relative to HEAD.
    ahead  = commits in HEAD not reachable from ref
    behind = commits in behind_ref (defaults to ref) not reachable from HEAD
    """
    behind_ref = behind_ref or ref
    ahead_out, _, rc = run_git(["rev-list", f"{ref}..HEAD", "--count"], path)
    if rc != 0 or not ahead_out.isdigit():
        return None, None
    behind_out, _, _ = run_git(["rev-list", f"HEAD..{behind_ref}", "--count"], path)
    behind = int(behind_out) if behind_out.isdigit() else None
    return int(ahead_out), behind

def check_repo(path):
    stdout, _, _ = run_git(["status", "--porcelain"], path)
    lines = stdout.splitlines() if stdout else []
    dirty_count  = sum(1 for line in lines if not line.startswith("??"))
    untracked_count = sum(1 for line in lines if line.startswith("??"))

    branch_out, _, _ = run_git(["branch", "--show-current"], path)
    default_ref = f"{REMOTE_NAME}/{branch_out}" if branch_out else None

    def _make_result(ahead, behind, used_ref=None):
        compare_ref = used_ref if used_ref != default_ref else None
        return dict(dirty=dirty_count, untracked=untracked_count,
                    branch=branch_out or "(detached)",
                    ahead=ahead, behind=behind, compare_ref=compare_ref)

    # Priority 1: configured tracking upstream (@{u})
    upstream_out, _, rc = run_git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], path)
    if rc == 0:
        ahead, behind = _ahead_behind("@{u}", path)
        return _make_result(ahead, behind, used_ref=upstream_out)

    # Priority 2: origin/<current-branch>
    if default_ref:
        ahead, behind = _ahead_behind(default_ref, path)
        if ahead is not None:
            return _make_result(ahead, behind, used_ref=default_ref)

    # Priority 3: merge-base with origin/main or origin/master
    for main_branch in DEFAULT_BRANCHES:
        main_ref = f"{REMOTE_NAME}/{main_branch}"
        base_out, _, rc = run_git(["merge-base", "HEAD", main_ref], path)
        if rc != 0 or not base_out:
            continue
        ahead, behind = _ahead_behind(base_out, path, behind_ref=main_ref)
        if ahead is not None:
            return _make_result(ahead, behind, used_ref=main_ref)

    return _make_result(None, None)

# ── Cell formatters ──────────────────────────────────────────────────────────
# Each returns (plain_text, colored_text). Plain text is used for column width
# calculations; colored text is what gets printed.

def fmt_dirty(count):
    if count == 0:
        return "✔", colorize("✔", GREEN)
    text = f"{count} dirty"
    return text, colorize(text, YELLOW)

def fmt_untracked(count):
    if count == 0:
        return "✔", colorize("✔", GREEN)
    text = f"{count} untracked"
    return text, colorize(text, YELLOW)

def fmt_has_remote(remote_url, compare_ref):
    if not remote_url:
        return "none", colorize("none", DIM)
    if compare_ref:
        return compare_ref, colorize(compare_ref, DIM)
    return "✔", colorize("✔", GREEN)

def fmt_unpushed(ahead, has_remote):
    if not has_remote:
        return "–", colorize("–", DIM)
    if ahead is None:
        return "?", colorize("?", DIM)
    if ahead == 0:
        return "✔", colorize("✔", GREEN)
    text = f"{ahead} unpushed"
    return text, colorize(text, RED)

def fmt_behind(behind, has_remote):
    if not has_remote:
        return "–", colorize("–", DIM)
    if behind is None:
        return "?", colorize("?", DIM)
    if behind == 0:
        return "✔", colorize("✔", GREEN)
    text = f"{behind} behind"
    return text, colorize(text, YELLOW)

# ── Duplicate remote detection ───────────────────────────────────────────────

def build_duplicate_labels(rows):
    """Given rows of (name, data, owner, remote_url), return a dict mapping
    repo name -> group number for repos that share a remote URL with at least
    one other repo. Repos with unique or no remotes are omitted from the dict.
    """
    url_counts = Counter(url for _, _, _, url in rows if url is not None)
    duplicated_urls = {url for url, count in url_counts.items() if count > 1}

    group_number_by_url = {}
    label_by_name = {}
    for name, _, _, url in rows:
        if url in duplicated_urls:
            if url not in group_number_by_url:
                group_number_by_url[url] = len(group_number_by_url) + 1
            label_by_name[name] = group_number_by_url[url]

    url_by_group = {num: url for url, num in group_number_by_url.items()}
    return label_by_name, url_by_group

# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    global USE_COLOR
    USE_COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ

    parser = argparse.ArgumentParser(
        description="Report git status of immediate subdirectories."
    )
    parser.add_argument("directory", help="Directory to scan for git repos")
    parser.add_argument(
        "--fetch-all", action="store_true",
        help="Run git fetch --all on each repo before checking remote status",
    )
    parser.add_argument(
        "--recurse", nargs="?", const=-1, type=int, metavar="DEPTH",
        help="Recurse into non-git directories; optional max depth (default: unlimited)",
    )
    args = parser.parse_args()

    directory = os.path.abspath(args.directory)
    if not os.path.isdir(directory):
        print(f"error: '{directory}' is not a directory", file=sys.stderr)
        sys.exit(1)

    counter = [0] if args.recurse is not None else None
    repos = find_repos(directory, directory, depth_remaining=args.recurse, counter=counter)
    if counter is not None:
        print(f"\r{'':<60}\r", end="", flush=True, file=sys.stderr)
        print(f"Searched {counter[0]} directories, found {len(repos)} repo(s).")

    if not repos:
        print("No git repositories found.")
        return

    if args.fetch_all:
        for i, (_, path) in enumerate(repos, 1):
            msg = f"  Fetching... {i}/{len(repos)}"
            print(f"\r{msg:<60}", end="", flush=True, file=sys.stderr)
            run_git(["fetch", "--all", "--quiet"], path)
        print(f"\r{'':<60}\r", end="", flush=True, file=sys.stderr)
        print(f"Fetched {len(repos)} repo(s).")

    github_user = get_github_user()

    rows = []
    for name, path in repos:
        data = check_repo(path)
        remote_url = get_remote_url(path)
        owner = owner_from_github_url(remote_url)
        rows.append((name, data, owner, remote_url))

    duplicate_labels, url_by_group = build_duplicate_labels(rows)

    def fmt_repo(name, branch):
        suffix = f":{branch}"
        dup = f" [{duplicate_labels[name]}]" if name in duplicate_labels else ""
        full_plain = name + suffix + dup
        if len(full_plain) > 25:
            plain = f"{name}{dup}\n    {suffix}"
            colored1 = colorize(name, BOLD) + dup
            colored2 = "    " + (colorize(suffix, DIM) if branch in DEFAULT_BRANCHES else suffix)
            colored = colored1 + "\n" + colored2
        else:
            plain = full_plain
            if branch in DEFAULT_BRANCHES:
                colored = colorize(name, BOLD) + colorize(suffix, DIM) + dup
            else:
                colored = colorize(name, BOLD) + suffix + dup
        return plain, colored

    def format_rows(subset):
        return [
            (
                fmt_repo(name, data["branch"]),
                fmt_dirty(data["dirty"]),
                fmt_untracked(data["untracked"]),
                fmt_has_remote(remote_url, data["compare_ref"]),
                fmt_unpushed(data["ahead"], remote_url is not None),
                fmt_behind(data["behind"], remote_url is not None),
            )
            for name, data, _, remote_url in subset
        ]

    def compute_widths(all_tables):
        widths = [len(header) for header in HEADERS]
        for table in all_tables:
            for row in table:
                for col_index, (plain, _) in enumerate(row):
                    widths[col_index] = max(widths[col_index], max(len(p) for p in plain.split("\n")))
        return widths

    def print_section(label, table, widths):
        if not table:
            return
        total_width = sum(widths) + len(COLUMN_SEPARATOR) * (len(HEADERS) - 1)

        heading = f"── {label} "
        print(colorize(heading + "─" * max(0, total_width - len(heading)), DIM))
        print(COLUMN_SEPARATOR.join(
            colorize(HEADERS[i].ljust(widths[i]), BOLD, DIM)
            for i in range(len(HEADERS))
        ))
        for idx, row in enumerate(table):
            if idx % 5 == 0:
                print(colorize("-" * total_width, DIM))
            repo_plain, repo_colored = row[0]
            if "\n" in repo_colored:
                p1, p2 = repo_plain.split("\n")
                c1, c2 = repo_colored.split("\n")
                print(c1)
                second_col = c2 + " " * (widths[0] - len(p2))
                other_cols = [
                    colored + " " * (widths[i] - len(plain))
                    for i, (plain, colored) in enumerate(row[1:], 1)
                ]
                print(COLUMN_SEPARATOR.join([second_col] + other_cols))
            else:
                first_col = repo_colored + " " * (widths[0] - len(repo_plain))
                other_cols = [
                    colored + " " * (widths[i] - len(plain))
                    for i, (plain, colored) in enumerate(row[1:], 1)
                ]
                print(COLUMN_SEPARATOR.join([first_col] + other_cols))

    if github_user:
        owned = [(name, data, owner, url) for name, data, owner, url in rows
                 if owner is None or owner.lower() == github_user.lower()]
        other = [(name, data, owner, url) for name, data, owner, url in rows
                 if owner is not None and owner.lower() != github_user.lower()]
        owned_table = format_rows(owned)
        other_table = format_rows(other)
        widths = compute_widths([owned_table, other_table])
        print_section(github_user, owned_table, widths)
        if owned and other:
            print()
        print_section("other", other_table, widths)
    else:
        table = format_rows(rows)
        widths = compute_widths([table])
        print_section("repos", table, widths)

    # Print duplicate legend
    if url_by_group:
        print()
        max_num_width = len(str(max(url_by_group)))
        total_width = sum(widths) + len(COLUMN_SEPARATOR) * (len(HEADERS) - 1)
        heading = "── duplicates "
        print(colorize(heading + "─" * max(0, total_width - len(heading)), DIM))
        for num in sorted(url_by_group):
            label = f"[{num}]".rjust(max_num_width + 2)
            print(f"{label} {url_by_group[num]}")


if __name__ == "__main__":
    main()
