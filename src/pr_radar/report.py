"""Render clustering results as Markdown (for humans) or JSON (for tools)."""

from __future__ import annotations

import json

from .core import Cluster


def to_dict(repo: str, total: int, threshold: float, clusters: list[Cluster]) -> dict:
    return {
        "repository": repo,
        "pull_requests_scanned": total,
        "threshold": threshold,
        "duplicate_clusters": [
            {
                "suggested_keeper": cluster.suggested_keeper.number,
                "members": [
                    {
                        "number": pr.number,
                        "title": pr.title,
                        "url": pr.url,
                        "author": pr.author,
                        "draft": pr.draft,
                        "created_at": pr.created_at,
                    }
                    for pr in cluster.members
                ],
                "pairs": [
                    {
                        "left": left,
                        "right": right,
                        "score": result.score,
                        "title_similarity": result.title,
                        "body_similarity": result.body,
                        "file_similarity": result.files,
                        "shared_terms": list(result.shared_terms),
                    }
                    for left, right, result in cluster.pairs
                ],
            }
            for cluster in clusters
        ],
    }


def to_json(repo: str, total: int, threshold: float, clusters: list[Cluster]) -> str:
    return json.dumps(to_dict(repo, total, threshold, clusters), indent=2)


def to_markdown(repo: str, total: int, threshold: float, clusters: list[Cluster]) -> str:
    lines = [
        f"# Duplicate pull request report for {repo}",
        "",
        f"Scanned **{total}** pull requests at a similarity threshold of **{threshold:.2f}**.",
        "",
    ]
    if not clusters:
        lines.append("No near-duplicate clusters found. The queue looks clean.")
        return "\n".join(lines) + "\n"

    duplicated = sum(len(cluster.members) for cluster in clusters)
    lines += [
        f"Found **{len(clusters)} cluster(s)** covering **{duplicated} pull requests**.",
        "",
        "> The suggested keeper is the one to review first. Nothing here closes "
        "or merges anything — that decision stays with the maintainer.",
        "",
    ]
    for index, cluster in enumerate(clusters, start=1):
        keeper = cluster.suggested_keeper
        lines += [
            f"## Cluster {index}: {len(cluster.members)} similar pull requests",
            "",
            f"**Suggested keeper:** #{keeper.number} — {keeper.title}",
            "",
            "| PR | Title | Author | Created |",
            "| --- | --- | --- | --- |",
        ]
        for pr in cluster.members:
            title = pr.title.replace("|", "\\|")
            label = f"[#{pr.number}]({pr.url})" if pr.url else f"#{pr.number}"
            marker = " ⭐" if pr.number == keeper.number else ""
            lines.append(
                f"| {label}{marker} | {title} | {pr.author or '—'} | {pr.created_at[:10]} |"
            )
        strongest = max(cluster.pairs, key=lambda pair: pair[2].score, default=None)
        if strongest:
            left, right, result = strongest
            terms = ", ".join(f"`{term}`" for term in result.shared_terms[:8])
            lines += [
                "",
                f"Strongest match: #{left} ↔ #{right} "
                f"(score {result.score:.2f}; title {result.title:.2f}, "
                f"body {result.body:.2f}"
                + (f", files {result.files:.2f}" if result.files is not None else "")
                + f"). Shared terms: {terms or '—'}.",
            ]
        lines.append("")
    return "\n".join(lines)
