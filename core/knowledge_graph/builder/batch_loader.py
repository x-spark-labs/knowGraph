from typing import Dict, List, Optional

from core.command_engine.models import Command, GraphDocument, SourceCommandAnalysis, Triple


class GraphBatchLoader:
    def build_document(
        self,
        command: Command,
        source_analysis: Optional[SourceCommandAnalysis],
        relations: Dict[str, List[str]],
    ) -> GraphDocument:
        triples = self._build_triples(command, source_analysis, relations)
        return GraphDocument(
            command=command,
            source_analysis=source_analysis,
            relations=relations,
            triples=triples,
        )

    def _build_triples(
        self,
        command: Command,
        source_analysis: Optional[SourceCommandAnalysis],
        relations: Dict[str, List[str]],
    ) -> List[Triple]:
        triples = [
            Triple(subject=command.name, predicate="described_as", object=command.description),
            Triple(subject=command.name, predicate="belongs_to", object=command.category),
        ]

        for example in command.examples:
            triples.append(Triple(subject=command.name, predicate="has_usage", object=example))

        for function in command.functions:
            triples.append(Triple(subject=command.name, predicate="calls_system_function", object=function.name))

        if source_analysis:
            for primary in source_analysis.primary_functions:
                triples.append(Triple(subject=command.name, predicate="has_primary_function", object=primary.name))
                for callee in source_analysis.call_chain.get(primary.name, []):
                    triples.append(Triple(subject=primary.name, predicate="calls", object=callee))

            for secondary in source_analysis.secondary_functions:
                triples.append(Triple(subject=command.name, predicate="has_secondary_function", object=secondary.name))

        for relation_type, related_commands in relations.items():
            for related in related_commands:
                triples.append(Triple(subject=command.name, predicate=relation_type, object=related))

        return self._deduplicate_triples(triples)

    def _deduplicate_triples(self, triples: List[Triple]) -> List[Triple]:
        deduplicated: List[Triple] = []
        seen = set()
        for triple in triples:
            key = (triple.subject, triple.predicate, triple.object)
            if key in seen:
                continue
            seen.add(key)
            deduplicated.append(triple)
        return deduplicated
