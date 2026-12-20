# Contributing

Thanks for helping maintainers keep their queues sane.

## Getting started

```bash
git clone https://github.com/jaskaran331/pr-duplicate-radar
cd pr-duplicate-radar
PYTHONPATH=src python -m unittest discover -s tests
```

There are no runtime dependencies and the test suite uses only the standard
library, so a fresh checkout should pass immediately.

## Making changes

- Keep the scorer explainable. If a change makes two PRs cluster, a
  maintainer should be able to see why from the report's shared terms.
- Add a test for every scoring change, ideally with titles taken from a real
  duplicate pile-up (anonymised if the repository is private).
- Run the sample before opening a PR:
  `PYTHONPATH=src python -m pr_radar --input examples/sample-pull-requests.json`

## Reporting false positives

A cluster that groups genuinely different changes is the most useful bug
report this project can get. Please include the two PR titles and bodies
(or links, if public), the threshold you used, and whether
`--include-files` was on.
