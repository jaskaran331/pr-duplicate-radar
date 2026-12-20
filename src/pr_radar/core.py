"""Similarity scoring and clustering for pull requests.

The algorithm is deliberately transparent and dependency-free: maintainers can
read exactly why two pull requests were grouped together. Titles carry the
most weight, bodies add context, and changed-file overlap (when available) is
the strongest evidence that two changes touch the same code.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

# Words that appear in almost every pull request and therefore say little
# about what a change actually does. Automation boilerplate ("created
# automatically by ...") is stripped for the same reason: fourteen bot PRs
# should not look similar merely because they share a template.
STOPWORDS = frozenset(
    """
    a an and are as at be by for from in into is it its of on or that the
    this to when with without within
    add added adding change changed changes fix fixed fixes fixing
    improve improved improvement improvements optimize optimized optimization
    performance update updated updates
    pr pull request created automatically task started
    what why impact measurement summary changes made
    """.split()
)

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_+.-]*")
_URL_RE = re.compile(r"https?://\S+")
_CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)


def _fold(text: str) -> str:
    """Lower-case and strip accents/emoji so titles compare on words alone."""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_only = decomposed.encode("ascii", "ignore").decode("ascii")
    return ascii_only.lower()


def _stem(word: str) -> str:
    """A tiny suffix stemmer: renders/rendering and toggle/toggled must meet."""
    if word.endswith("ization"):
        word = word[: -len("ization")] + "ize"
    elif word.endswith("ized"):
        word = word[: -len("ized")] + "ize"
    elif word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("ing") and len(word) > 5:
        word = word[:-3]
    elif word.endswith("ed") and len(word) > 4:
        word = word[:-2]
    elif word.endswith("es") and len(word) > 4:
        word = word[:-2]
    elif word.endswith("s") and len(word) > 3:
        word = word[:-1]
    if word.endswith("e") and len(word) > 4:
        word = word[:-1]
    return word


_STEMMED_STOPWORDS = frozenset(_stem(word) for word in STOPWORDS)


def tokenize(text: str | None) -> frozenset[str]:
    """Turn free text into a set of meaningful tokens."""
    if not text:
        return frozenset()
    cleaned = _CODE_FENCE_RE.sub(" ", _URL_RE.sub(" ", _fold(text)))
    tokens = set()
    for raw in _TOKEN_RE.findall(cleaned):
        token = raw.strip("._-")
        # Split compound identifiers (watched_key, foo.bar, re-renders) so a
        # title naming the component matches a body naming the file.
        for part in re.split(r"[._\-/]+", token):
            piece = _stem(part)
            if len(piece) > 2 and piece not in _STEMMED_STOPWORDS:
                tokens.add(piece)
    return frozenset(tokens)


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _overlap(a: frozenset[str], b: frozenset[str]) -> float:
    """Share of the smaller set that also appears in the larger one.

    Jaccard alone punishes a short, precise title matched against a long,
    wordy one; overlap recognises that the short title is fully contained.
    """
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def _text_similarity(a: frozenset[str], b: frozenset[str]) -> float:
    return 0.55 * _jaccard(a, b) + 0.45 * _overlap(a, b)


@dataclass(frozen=True)
class PullRequest:
    number: int
    title: str
    body: str = ""
    url: str = ""
    author: str = ""
    draft: bool = False
    created_at: str = ""
    updated_at: str = ""
    files: tuple[str, ...] = ()
    labels: tuple[str, ...] = field(default=())

    @classmethod
    def from_github(cls, payload: dict) -> "PullRequest":
        user = payload.get("user") or {}
        labels = tuple(
            label.get("name", "") if isinstance(label, dict) else str(label)
            for label in payload.get("labels") or []
        )
        files = tuple(payload.get("files") or payload.get("changed_files") or ())
        return cls(
            number=int(payload["number"]),
            title=payload.get("title") or "",
            body=payload.get("body") or "",
            url=payload.get("html_url") or payload.get("url") or "",
            author=user.get("login", "") if isinstance(user, dict) else str(user),
            draft=bool(payload.get("draft")),
            created_at=payload.get("created_at") or "",
            updated_at=payload.get("updated_at") or "",
            files=files,
            labels=labels,
        )


@dataclass(frozen=True)
class Similarity:
    score: float
    title: float
    body: float
    files: float | None
    shared_terms: tuple[str, ...]


def similarity(a: PullRequest, b: PullRequest) -> Similarity:
    """Score how likely two pull requests attempt the same change (0..1)."""
    title_a, title_b = tokenize(a.title), tokenize(b.title)
    body_a, body_b = tokenize(a.body), tokenize(b.body)
    title_score = _text_similarity(title_a, title_b)
    body_score = _text_similarity(body_a, body_b)

    files_score: float | None = None
    if a.files and b.files:
        files_score = _jaccard(frozenset(a.files), frozenset(b.files))
        score = 0.50 * title_score + 0.25 * body_score + 0.25 * files_score
    else:
        # Without file data, titles must do more of the work.
        score = 0.68 * title_score + 0.32 * body_score

    shared = tuple(sorted((title_a & title_b) | (body_a & body_b)))[:12]
    return Similarity(
        score=round(score, 4),
        title=round(title_score, 4),
        body=round(body_score, 4),
        files=None if files_score is None else round(files_score, 4),
        shared_terms=shared,
    )


@dataclass
class Cluster:
    members: list[PullRequest]
    pairs: list[tuple[int, int, Similarity]]

    @property
    def suggested_keeper(self) -> PullRequest:
        """Pick the member a maintainer should probably review first.

        This is a suggestion, never an action: ready-for-review beats draft,
        a fuller description beats a stub, and recent activity breaks ties.
        """

        def rank(pr: PullRequest) -> tuple:
            updated = _parse_date(pr.updated_at) or _parse_date(pr.created_at)
            return (
                not pr.draft,
                # A title that actually names the change beats "[performance
                # improvement]" no matter how long its body is.
                len(tokenize(pr.title)) >= 3,
                min(len(pr.body), 2500),
                updated.timestamp() if updated else 0.0,
                -pr.number,
            )

        return max(self.members, key=rank)


def _parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def cluster_pull_requests(
    pull_requests: list[PullRequest], threshold: float = 0.35
) -> list[Cluster]:
    """Group pull requests whose pairwise similarity meets ``threshold``.

    Union-find clustering means A~B and B~C land in one cluster even when A
    and C are less alike — exactly how a chain of bot retries drifts.
    """
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")

    parent = list(range(len(pull_requests)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    matched_pairs: list[tuple[int, int, Similarity]] = []
    for i, left in enumerate(pull_requests):
        for j in range(i + 1, len(pull_requests)):
            result = similarity(left, pull_requests[j])
            if result.score >= threshold:
                union(i, j)
                matched_pairs.append((left.number, pull_requests[j].number, result))

    groups: dict[int, list[PullRequest]] = {}
    for index, pr in enumerate(pull_requests):
        groups.setdefault(find(index), []).append(pr)

    clusters = []
    for members in groups.values():
        if len(members) < 2:
            continue
        numbers = {pr.number for pr in members}
        pairs = [pair for pair in matched_pairs if pair[0] in numbers and pair[1] in numbers]
        clusters.append(
            Cluster(members=sorted(members, key=lambda pr: pr.number), pairs=pairs)
        )

    # Biggest pile-ups first: that is where maintainer time is leaking.
    clusters.sort(key=lambda cluster: (-len(cluster.members), cluster.members[0].number))
    return clusters
