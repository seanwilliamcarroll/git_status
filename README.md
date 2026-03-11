# git_status

Scan a directory for git repos and report their status at a glance.

For each repo found, shows:
- **Changes** — staged/unstaged modifications to tracked files
- **Untracked** — files not in `.gitignore`
- **Remote** — whether the repo has a configured remote (shows the comparison ref if it differs from `origin/<branch>`)
- **Unpushed** — commits ahead of the remote branch
- **Behind** — commits behind the remote branch

Repos are grouped by ownership (yours vs. others) using your GitHub username from `git config --global github.user` or the `gh` CLI. Repos sharing the same remote URL are annotated with a matching `[N]` marker.

## Usage

```
./git_status.py <directory>
```

### Options

| Flag | Description |
|---|---|
| `--fetch-all` | Run `git fetch --all` on each repo first (updates behind counts) |
| `--recurse [DEPTH]` | Search non-git subdirectories for nested repos. Optional depth limit. |

### Examples

```bash
# Check all repos in ~/projects
./git_status.py ~/projects

# Recurse into nested directories, fetch latest remote state
./git_status.py ~/projects --recurse --fetch-all

# Recurse at most 2 levels deep
./git_status.py ~/projects --recurse 2
```

## Setup

Set your GitHub username so repos can be grouped as owned/other:

```bash
git config --global github.user <your-username>
```
