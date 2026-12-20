import unittest

from pr_radar.core import PullRequest, cluster_pull_requests, similarity, tokenize


def pr(number, title, body="", **kwargs):
    return PullRequest(number=number, title=title, body=body, **kwargs)


class TokenizeTests(unittest.TestCase):
    def test_strips_emoji_and_stopwords(self):
        tokens = tokenize("⚡ Bolt: Prevent O(N) MediaCard re-renders on watched toggle")
        self.assertIn("mediacard", tokens)
        # Stemmed, so watched/watching and renders/rendering compare equal.
        self.assertIn("watch", tokens)
        self.assertIn("render", tokens)
        self.assertNotIn("on", tokens)

    def test_empty_text(self):
        self.assertEqual(tokenize(""), frozenset())
        self.assertEqual(tokenize(None), frozenset())


class SimilarityTests(unittest.TestCase):
    def test_near_duplicate_titles_score_high(self):
        a = pr(1, "Prevent O(N) MediaCard re-renders on watched toggle",
               "Memoize MediaCard so toggling watched does not re-render every card.")
        b = pr(2, "Optimize MediaCard rendering to prevent O(N) re-renders",
               "Custom memo equality so only the toggled MediaCard re-renders.")
        self.assertGreater(similarity(a, b).score, 0.45)

    def test_unrelated_prs_score_low(self):
        a = pr(1, "Fix unvalidated openExternal vulnerability")
        b = pr(2, "Install Vercel Web Analytics")
        self.assertLess(similarity(a, b).score, 0.2)

    def test_shared_files_raise_score(self):
        a = pr(1, "Speed up the list", files=("src/Card.tsx", "src/List.tsx"))
        b = pr(2, "Make the list faster", files=("src/Card.tsx", "src/List.tsx"))
        c = pr(3, "Make the list faster", files=("docs/readme.md",))
        self.assertGreater(similarity(a, b).score, similarity(a, c).score)


class ClusterTests(unittest.TestCase):
    def test_groups_duplicates_and_leaves_singletons(self):
        prs = [
            pr(10, "Prevent O(N) MediaCard re-renders on watched toggle",
               "Memoize MediaCard; watched toggle re-renders every card."),
            pr(11, "Optimize MediaCard rendering to prevent O(N) re-renders",
               "Only the toggled MediaCard should re-render when watched changes."),
            pr(12, "MediaCard memoization fix for watched state",
               "Stop MediaCard re-renders when the watched map changes."),
            pr(7, "Fix unvalidated openExternal vulnerability"),
            pr(1, "Install Vercel Web Analytics"),
        ]
        clusters = cluster_pull_requests(prs, threshold=0.35)
        self.assertEqual(len(clusters), 1)
        self.assertEqual([member.number for member in clusters[0].members], [10, 11, 12])

    def test_keeper_prefers_ready_and_described(self):
        prs = [
            pr(1, "Prevent MediaCard re-renders", "", draft=True),
            pr(2, "Prevent MediaCard re-renders on watched toggle",
               "A thorough explanation of the memoization change and its impact."),
        ]
        clusters = cluster_pull_requests(prs, threshold=0.3)
        self.assertEqual(clusters[0].suggested_keeper.number, 2)

    def test_rejects_bad_threshold(self):
        with self.assertRaises(ValueError):
            cluster_pull_requests([], threshold=0)


if __name__ == "__main__":
    unittest.main()
