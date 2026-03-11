# git_status

Scan a directory for git repos and report their status at a glance.

For each repo found, shows:
- **Repo** — repo name with current branch as `repo:branch` (`:main`/`:master` dimmed); wraps to two lines when the combined name exceeds 25 characters
- **Dirty** — staged/unstaged modifications to tracked files
- **Untracked** — files not in `.gitignore`
- **Remote** — whether the repo has a configured remote (shows the comparison ref if it differs from `origin/<branch>`)
- **Unpushed** — commits ahead of the remote branch (`–` = no remote, `?` = can't determine)
- **Behind** — commits behind the remote branch (`–` = no remote, `?` = can't determine)

Repos are grouped by ownership (yours vs. others) using your GitHub username from `git config --global github.user` or the `gh` CLI. Repos sharing the same remote URL are annotated with a matching `[N]` marker, and a legend is printed at the bottom.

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

## Color

Colors are enabled when stdout is a TTY. To force plain output, set the `NO_COLOR` environment variable (per [no-color.org](https://no-color.org)):

```bash
NO_COLOR=1 ./git_status.py ~/projects
```

Piping to another command (e.g. `| cat`) also disables colors automatically.

## Setup

Set your GitHub username so repos can be grouped as owned/other:

```bash
git config --global github.user <your-username>
```
