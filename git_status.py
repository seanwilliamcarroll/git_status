#!/usr/bin/env python3

import argparse
import os
import subprocess
import sys
from collections import Counter

# ── ANSI ─────────────────────────────────────────────────────────────────────

RESET  = "\033[0m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
GREEN  = "\033[32m"
YELLOW = "\033[33m"
RED    = "\033[31m"

def c(text, *codes):
    return "".join(codes) + str(text) + RESET

# ── Git / GitHub helpers ──────────────────────────────────────────────────────

def run_git(args, cwd=None):
    try:
        r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True)
        return r.stdout.strip(), r.stderr.strip(), r.returncode
    except PermissionError:
        return "", "", 1

def is_git_repo(path):
    _, _, rc = run_git(["rev-parse", "--git-dir"], path)
    return rc == 0

def get_github_user():
    """Return the GitHub username from git config or the gh CLI, or None."""
    out, _, rc = run_git(["config", "--global", "github.user"])
    if rc == 0 and out:
        return out
    try:
        r = subprocess.run(["gh", "api", "user", "--jq", ".login"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except FileNotFoundError:
        pass
    return None

def find_repos(base, directory, depth_remaining=None, counter=None):
    """Return (rel_name, abs_path) for git repos under directory.
    depth_remaining: None = no recursion, -1 = unlimited, N > 0 = N more levels.
    Stops descending into a directory the moment it's identified as a git repo.
    """
    try:
        entries = sorted(os.listdir(directory))
    except PermissionError:
        return []
    if counter is not None:
        counter[0] += 1
        msg = f"  Searching... {counter[0]} directories scanned"
        print(f"\r{msg:<60}", end="", flush=True, file=sys.stderr)
    repos = []
    for entry in entries:
        path = os.path.join(directory, entry)
        if not os.path.isdir(path):
            continue
        if is_git_repo(path):
            repos.append((os.path.relpath(path, base), path))
        elif depth_remaining is not None and depth_remaining != 0:
            next_depth = depth_remaining - 1 if depth_remaining > 0 else depth_remaining
            repos.extend(find_repos(base, path, next_depth, counter))
    return repos

def get_remote_url(path):
    """Return the raw origin remote URL, or None."""
    out, _, rc = run_git(["remote", "get-url", "origin"], cwd=path)
    return out if rc == 0 and out else None

def get_repo_owner(path):
    """Return the GitHub owner extracted from the origin remote URL, or None."""
    out = get_remote_url(path)
    if not out:
        return None
    # git@github.com:owner/repo.git
    if out.startswith("git@github.com:"):
        parts = out[len("git@github.com:"):].split("/")
        return parts[0] if parts else None
    # https://github.com/owner/repo.git
    if "github.com/" in out:
        return out.split("github.com/", 1)[1].split("/")[0]
    return None

def check_repo(path):
    stdout, _, _ = run_git(["status", "--porcelain"], path)
    lines = stdout.splitlines() if stdout else []
    n_modified  = sum(1 for l in lines if not l.startswith("??"))
    n_untracked = sum(1 for l in lines if l.startswith("??"))

    _, _, rc = run_git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], path)
    has_upstream = rc == 0

    ahead = behind = None
    no_upstream = False

    if has_upstream:
        out, _, _ = run_git(["rev-list", "@{u}..HEAD", "--count"], path)
        ahead = int(out) if out.isdigit() else 0
        out, _, _ = run_git(["rev-list", "HEAD..@{u}", "--count"], path)
        behind = int(out) if out.isdigit() else 0
    else:
        log, _, rc = run_git(["log", "--oneline", "-1"], path)
        no_upstream = rc == 0 and bool(log)

    return dict(
        modified=n_modified, untracked=n_untracked,
        ahead=ahead, behind=behind, no_upstream=no_upstream,
    )

# ── Cell formatters ───────────────────────────────────────────────────────────
# Each returns (plain_text, colored_text). Plain text is used for column width
# calculations; colored text is what gets printed.

def fmt_modified(n):
    if n == 0:
        return "✔", c("✔", GREEN)
    s = f"{n} modified"
    return s, c(s, YELLOW)

def fmt_untracked(n):
    if n == 0:
        return "✔", c("✔", GREEN)
    s = f"{n} untracked"
    return s, c(s, YELLOW)

def fmt_remote(ahead, no_upstream):
    if no_upstream:
        s = "no upstream"
        return s, c(s, DIM)
    if ahead is None or ahead == 0:
        return "✔", c("✔", GREEN)
    s = f"{ahead} unpushed"
    return s, c(s, RED)

def fmt_behind(behind):
    if behind is None:
        return "–", c("–", DIM)
    if behind == 0:
        return "✔", c("✔", GREEN)
    s = f"{behind} behind"
    return s, c(s, YELLOW)

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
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

    # Gather data; attach owner and remote URL for grouping
    rows = []
    for name, path in repos:
        data = check_repo(path)
        owner = get_repo_owner(path)
        remote_url = get_remote_url(path)
        rows.append((name, data, owner, remote_url))

    # Assign duplicate markers: repos sharing a remote URL get the same [N]
    url_counts = Counter(r[3] for r in rows if r[3] is not None)
    dup_urls = {url for url, count in url_counts.items() if count > 1}
    dup_index = {}
    dup_label = {}
    for name, _, _, url in rows:
        if url in dup_urls and url not in dup_index:
            dup_index[url] = len(dup_index) + 1
        if url in dup_index:
            dup_label[name] = dup_index[url]

    def display_name(name):
        if name in dup_label:
            return f"{name} [{dup_label[name]}]"
        return name

    def make_table(subset):
        HEADERS = ["repo", "changes", "untracked", "remote", "behind"]
        table = [
            (
                display_name(name),
                fmt_modified(d["modified"]),
                fmt_untracked(d["untracked"]),
                fmt_remote(d["ahead"], d["no_upstream"]),
                fmt_behind(d["behind"]),
            )
            for name, d, _, _ in subset
        ]
        widths = [len(h) for h in HEADERS]
        for row in table:
            widths[0] = max(widths[0], len(row[0]))
            for i, (plain, _) in enumerate(row[1:], 1):
                widths[i] = max(widths[i], len(plain))
        return HEADERS, table, widths

    SEP = "  "

    def print_section(label, subset):
        if not subset:
            return
        HEADERS, table, widths = make_table(subset)
        total_w = sum(widths) + len(SEP) * (len(HEADERS) - 1)
        # Section heading
        heading = f"── {label} "
        print(c(heading + "─" * max(0, total_w - len(heading)), DIM))
        # Column headers
        print(SEP.join(c(HEADERS[i].upper().ljust(widths[i]), BOLD, DIM)
                       for i in range(len(HEADERS))))
        # Rows
        for name, *cols in table:
            parts = [c(name.ljust(widths[0]), BOLD)]
            for i, (plain, colored) in enumerate(cols):
                parts.append(colored + " " * (widths[i + 1] - len(plain)))
            print(SEP.join(parts))

    if github_user:
        owned = [(n, d, o, u) for n, d, o, u in rows
                 if o is None or o.lower() == github_user.lower()]
        other = [(n, d, o, u) for n, d, o, u in rows
                 if o is not None and o.lower() != github_user.lower()]
        print_section(github_user, owned)
        if owned and other:
            print()
        print_section("other", other)
    else:
        print_section("repos", rows)


if __name__ == "__main__":
    main()
