from core.command_engine.models import GraphDocument


class IncrementalGraphBuilder:
    def merge(self, existing: GraphDocument, incoming: GraphDocument) -> GraphDocument:
        triple_keys = {(triple.subject, triple.predicate, triple.object) for triple in existing.triples}
        merged = list(existing.triples)
        for triple in incoming.triples:
            key = (triple.subject, triple.predicate, triple.object)
            if key not in triple_keys:
                triple_keys.add(key)
                merged.append(triple)

        existing.triples = merged
        existing.relations.update(incoming.relations)
        if incoming.source_analysis:
            existing.source_analysis = incoming.source_analysis
        return existing
