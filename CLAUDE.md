# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Single-file Python CLI tool (`git_status.py`) that scans a directory for git repos and reports their status in a columnar table. No dependencies beyond the Python standard library.

## Running

```bash
./git_status.py <directory>
./git_status.py <directory> --recurse [DEPTH] --fetch-all
```

There is no build step, test suite, or linter configured.

## Architecture

Everything lives in `git_status.py`. Key sections:

- **Git helpers** — `run_git()` wraps subprocess calls; `find_repos()` handles recursive directory traversal with depth limiting and a progress counter
- **Data collection** — `check_repo()` runs `git status --porcelain` and `git rev-list` to gather modified/untracked/ahead/behind counts, with a three-tier fallback for ahead/behind: tracking upstream (`@{u}`), then `origin/<branch>`, then merge-base with `origin/main`; `get_remote_url()` and `owner_from_remote_url()` parse origin URLs for ownership grouping
- **Cell formatters** — `fmt_modified()`, `fmt_untracked()`, `fmt_has_remote()`, `fmt_unpushed()`, `fmt_behind()` each return `(plain_text, colored_text)` tuples; plain text is used for column width calculation, colored text for display
- **Table rendering** — `make_table()` builds formatted rows and computes column widths; `print_section()` prints a labeled section with header and aligned rows
- **Ownership grouping** — repos are split into owned vs other based on GitHub username (from `git config --global github.user` or `gh` CLI); repos with no remote are assumed owned
- **Duplicate detection** — `build_duplicate_labels()` assigns `[N]` markers to repos sharing the same remote URL

## Conventions

- ANSI color codes are used directly (no library). The `colorize()` function wraps text in codes and appends RESET.
- Progress status lines use `\r` overwriting on stderr during scanning/fetching, with a final summary printed to stdout.
- `run_git()` returns `("", "", 1)` on PermissionError so callers don't need to handle exceptions.
