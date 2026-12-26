"""Relation type constants shared by the domain and graph stores."""

RELATION_TYPES: tuple[str, ...] = ("similar", "complementary", "alternative", "predefined")

STRUCTURAL_EDGE_TYPES: tuple[str, ...] = ("belongs_to", "implemented_in", "calls")

GRAPH_EDGE_TYPES: tuple[str, ...] = RELATION_TYPES + STRUCTURAL_EDGE_TYPES

SYMMETRIC_EDGE_TYPES = frozenset({"similar", "alternative"})
