"""Validated tag hierarchy for an already authorization-filtered snapshot."""
from engines.paperless_ngx.tag_hierarchy import TagHierarchy

MAX_TAGS = 10000

class TagSnapshot:
    """Read-only traversal; caller MUST authorize every input node and edge.

    Rejects duplicate IDs, missing parents, cycles and oversized snapshots.
    Never use this helper as an authorization decision or deletion cascade.
    """
    def __init__(self, edges):
        parents = {}
        for node, parent in edges:
            if len(parents) >= MAX_TAGS:
                raise ValueError("Tag snapshot limit exceeded")
            if type(node) is not int or node <= 0 or (parent is not None and (type(parent) is not int or parent <= 0)):
                raise ValueError("Invalid tag identity")
            if node in parents:
                raise ValueError("Duplicate tag identity")
            parents[node] = parent
        for parent in parents.values():
            if parent is not None and parent not in parents:
                raise ValueError("Parent outside supplied snapshot")
        done = set()
        for node in parents:
            trail = set()
            current = node
            while current is not None and current not in done:
                if current in trail:
                    raise ValueError("Cyclic tag snapshot")
                trail.add(current)
                current = parents[current]
            done.update(trail)
        self._ids = frozenset(parents)
        self._engine = TagHierarchy(parents.items())

    def _check(self, node):
        if type(node) is not int or node not in self._ids:
            raise ValueError("Tag outside supplied snapshot")

    def ancestors(self, node):
        self._check(node)
        return tuple(self._engine.ancestors(self._engine.parents[node]))

    def descendants(self, node):
        self._check(node)
        return frozenset(self._engine.descendants([node]))

    def height(self, node):
        self._check(node)
        return self._engine.height(node)
