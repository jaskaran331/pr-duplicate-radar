"""Command-line interface: ``pr-radar owner/repo``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .core import PullRequest, cluster_pull_requests
from .github import GitHubError, fetch_pull_requests
from .report import to_json, to_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-radar",
        description=(
            "Find near-duplicate pull requests — the same fix submitted again "
            "and again by bots or well-meaning contributors — and group them "
            "so a maintainer can review one and close the rest."
        ),
    )
    parser.add_argument("repo", nargs="?", help="Repository as owner/repo")
    parser.add_argument(
        "--input",
        type=Path,
        help="Read pull requests from a JSON file instead of the GitHub API "
        "(a GitHub API array, or an object with a 'pull_requests' list)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.35,
        help="Similarity needed to group two PRs, 0..1 (default: 0.35)",
    )
    parser.add_argument(
        "--state",
        choices=["open", "closed", "all"],
        default="open",
        help="Which pull requests to scan (default: open)",
    )
    parser.add_argument(
        "--include-files",
        action="store_true",
        help="Also compare changed-file lists (one extra API call per PR, "
        "but the strongest duplicate signal)",
    )
    parser.add_argument(
        "--format", choices=["markdown", "json"], default="markdown", help="Output format"
    )
    parser.add_argument("--output", type=Path, help="Write the report to this file")
    parser.add_argument(
        "--token-env",
        default="GITHUB_TOKEN",
        help="Environment variable holding a GitHub token (default: GITHUB_TOKEN)",
    )
    parser.add_argument(
        "--fail-on-duplicates",
        action="store_true",
        help="Exit with status 1 when duplicate clusters are found (for CI)",
    )
    return parser


def load_input(path: Path) -> list[PullRequest]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    items = payload["pull_requests"] if isinstance(payload, dict) else payload
    return [PullRequest.from_github(item) for item in items]


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.input:
        try:
            pull_requests = load_input(args.input)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"pr-radar: could not read {args.input}: {error}", file=sys.stderr)
            return 2
        repo_label = args.repo or str(args.input)
    elif args.repo:
        try:
            pull_requests = fetch_pull_requests(
                args.repo,
                state=args.state,
                token=os.environ.get(args.token_env) or None,
                include_files=args.include_files,
            )
        except GitHubError as error:
            print(f"pr-radar: {error}", file=sys.stderr)
            return 2
        repo_label = args.repo
    else:
        build_parser().print_usage(sys.stderr)
        print("pr-radar: give a repository as owner/repo, or use --input", file=sys.stderr)
        return 2

    try:
        clusters = cluster_pull_requests(pull_requests, threshold=args.threshold)
    except ValueError as error:
        print(f"pr-radar: {error}", file=sys.stderr)
        return 2

    render = to_json if args.format == "json" else to_markdown
    report = render(repo_label, len(pull_requests), args.threshold, clusters)
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        print(report, end="" if report.endswith("\n") else "\n")

    if clusters and args.fail_on_duplicates:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
