# PR Duplicate Radar

**Find the same pull request submitted fourteen times — before it buries you.**

Automation is wonderful until it isn't. Coding agents, bots, and
well-meaning contributors can open the same fix again and again with slightly
different titles, and a maintainer ends up reviewing one change fourteen
times. PR Duplicate Radar scans a repository's pull requests, groups the
near-duplicates into clusters, and suggests which one to review first.

It never closes, merges, or comments on anything. It produces a report; the
maintainer decides.

```text
$ pr-radar jaskaran331/watch-hive

# Duplicate pull request report for jaskaran331/watch-hive

Scanned 16 pull requests at a similarity threshold of 0.35.
Found 1 cluster(s) covering 14 pull requests.
```

That is a real result: fourteen near-identical "prevent MediaCard
re-renders" pull requests (#10–#23), correctly separated from an unrelated
security fix and an analytics install in the same queue.

## Install

Requires Python 3.9+. There are no runtime dependencies.

```bash
pipx install git+https://github.com/jaskaran331/pr-duplicate-radar
# or, from a checkout:
pip install .
```

## Usage

```bash
# Scan open pull requests in a public repository
pr-radar owner/repo

# Private repository, or to raise the API rate limit
GITHUB_TOKEN=ghp_... pr-radar owner/repo

# Also compare changed-file lists (strongest duplicate signal,
# one extra API call per pull request)
pr-radar owner/repo --include-files

# Machine-readable output, and fail CI when duplicates pile up
pr-radar owner/repo --format json --fail-on-duplicates

# Offline: analyse a saved GitHub API response
pr-radar --input examples/sample-pull-requests.json
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--threshold` | `0.35` | Similarity (0–1) needed to group two PRs. Lower catches more, with more false positives. |
| `--state` | `open` | `open`, `closed`, or `all`. |
| `--include-files` | off | Compare changed-file overlap as well as text. |
| `--format` | `markdown` | `markdown` for humans, `json` for tooling. |
| `--output` | stdout | Write the report to a file. |
| `--fail-on-duplicates` | off | Exit `1` when clusters are found. |

## GitHub Action

Run it on a schedule and read the report in the job summary:

```yaml
name: Duplicate PR check
on:
  schedule:
    - cron: "0 9 * * 1" # Mondays
  workflow_dispatch:

permissions:
  pull-requests: read

jobs:
  radar:
    runs-on: ubuntu-latest
    steps:
      - uses: jaskaran331/pr-duplicate-radar@main
        with:
          threshold: "0.35"
          include-files: "true"
```

## How it works

The scoring is deliberately transparent — no embeddings, no black box, so a
maintainer can always see *why* two pull requests were grouped:

1. **Tokenize** titles and bodies: strip emoji, URLs, code fences, and
   automation boilerplate; stem words so *renders/rendering* and
   *toggle/toggled* compare equal.
2. **Score** each pair: title similarity carries the most weight, body
   similarity adds context, and changed-file overlap (with
   `--include-files`) is the strongest evidence two changes touch the same
   code. Similarity blends Jaccard with containment, so a short precise
   title still matches a long wordy one.
3. **Cluster** with union-find: if A≈B and B≈C, all three land together,
   which is exactly how a chain of bot retries drifts.
4. **Suggest a keeper**: ready-for-review over draft, a title that names
   the change over a vague one, a fuller description over a stub, recent
   activity as a tiebreak.

### Limitations

- Text similarity cannot prove two diffs are identical; `--include-files`
  gets closer, and the final call is always a human reading the diff.
- Two genuinely different fixes in the same component can cluster together
  at low thresholds. Raise `--threshold` if your queue is noisy.
- Very short or empty PR bodies give the scorer little to work with.

## Development

```bash
git clone https://github.com/jaskaran331/pr-duplicate-radar
cd pr-duplicate-radar
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m pr_radar --input examples/sample-pull-requests.json
```

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Good
first issues: better stemming for non-English titles, diff-content
similarity, and a `--since` filter for large queues.

## License

MIT — see [LICENSE](LICENSE).
