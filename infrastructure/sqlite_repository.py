import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

from core.command_engine.models import (
    Command,
    FunctionCall,
    GraphDocument,
    Parameter,
    SourceCommandAnalysis,
    SourceFunction,
    Triple,
)


class SQLiteRepository:
    def __init__(self, db_path: str = "data/knowgraph.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def save_graph_document(self, document: GraphDocument) -> None:
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.cursor()
            self._upsert_command(cursor, document.command)
            self._replace_function_calls(cursor, document.command)
            self._replace_relations(cursor, document.command.name, document.relations)
            self._replace_triples(cursor, document.command.name, document.triples)
            self._replace_source_analysis(cursor, document.command.name, document.source_analysis)
            connection.commit()

    def load_graph_document(self, command_name: str) -> Optional[GraphDocument]:
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()
            command_row = cursor.execute(
                """
                SELECT name, description, usage, category, source, metadata
                FROM commands
                WHERE name = ?
                """,
                (command_name,),
            ).fetchone()
            if command_row is None:
                return None

            command = self._load_command(cursor, command_row)
            relations = self._load_relations(cursor, command_name)
            triples = self._load_triples(cursor, command_name)
            source_analysis = self._load_source_analysis(cursor, command_name)
            return GraphDocument(
                command=command,
                relations=relations,
                triples=triples,
                source_analysis=source_analysis,
            )

    def list_commands(self) -> List[str]:
        with sqlite3.connect(self.db_path) as connection:
            rows = connection.execute("SELECT name FROM commands ORDER BY name").fetchall()
            return [row[0] for row in rows]

    def load_all_graph_documents(self) -> List[GraphDocument]:
        return [
            document
            for command_name in self.list_commands()
            if (document := self.load_graph_document(command_name)) is not None
        ]

    def _initialize(self) -> None:
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.cursor()
            cursor.executescript(
                """
                CREATE TABLE IF NOT EXISTS commands (
                    name TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    usage TEXT NOT NULL,
                    category TEXT NOT NULL,
                    source TEXT NOT NULL,
                    metadata TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS command_examples (
                    command_name TEXT NOT NULL,
                    example_text TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    PRIMARY KEY (command_name, position)
                );

                CREATE TABLE IF NOT EXISTS command_parameters (
                    command_name TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    is_required INTEGER NOT NULL,
                    default_value TEXT,
                    position INTEGER NOT NULL,
                    PRIMARY KEY (command_name, position)
                );

                CREATE TABLE IF NOT EXISTS command_related (
                    command_name TEXT NOT NULL,
                    related_name TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    PRIMARY KEY (command_name, position)
                );

                CREATE TABLE IF NOT EXISTS function_calls (
                    command_name TEXT NOT NULL,
                    function_name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    source TEXT NOT NULL,
                    line_number INTEGER,
                    depth INTEGER NOT NULL,
                    parameters_json TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    PRIMARY KEY (command_name, position)
                );

                CREATE TABLE IF NOT EXISTS command_relations (
                    command_name TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    related_name TEXT NOT NULL,
                    PRIMARY KEY (command_name, relation_type, related_name)
                );

                CREATE TABLE IF NOT EXISTS triples (
                    command_name TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    predicate TEXT NOT NULL,
                    object TEXT NOT NULL,
                    attributes_json TEXT NOT NULL,
                    PRIMARY KEY (command_name, subject, predicate, object)
                );

                CREATE TABLE IF NOT EXISTS source_analysis (
                    command_name TEXT PRIMARY KEY,
                    file_path TEXT NOT NULL,
                    description TEXT NOT NULL,
                    call_chain_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS source_functions (
                    command_name TEXT NOT NULL,
                    function_name TEXT NOT NULL,
                    line_number INTEGER NOT NULL,
                    file_path TEXT NOT NULL,
                    body TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    function_level TEXT NOT NULL,
                    callees_json TEXT NOT NULL,
                    PRIMARY KEY (command_name, function_name, function_level)
                );
                """
            )
            connection.commit()

    def _upsert_command(self, cursor: sqlite3.Cursor, command: Command) -> None:
        cursor.execute(
            """
            INSERT INTO commands(name, description, usage, category, source, metadata)
            VALUES(?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                description = excluded.description,
                usage = excluded.usage,
                category = excluded.category,
                source = excluded.source,
                metadata = excluded.metadata
            """,
            (
                command.name,
                command.description,
                command.usage,
                command.category,
                command.source,
                json.dumps(command.metadata, ensure_ascii=True),
            ),
        )

        cursor.execute("DELETE FROM command_examples WHERE command_name = ?", (command.name,))
        cursor.execute("DELETE FROM command_parameters WHERE command_name = ?", (command.name,))
        cursor.execute("DELETE FROM command_related WHERE command_name = ?", (command.name,))

        for index, example in enumerate(command.examples):
            cursor.execute(
                "INSERT INTO command_examples(command_name, example_text, position) VALUES(?, ?, ?)",
                (command.name, example, index),
            )

        for index, parameter in enumerate(command.parameters):
            cursor.execute(
                """
                INSERT INTO command_parameters(
                    command_name, name, description, is_required, default_value, position
                ) VALUES(?, ?, ?, ?, ?, ?)
                """,
                (
                    command.name,
                    parameter.name,
                    parameter.description,
                    1 if parameter.is_required else 0,
                    parameter.default,
                    index,
                ),
            )

        for index, related_name in enumerate(command.related_commands):
            cursor.execute(
                "INSERT INTO command_related(command_name, related_name, position) VALUES(?, ?, ?)",
                (command.name, related_name, index),
            )

    def _replace_function_calls(self, cursor: sqlite3.Cursor, command: Command) -> None:
        cursor.execute("DELETE FROM function_calls WHERE command_name = ?", (command.name,))
        for index, function in enumerate(command.functions):
            cursor.execute(
                """
                INSERT INTO function_calls(
                    command_name, function_name, description, source, line_number, depth, parameters_json, position
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    command.name,
                    function.name,
                    function.description,
                    function.source,
                    function.line_number,
                    function.depth,
                    json.dumps([parameter.model_dump() for parameter in function.parameters], ensure_ascii=True),
                    index,
                ),
            )

    def _replace_relations(
        self, cursor: sqlite3.Cursor, command_name: str, relations: Dict[str, List[str]]
    ) -> None:
        cursor.execute("DELETE FROM command_relations WHERE command_name = ?", (command_name,))
        for relation_type, related_names in relations.items():
            for related_name in related_names:
                cursor.execute(
                    """
                    INSERT INTO command_relations(command_name, relation_type, related_name)
                    VALUES(?, ?, ?)
                    """,
                    (command_name, relation_type, related_name),
                )

    def _replace_triples(self, cursor: sqlite3.Cursor, command_name: str, triples: List[Triple]) -> None:
        cursor.execute("DELETE FROM triples WHERE command_name = ?", (command_name,))
        for triple in triples:
            cursor.execute(
                """
                INSERT INTO triples(command_name, subject, predicate, object, attributes_json)
                VALUES(?, ?, ?, ?, ?)
                """,
                (
                    command_name,
                    triple.subject,
                    triple.predicate,
                    triple.object,
                    json.dumps(triple.attributes, ensure_ascii=True),
                ),
            )

    def _replace_source_analysis(
        self,
        cursor: sqlite3.Cursor,
        command_name: str,
        source_analysis: Optional[SourceCommandAnalysis],
    ) -> None:
        cursor.execute("DELETE FROM source_analysis WHERE command_name = ?", (command_name,))
        cursor.execute("DELETE FROM source_functions WHERE command_name = ?", (command_name,))
        if source_analysis is None:
            return

        cursor.execute(
            """
            INSERT INTO source_analysis(command_name, file_path, description, call_chain_json)
            VALUES(?, ?, ?, ?)
            """,
            (
                command_name,
                source_analysis.file_path,
                source_analysis.description,
                json.dumps(source_analysis.call_chain, ensure_ascii=True),
            ),
        )

        self._insert_source_functions(
            cursor, command_name, source_analysis.primary_functions, "primary"
        )
        self._insert_source_functions(
            cursor, command_name, source_analysis.secondary_functions, "secondary"
        )

    def _insert_source_functions(
        self,
        cursor: sqlite3.Cursor,
        command_name: str,
        functions: List[SourceFunction],
        function_level: str,
    ) -> None:
        for function in functions:
            cursor.execute(
                """
                INSERT INTO source_functions(
                    command_name, function_name, line_number, file_path, body, purpose, function_level, callees_json
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    command_name,
                    function.name,
                    function.line_number,
                    function.file_path,
                    function.body,
                    function.purpose,
                    function_level,
                    json.dumps(function.callees, ensure_ascii=True),
                ),
            )

    def _load_command(self, cursor: sqlite3.Cursor, row: sqlite3.Row) -> Command:
        command_name = row["name"]
        examples = [
            result["example_text"]
            for result in cursor.execute(
                "SELECT example_text FROM command_examples WHERE command_name = ? ORDER BY position",
                (command_name,),
            ).fetchall()
        ]
        parameters = [
            Parameter(
                name=result["name"],
                description=result["description"],
                is_required=bool(result["is_required"]),
                default=result["default_value"],
            )
            for result in cursor.execute(
                """
                SELECT name, description, is_required, default_value
                FROM command_parameters
                WHERE command_name = ?
                ORDER BY position
                """,
                (command_name,),
            ).fetchall()
        ]
        related_commands = [
            result["related_name"]
            for result in cursor.execute(
                "SELECT related_name FROM command_related WHERE command_name = ? ORDER BY position",
                (command_name,),
            ).fetchall()
        ]
        functions = [
            FunctionCall(
                name=result["function_name"],
                description=result["description"],
                source=result["source"],
                line_number=result["line_number"],
                depth=result["depth"],
                parameters=[Parameter(**item) for item in json.loads(result["parameters_json"])],
            )
            for result in cursor.execute(
                """
                SELECT function_name, description, source, line_number, depth, parameters_json
                FROM function_calls
                WHERE command_name = ?
                ORDER BY position
                """,
                (command_name,),
            ).fetchall()
        ]
        return Command(
            name=command_name,
            description=row["description"],
            usage=row["usage"],
            category=row["category"],
            examples=examples,
            parameters=parameters,
            related_commands=related_commands,
            functions=functions,
            source=row["source"],
            metadata=json.loads(row["metadata"]),
        )

    def _load_relations(self, cursor: sqlite3.Cursor, command_name: str) -> Dict[str, List[str]]:
        relations: Dict[str, List[str]] = {}
        rows = cursor.execute(
            """
            SELECT relation_type, related_name
            FROM command_relations
            WHERE command_name = ?
            ORDER BY relation_type, related_name
            """,
            (command_name,),
        ).fetchall()
        for row in rows:
            relations.setdefault(row["relation_type"], []).append(row["related_name"])
        return relations

    def _load_triples(self, cursor: sqlite3.Cursor, command_name: str) -> List[Triple]:
        rows = cursor.execute(
            """
            SELECT subject, predicate, object, attributes_json
            FROM triples
            WHERE command_name = ?
            ORDER BY subject, predicate, object
            """,
            (command_name,),
        ).fetchall()
        return [
            Triple(
                subject=row["subject"],
                predicate=row["predicate"],
                object=row["object"],
                attributes=json.loads(row["attributes_json"]),
            )
            for row in rows
        ]

    def _load_source_analysis(
        self, cursor: sqlite3.Cursor, command_name: str
    ) -> Optional[SourceCommandAnalysis]:
        row = cursor.execute(
            """
            SELECT file_path, description, call_chain_json
            FROM source_analysis
            WHERE command_name = ?
            """,
            (command_name,),
        ).fetchone()
        if row is None:
            return None

        primary_functions = self._load_source_functions(cursor, command_name, "primary")
        secondary_functions = self._load_source_functions(cursor, command_name, "secondary")
        return SourceCommandAnalysis(
            command_name=command_name,
            file_path=row["file_path"],
            description=row["description"],
            call_chain=json.loads(row["call_chain_json"]),
            primary_functions=primary_functions,
            secondary_functions=secondary_functions,
        )

    def _load_source_functions(
        self, cursor: sqlite3.Cursor, command_name: str, function_level: str
    ) -> List[SourceFunction]:
        rows = cursor.execute(
            """
            SELECT function_name, line_number, file_path, body, purpose, callees_json
            FROM source_functions
            WHERE command_name = ? AND function_level = ?
            ORDER BY line_number, function_name
            """,
            (command_name, function_level),
        ).fetchall()
        return [
            SourceFunction(
                name=row["function_name"],
                line_number=row["line_number"],
                file_path=row["file_path"],
                body=row["body"],
                purpose=row["purpose"],
                callees=json.loads(row["callees_json"]),
            )
            for row in rows
        ]
