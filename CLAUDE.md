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

- **Constants** — `GITHUB_SSH_PREFIX`, `GITHUB_HTTPS_MARKER`, `DEFAULT_BRANCHES`, `REMOTE_NAME`, `COLUMN_SEPARATOR`, `HEADERS` at module level
- **Git helpers** — `run_git()` wraps subprocess calls; `_scan_dirs()` is a pure generator for recursive traversal; `find_repos()` wraps it with optional progress reporting
- **Data collection** — `check_repo()` runs `git status --porcelain` and `git rev-list` to gather dirty/untracked/ahead/behind counts and the current branch, with a three-tier fallback for ahead/behind: tracking upstream (`@{u}`), then `origin/<branch>`, then merge-base with `origin/main`; `get_remote_url()` and `owner_from_github_url()` parse origin URLs for ownership grouping
- **Cell formatters** — `fmt_repo()`, `fmt_dirty()`, `fmt_untracked()`, `fmt_has_remote()`, `fmt_unpushed()`, `fmt_behind()` each return `(plain_text, colored_text)` tuples; plain text is used for column width calculation, colored text for display; `fmt_repo` renders `name:branch` with dimmed suffix for default branches; `fmt_unpushed`/`fmt_behind` distinguish "no remote" (`–`) from "can't determine" (`?`)
- **Table rendering** — `format_rows()` builds formatted row tuples; `compute_widths()` calculates column widths across all sections for alignment; `print_section()` prints a labeled section with header and aligned rows
- **Ownership grouping** — repos are split into owned vs other based on GitHub username (from `git config --global github.user` or `gh` CLI with 2s timeout); repos with no remote are assumed owned
- **Duplicate detection** — `build_duplicate_labels()` assigns `[N]` markers to repos sharing the same remote URL and returns a legend mapping (number → URL) printed after all sections

## Conventions

- ANSI color codes are used directly (no library). The `colorize()` function wraps text in codes and appends RESET. Color is auto-disabled when stdout is not a TTY or `NO_COLOR` env var is set.
- Progress status lines use `\r` overwriting on stderr during scanning/fetching, with a final summary printed to stdout.
- `run_git()` returns `("", "", 1)` on PermissionError so callers don't need to handle exceptions.
- Column headers are lowercase: `repo  dirty  untracked  remote  unpushed  behind`
