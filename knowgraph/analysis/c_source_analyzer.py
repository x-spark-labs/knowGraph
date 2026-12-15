"""Tree-sitter based C source analysis.

Replaces the previous regex/brace-matching implementation. Parses complete
translation units (.c and .h files), extracts function definitions, call
relationships across files, and primary/secondary functions.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from knowgraph.domain.models import SourceCommandAnalysis, SourceFunction

_PRIORITY_FUNCTIONS = ["main", "process", "execute", "run", "parse"]


class CSourceAnalyzer:
    def __init__(self) -> None:
        try:
            import tree_sitter_c
            from tree_sitter import Language, Parser
        except ImportError as exc:  # pragma: no cover - dependency hint
            raise RuntimeError(
                "tree-sitter is not installed; install the optional source extra: "
                "pip install -e '.[source]'"
            ) from exc
        self._parser = Parser(Language(tree_sitter_c.language()))

    def analyze_file(self, file_path: str, description: str = "") -> SourceCommandAnalysis:
        path = Path(file_path)
        text = path.read_text(encoding="utf-8")
        return self.analyze_sources(
            [(str(path), text)], command_name=path.stem, description=description
        )

    def analyze_sources(
        self,
        translation_units: Sequence[Tuple[str, str]],
        command_name: str,
        description: str = "",
    ) -> SourceCommandAnalysis:
        definitions: List[SourceFunction] = []
        for path, text in translation_units:
            source_bytes = text.encode("utf-8")
            tree = self._parser.parse(source_bytes)
            self._collect_definitions(tree.root_node, source_bytes, path, definitions)

        defined = {function.name: function for function in definitions}
        primary_names = self._primary_function_names(definitions)
        primary_set = set(primary_names)
        primary_functions = [defined[name] for name in primary_names if name in defined]

        secondary_names: List[str] = []
        for function in primary_functions:
            for callee in function.callees:
                if callee in defined and callee not in primary_set and callee not in secondary_names:
                    secondary_names.append(callee)

        call_chain = {
            function.name: [callee for callee in function.callees if callee in defined]
            for function in primary_functions
        }

        return SourceCommandAnalysis(
            command_name=command_name,
            file_path=", ".join(path for path, _text in translation_units),
            description=description or self._infer_description(translation_units, command_name),
            primary_functions=primary_functions,
            secondary_functions=[defined[name] for name in secondary_names],
            call_chain=call_chain,
        )

    # -- tree walking --------------------------------------------------------

    def _collect_definitions(
        self,
        root,
        source_bytes: bytes,
        path: str,
        definitions: List[SourceFunction],
    ) -> None:
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type == "function_definition":
                function = self._build_function(node, source_bytes, path)
                if function is not None:
                    definitions.append(function)
                continue
            stack.extend(node.children)

    def _build_function(self, node, source_bytes: bytes, path: str) -> Optional[SourceFunction]:
        declarator = node.child_by_field_name("declarator")
        name = self._declarator_name(declarator, source_bytes) if declarator is not None else None
        body = node.child_by_field_name("body")
        if not name or body is None:
            return None
        text = source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")
        return SourceFunction(
            name=name,
            line_number=node.start_point[0] + 1,
            file_path=path,
            body=text,
            callees=self._collect_callees(body, source_bytes),
            purpose=self._infer_function_purpose(name, text),
        )

    @staticmethod
    def _declarator_name(declarator, source_bytes: bytes) -> Optional[str]:
        node = declarator
        while node is not None and node.type != "identifier":
            node = node.child_by_field_name("declarator")
        if node is None:
            return None
        return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

    def _collect_callees(self, body, source_bytes: bytes) -> List[str]:
        callees: List[str] = []
        stack = [body]
        while stack:
            node = stack.pop()
            if node.type == "call_expression":
                target = node.child_by_field_name("function")
                name = None
                if target is not None:
                    if target.type == "identifier":
                        name = source_bytes[target.start_byte : target.end_byte].decode(
                            "utf-8", errors="replace"
                        )
                    elif target.type == "field_expression":
                        field = target.child_by_field_name("field")
                        if field is not None:
                            name = source_bytes[field.start_byte : field.end_byte].decode(
                                "utf-8", errors="replace"
                            )
                if name and name not in callees:
                    callees.append(name)
            stack.extend(node.children)
        return callees

    # -- heuristics ----------------------------------------------------------

    @staticmethod
    def _primary_function_names(definitions: List[SourceFunction]) -> List[str]:
        names = [function.name for function in definitions]
        selected = [name for name in _PRIORITY_FUNCTIONS if name in names]
        if selected:
            return selected
        public = [name for name in names if not name.startswith("_")]
        return public[:3]

    @staticmethod
    def _infer_description(
        translation_units: Sequence[Tuple[str, str]], command_name: str
    ) -> str:
        for _path, text in translation_units:
            help_match = re.search(r'"Usage:\s*([^"\\]+)', text)
            if help_match:
                return help_match.group(1).strip()
            comment_match = re.search(r"/\*\*(.*?)\*/", text, re.DOTALL)
            if comment_match:
                comment = " ".join(
                    line.strip(" *") for line in comment_match.group(1).splitlines()
                ).strip()
                if comment:
                    return comment
        return f"Analyze the {command_name} command source and extract purpose from implementation."

    @staticmethod
    def _infer_function_purpose(name: str, body: str) -> str:
        lowered = body.lower()
        if "usage" in lowered or "help" in lowered:
            return f"{name} handles help or usage related logic."
        if "parse" in name.lower():
            return f"{name} parses command input or options."
        if "init" in name.lower():
            return f"{name} initializes command runtime state."
        if name == "main":
            return "Primary command entry point."
        return f"{name} participates in the command execution flow."
