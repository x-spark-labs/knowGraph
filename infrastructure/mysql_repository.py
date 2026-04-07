from typing import List

from core.command_engine.models import GraphDocument, Triple


class MySQLRepository:
    def build_insert_statements(self, document: GraphDocument) -> List[str]:
        statements = []
        for triple in document.triples:
            statements.append(self._triple_insert_sql(triple))
        return statements

    def _triple_insert_sql(self, triple: Triple) -> str:
        return (
            "INSERT INTO command_triples(subject, predicate, object) "
            f"VALUES ('{triple.subject}', '{triple.predicate}', '{triple.object}');"
        )
