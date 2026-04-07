from typing import Iterable, List

from core.command_engine.models import Triple


class QueryOptimizer:
    def deduplicate_triples(self, triples: Iterable[Triple]) -> List[Triple]:
        seen = set()
        optimized = []
        for triple in triples:
            key = (triple.subject, triple.predicate, triple.object)
            if key in seen:
                continue
            seen.add(key)
            optimized.append(triple)
        return optimized
