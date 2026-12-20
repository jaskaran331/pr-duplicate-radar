"""Find near-duplicate pull requests before they bury a maintainer."""

from .core import PullRequest, Similarity, cluster_pull_requests, similarity

__all__ = ["PullRequest", "Similarity", "cluster_pull_requests", "similarity"]
__version__ = "0.1.0"
