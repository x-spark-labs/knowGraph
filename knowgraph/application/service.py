from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from knowgraph.analysis import CSourceAnalyzer, FunctionExtractor, RelationDetector
from knowgraph.application.document_builder import GraphBatchLoader
from knowgraph.domain.models import Command, CommandAnalysisResult, GraphDocument, Parameter
from knowgraph.infrastructure.live_collector import LiveCommandCollector, LiveCommandData
from knowgraph.infrastructure.neo4j_repository import Neo4jRepository
from knowgraph.infrastructure.sqlite_repository import SQLiteRepository
from knowgraph.infrastructure.translator import DescriptionTranslator
from knowgraph.parsing import CustomParser, ManPageParser, TldrParser


class CommandProcessingService:
    def __init__(
        self,
        custom_data_path: str = "data/custom",
        db_path: str = "data/knowgraph.db",
        neo4j_url: Optional[str] = None,
        neo4j_username: Optional[str] = None,
        neo4j_password: Optional[str] = None,
        neo4j_database: str = "neo4j",
    ):
        self.man_parser = ManPageParser()
        self.tldr_parser = TldrParser()
        self.custom_parser = CustomParser(custom_data_path)
        self.live_collector = LiveCommandCollector()
        self.description_translator = DescriptionTranslator()
        self.function_extractor = FunctionExtractor()
        self.relation_detector = RelationDetector()
        self.source_analyzer = CSourceAnalyzer()
        self.graph_loader = GraphBatchLoader()
        self.repository = SQLiteRepository(db_path)
        self.neo4j_repository = Neo4jRepository(
            url=neo4j_url,
            username=neo4j_username,
            password=neo4j_password,
            database=neo4j_database,
        )
        self._registry: Dict[str, Command] = {}

    def parse_command(self, source_type: str, content: str) -> Command:
        source_type = source_type.lower()
        if source_type == "man":
            return self.man_parser.parse(content)
        if source_type == "tldr":
            return self.tldr_parser.parse(content)
        if source_type == "json":
            return self.custom_parser.parse_json(content)
        if source_type in {"yaml", "yml"}:
            return self.custom_parser.parse_yaml(content)
        raise ValueError(f"Unsupported source type: {source_type}")

    def register_command(self, command: Command) -> Command:
        self._registry[command.name] = command
        return command

    def register_commands(self, commands: Iterable[Command]) -> None:
        for command in commands:
            self.register_command(command)

    def load_custom_commands(self) -> List[Command]:
        commands = self.custom_parser.parse_all()
        self.register_commands(commands)
        return commands

    def get_command(self, command_name: str) -> Optional[Command]:
        return self._registry.get(command_name)

    def enrich_command(self, command: Command) -> Command:
        command.functions = self.function_extractor.extract_functions(command.name)
        if command.category == "Uncategorized":
            command.category = self._infer_category(command)
        return command

    def analyze_registered_command(
        self, command_name: str, source_file: Optional[str] = None
    ) -> CommandAnalysisResult:
        command = self.get_command(command_name)
        if not command:
            raise KeyError(f"Command not registered: {command_name}")

        command = self.enrich_command(command)
        relations = self.relation_detector.detect_relations(command, self._registry)
        source_analysis = self.source_analyzer.analyze_file(source_file) if source_file else None
        return CommandAnalysisResult(
            command=command,
            function_calls=command.functions,
            relations=relations,
            source_analysis=source_analysis,
        )

    def ingest_source_file(
        self,
        source_file: str,
        man_content: str = "",
        tldr_content: str = "",
        category: Optional[str] = None,
        related_commands: Optional[List[str]] = None,
    ) -> GraphDocument:
        path = Path(source_file)
        analysis = self.source_analyzer.analyze_file(str(path))

        if man_content:
            command = self.parse_command("man", man_content)
        elif tldr_content:
            command = self.parse_command("tldr", tldr_content)
        else:
            command = Command(name=path.stem, description=analysis.description, source="source")

        command.description = command.description or analysis.description
        command.category = category or self._infer_category(command, analysis.description)
        command.related_commands = related_commands or command.related_commands
        self._localize_command(command)
        self.register_command(command)

        enriched = self.analyze_registered_command(command.name, str(path))
        document = self.graph_loader.build_document(
            enriched.command, enriched.source_analysis, enriched.relations
        )
        self.repository.save_graph_document(document)
        return document

    def ingest_live_command(
        self,
        command_name: str,
        category: Optional[str] = None,
        related_commands: Optional[List[str]] = None,
    ) -> GraphDocument:
        live_data = self.live_collector.collect(command_name)
        command = self._command_from_live_data(live_data)
        command.category = category or self._infer_category(command, live_data.help_content)
        command.related_commands = related_commands or command.related_commands
        self._localize_command(command)
        self.register_command(command)

        source_file = self._find_local_source_file(command.name)
        enriched = self.analyze_registered_command(command.name, str(source_file) if source_file else None)
        document = self.graph_loader.build_document(
            enriched.command,
            enriched.source_analysis,
            enriched.relations,
        )
        self.repository.save_graph_document(document)
        return document

    def persist_graph_document(self, document: GraphDocument) -> None:
        self.register_command(document.command)
        self.repository.save_graph_document(document)

    def get_persisted_graph_document(self, command_name: str) -> Optional[GraphDocument]:
        document = self.repository.load_graph_document(command_name)
        if document is not None:
            self.register_command(document.command)
        return document

    def list_persisted_commands(self) -> List[str]:
        return self.repository.list_commands()

    def list_persisted_documents(self) -> List[GraphDocument]:
        documents = []
        for command_name in self.list_persisted_commands():
            document = self.get_persisted_graph_document(command_name)
            if document is not None:
                documents.append(document)
        return documents

    def sync_command_to_neo4j(self, command_name: str) -> Dict:
        document = self.get_persisted_graph_document(command_name)
        if document is None:
            return {"ok": False, "reason": "command_not_found"}
        return self.neo4j_repository.sync_document(document)

    def build_graph_view(self, command_name: str) -> Optional[Dict]:
        document = self.get_persisted_graph_document(command_name)
        if document is None:
            return None

        nodes: Dict[str, Dict[str, str]] = {}
        edges = []

        def add_node(node_id: str, label: str, group: str) -> None:
            nodes.setdefault(node_id, {"id": node_id, "label": label, "group": group})

        add_node(document.command.name, document.command.name, "command")
        add_node(document.command.category, document.command.category, "category")
        edges.append(
            {"source": document.command.name, "target": document.command.category, "label": "belongs_to"}
        )

        for function in document.command.functions:
            add_node(function.name, function.name, "system_function")
            edges.append(
                {
                    "source": document.command.name,
                    "target": function.name,
                    "label": "calls_system_function",
                }
            )

        if document.source_analysis:
            for function in document.source_analysis.primary_functions:
                add_node(function.name, function.name, "primary_function")
                edges.append(
                    {"source": document.command.name, "target": function.name, "label": "has_primary_function"}
                )
            for function in document.source_analysis.secondary_functions:
                add_node(function.name, function.name, "secondary_function")
                edges.append(
                    {"source": document.command.name, "target": function.name, "label": "has_secondary_function"}
                )
            for source, targets in document.source_analysis.call_chain.items():
                add_node(source, source, "primary_function")
                for target in targets:
                    add_node(target, target, "secondary_function")
                    edges.append({"source": source, "target": target, "label": "calls"})

        for relation_type, related_names in document.relations.items():
            for related_name in related_names:
                add_node(related_name, related_name, "related_command")
                edges.append(
                    {"source": document.command.name, "target": related_name, "label": relation_type}
                )

        return {
            "command": document.command.name,
            "nodes": list(nodes.values()),
            "edges": edges,
            "neo4j_enabled": self.neo4j_repository.is_configured(),
        }

    def neo4j_status(self) -> Dict:
        return {
            "configured": self.neo4j_repository.is_configured(),
            "url": self.neo4j_repository.url,
            "database": self.neo4j_repository.database,
        }

    def _command_from_live_data(self, live_data: LiveCommandData) -> Command:
        command: Optional[Command] = None
        if live_data.man_content:
            command = self.parse_command("man", live_data.man_content)
        elif live_data.tldr_content:
            command = self.parse_command("tldr", live_data.tldr_content)

        if command is None or command.name in {"", "Unknown"}:
            command = self._parse_help_command(live_data.name, live_data.help_content)

        if command.name in {"", "Unknown"}:
            command.name = live_data.name
        if not command.description:
            command.description = live_data.summary
        if not command.usage:
            command.usage = self._extract_usage(live_data.help_content)
        if not command.parameters:
            command.parameters = self._extract_help_options(live_data.help_content)
        if not command.examples and live_data.tldr_content:
            command.examples = self.parse_command("tldr", live_data.tldr_content).examples

        command.source = "live"
        command.related_commands = live_data.related_commands
        command.metadata.update(live_data.metadata)
        return command

    def _parse_help_command(self, command_name: str, help_content: str) -> Command:
        return Command(
            name=command_name,
            description="",
            usage=self._extract_usage(help_content),
            parameters=self._extract_help_options(help_content),
            source="live",
        )

    def _extract_usage(self, text: str) -> str:
        lines = text.splitlines()
        usage_lines: List[str] = []
        collecting = False
        for line in lines:
            stripped = line.strip()
            if stripped.lower().startswith("usage:"):
                usage_lines.append(stripped)
                collecting = True
                continue
            if collecting and line.startswith((" ", "\t")) and stripped:
                usage_lines.append(stripped)
                continue
            if collecting:
                break
        return "\n".join(usage_lines)

    def _extract_help_options(self, text: str) -> List[Parameter]:
        parameters: List[Parameter] = []
        seen = set()
        pattern = r"^\s*((?:-[A-Za-z0-9?@],\s*)?--?[A-Za-z0-9][A-Za-z0-9-]*(?:[ =][A-Z_<][A-Z0-9_<>-]*)?)\s{2,}(.*)$"
        for line in text.splitlines():
            match = re.match(pattern, line)
            if not match:
                continue
            name = match.group(1).strip().rstrip(",")
            if name in seen:
                continue
            seen.add(name)
            parameters.append(Parameter(name=name, description=match.group(2).strip()))
        return parameters

    def _find_local_source_file(self, command_name: str) -> Optional[Path]:
        candidates: List[Path] = []
        source_root = os.getenv("KNOWGRAPH_SOURCE_DIR")
        if source_root:
            candidates.extend(
                [
                    Path(source_root) / f"{command_name}.c",
                    Path(source_root) / command_name / f"{command_name}.c",
                ]
            )

        project_root = Path(__file__).resolve().parents[2]
        candidates.append(project_root / "samples" / f"{command_name}.c")

        for candidate in candidates:
            if candidate.exists() and candidate.is_file():
                return candidate
        return None

    def _localize_command(self, command: Command) -> None:
        if command.description:
            command.metadata["description_original"] = command.description
            translated = self.description_translator.translate(command.description)
            if translated:
                command.metadata["description_zh"] = translated

    def _infer_category(self, command: Command, extra_text: str = "") -> str:
        text = f"{command.name} {command.description} {extra_text}".lower()
        category_rules = {
            "File Management": ["file", "directory", "copy", "move", "list", "remove"],
            "Text Processing": ["text", "pattern", "regex", "line", "sort", "uniq"],
            "System Information": ["system", "process", "memory", "disk", "status"],
            "Networking": ["network", "ssh", "remote", "socket"],
        }
        for category, keywords in category_rules.items():
            if any(keyword in text for keyword in keywords):
                return category
        return command.category or "Uncategorized"


