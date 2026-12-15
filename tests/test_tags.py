import unittest
from unittest.mock import patch
from paperless_core.tags import TagSnapshot
from engines.paperless_ngx.tag_hierarchy import TagHierarchy

class TagSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.graph = TagSnapshot([(1,None),(2,1),(3,2),(4,1),(5,None)])

    def test_ancestors(self):
        self.assertEqual(self.graph.ancestors(3),(1,2))

    def test_root(self):
        self.assertEqual(self.graph.ancestors(1),())

    def test_descendants(self):
        self.assertEqual(self.graph.descendants(1),frozenset({2,3,4}))

    def test_leaf(self):
        self.assertEqual(self.graph.descendants(3),frozenset())

    def test_height(self):
        self.assertEqual(self.graph.height(1),2)

    def test_unknown(self):
        for f in (self.graph.ancestors,self.graph.descendants,self.graph.height):
            with self.assertRaises(ValueError): f(99)

    def test_missing_parent(self):
        with self.assertRaises(ValueError): TagSnapshot([(2,1)])

    def test_duplicate(self):
        with self.assertRaises(ValueError): TagSnapshot([(1,None),(1,None)])

    def test_cycle(self):
        with self.assertRaises(ValueError): TagSnapshot([(1,2),(2,1)])

    def test_self_cycle(self):
        with self.assertRaises(ValueError): TagSnapshot([(1,1)])

    def test_invalid_id(self):
        for edges in ([(True,None)],[(0,None)],[(1,False)],[(1,"2")]):
            with self.subTest(edges=edges),self.assertRaises(ValueError): TagSnapshot(edges)

    def test_limit(self):
        with patch("paperless_core.tags.MAX_TAGS",2):
            TagSnapshot([(1,None),(2,1)])
            with self.assertRaises(ValueError): TagSnapshot([(1,None),(2,1),(3,2)])

    def test_engine_expansion(self):
        engine=TagHierarchy([(1,None),(2,1),(3,2)])
        self.assertEqual(engine.with_ancestors([3]),{1,2,3})
        self.assertEqual(engine.with_descendants([1]),{1,2,3})
