import re
from pathlib import Path
from typing import Dict, List, Sequence

from knowgraph.domain.models import SourceCommandAnalysis, SourceFunction


class CSourceAnalyzer:
    _function_pattern = re.compile(
        r"^\s*(?:static\s+)?(?:inline\s+)?(?:[\w\*\s]+?)\s+([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*\{",
        re.MULTILINE,
    )
    _call_pattern = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
    _ignored_tokens = {
        "if",
        "for",
        "while",
        "switch",
        "return",
        "sizeof",
    }

    def analyze_file(self, file_path: str) -> SourceCommandAnalysis:
        path = Path(file_path)
        text = path.read_text(encoding="utf-8")
        functions = self._extract_functions(text, str(path))
        function_map = {function.name: function for function in functions}

        primary_names = self._primary_function_names(function_map)
        primary_functions = [function_map[name] for name in primary_names if name in function_map]

        secondary_names = []
        for function in primary_functions:
            for callee in function.callees:
                if callee in function_map and callee not in primary_names and callee not in secondary_names:
                    secondary_names.append(callee)

        call_chain = {
            function.name: [callee for callee in function.callees if callee in function_map]
            for function in primary_functions
        }

        return SourceCommandAnalysis(
            command_name=path.stem,
            file_path=str(path),
            description=self._infer_purpose(text, path.stem),
            primary_functions=primary_functions,
            secondary_functions=[function_map[name] for name in secondary_names],
            call_chain=call_chain,
        )

    def _extract_functions(self, text: str, file_path: str) -> List[SourceFunction]:
        matches = list(self._function_pattern.finditer(text))
        functions: List[SourceFunction] = []
        for match in matches:
            name = match.group(1)
            body_start = match.end() - 1
            body_end = self._find_matching_brace(text, body_start)
            body = text[body_start + 1 : body_end]
            callees = self._extract_callees(body)
            line_number = text.count("\n", 0, match.start()) + 1
            functions.append(
                SourceFunction(
                    name=name,
                    line_number=line_number,
                    file_path=file_path,
                    body=body,
                    callees=callees,
                    purpose=self._infer_function_purpose(name, body),
                )
            )
        return functions

    def _extract_callees(self, body: str) -> List[str]:
        callees = []
        for token in self._call_pattern.findall(body):
            if token in self._ignored_tokens:
                continue
            if token not in callees:
                callees.append(token)
        return callees

    def _primary_function_names(self, function_map: Dict[str, SourceFunction]) -> Sequence[str]:
        priority = ["main", "process", "execute", "run", "parse"]
        selected = [name for name in priority if name in function_map]
        if selected:
            return selected

        public_functions = [name for name in function_map if not name.startswith("_")]
        return public_functions[:3]

    def _infer_purpose(self, text: str, command_name: str) -> str:
        help_match = re.search(r'"Usage:\s*([^"\\]+)', text)
        if help_match:
            return help_match.group(1).strip()

        comment_match = re.search(r"/\*\*(.*?)\*/", text, re.DOTALL)
        if comment_match:
            comment = " ".join(line.strip(" *") for line in comment_match.group(1).splitlines()).strip()
            if comment:
                return comment

        return f"Analyze the {command_name} command source and extract purpose from implementation."

    def _infer_function_purpose(self, name: str, body: str) -> str:
        if "usage" in body.lower() or "help" in body.lower():
            return f"{name} handles help or usage related logic."
        if "parse" in name.lower():
            return f"{name} parses command input or options."
        if "init" in name.lower():
            return f"{name} initializes command runtime state."
        if "main" == name:
            return "Primary command entry point."
        return f"{name} participates in the command execution flow."

    def _find_matching_brace(self, text: str, open_brace_index: int) -> int:
        depth = 0
        for index in range(open_brace_index, len(text)):
            char = text[index]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return index
        raise ValueError("Unbalanced braces in source file")
