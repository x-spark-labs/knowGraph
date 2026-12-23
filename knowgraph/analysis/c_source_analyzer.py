"""Tree-sitter based C source analysis.

Replaces the previous regex/brace-matching implementation. Parses complete
translation units (.c and .h files), extracts function definitions, call
relationships across files, and primary/secondary functions.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from knowgraph.domain.models import SourceCommandAnalysis, SourceFunction

_PRIORITY_FUNCTIONS = ["main", "process", "execute", "run", "parse"]
_MAX_REACHABLE_FUNCTIONS = 40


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

        by_name: Dict[str, List[SourceFunction]] = {}
        for function in definitions:
            by_name.setdefault(function.name, []).append(function)

        primary_functions = self._select_primary_functions(by_name, command_name)
        primary_names = {function.name for function in primary_functions}

        # Walk the reachable call graph so the diagram shows transitive
        # callees, not just the direct callees of main.
        secondary_functions: List[SourceFunction] = []
        seen = set(primary_names)
        call_chain: Dict[str, List[str]] = {}
        queue = list(primary_functions)
        while queue:
            function = queue.pop(0)
            targets: List[str] = []
            for callee in function.callees:
                target = self._resolve_callee(callee, function, by_name, command_name)
                if target is None:
                    continue
                if target.name not in targets:
                    targets.append(target.name)
                if (
                    target.name not in seen
                    and len(primary_functions) + len(secondary_functions) < _MAX_REACHABLE_FUNCTIONS
                ):
                    seen.add(target.name)
                    secondary_functions.append(target)
                    queue.append(target)
            call_chain[function.name] = targets

        return SourceCommandAnalysis(
            command_name=command_name,
            file_path=", ".join(path for path, _text in translation_units),
            description=description or self._infer_description(translation_units, command_name),
            primary_functions=primary_functions,
            secondary_functions=secondary_functions,
            call_chain=call_chain,
        )

    def _select_primary_functions(
        self, by_name: Dict[str, List[SourceFunction]], command_name: str
    ) -> List[SourceFunction]:
        mains = by_name.get("main", [])
        if mains:
            exact = [
                function
                for function in mains
                if Path(function.file_path).stem == command_name
            ]
            if exact:
                return [exact[0]]
            # No file named after the command (gawk main.c, find ftsfind.c):
            # prefer the main definition with the richest call set instead of
            # the last one collected alphabetically.
            return [max(mains, key=lambda function: len(function.callees))]

        selected: List[SourceFunction] = []
        for name in _PRIORITY_FUNCTIONS:
            candidates = by_name.get(name, [])
            if not candidates:
                continue
            exact = [function for function in candidates if Path(function.file_path).stem == command_name]
            selected.append((exact or candidates)[0])
        if selected:
            return selected

        public: List[SourceFunction] = []
        for function in by_name.values():
            if not function[0].name.startswith("_"):
                public.extend(function[:1])
        return public[:3]

    @staticmethod
    def _resolve_callee(
        callee: str,
        caller: SourceFunction,
        by_name: Dict[str, List[SourceFunction]],
        command_name: str,
    ) -> Optional[SourceFunction]:
        candidates = by_name.get(callee, [])
        if not candidates:
            return None
        same_file = [function for function in candidates if function.file_path == caller.file_path]
        if same_file:
            return same_file[0]
        exact = [function for function in candidates if Path(function.file_path).stem == command_name]
        if exact:
            return exact[0]
        return candidates[0]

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
            purpose_zh=self._infer_function_purpose_zh(name, text),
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

    _PURPOSE_RULES = (
        (("main",), "Command entry point: parses arguments, initializes state, and dispatches the main flow.",
         "命令入口：解析参数、初始化运行状态并调度主流程。"),
        (("usage", "help"), "Prints usage and help information.", "输出用法与帮助信息。"),
        (("version",), "Prints version information.", "输出版本信息。"),
        (("try_help", "usage_error"), "Reports an invalid option or operand and points to help.",
         "报告参数错误并提示查看帮助。"),
        (("specify", "set_", "option", "config"), "Parses and applies a command option or setting.",
         "解析并应用命令行选项或配置。"),
        (("parse", "getopt", "decode", "arg"), "Parses command input or options.", "解析命令输入或选项。"),
        (("init", "setup", "start"), "Initializes command runtime state.", "初始化命令运行时状态。"),
        (("check", "validate", "verify"), "Checks or validates input and state.", "检查或校验输入与状态。"),
        (("compare", "cmp", "diff"), "Compares data or file contents.", "比较数据或文件内容。"),
        (("count", "stat"), "Counts or collects statistics.", "统计数量或信息。"),
        (("position", "seek", "offset"), "Gets or adjusts a position in a file.", "获取或调整文件位置。"),
        (("print", "show", "display", "dump", "write", "output", "emit"), "Formats and outputs results.",
         "格式化并输出结果。"),
        (("open", "close", "fopen", "fclose"), "Opens or closes a file or resource.",
         "打开或关闭文件/资源。"),
        (("free", "destroy", "cleanup", "release"), "Releases resources and cleans up state.",
         "释放资源并清理状态。"),
        (("signal", "sig", "trap"), "Handles process signals.", "处理进程信号。"),
        (("sort", "merge", "shuffle"), "Sorts, merges, or rearranges data.", "排序、合并或重排数据。"),
        (("copy", "move", "rename", "link", "unlink"), "Performs a file operation.",
         "执行文件操作。"),
        (("search", "find", "match", "scan", "lookup"), "Searches for or matches targets.",
         "搜索或匹配目标。"),
        (("read", "load", "fetch", "get"), "Reads input or retrieves data.", "读取输入或获取数据。"),
        (("locale",), "Reads or applies locale settings.", "读取或应用语言环境设置。"),
        (("error", "fatal", "perror", "panic", "die", "fail"), "Reports errors and exits.",
         "报告错误并退出。"),
        (("alloc", "malloc", "realloc"), "Allocates or manages memory.", "分配或管理内存。"),
        (("process",), "Processes input data or files.", "处理输入数据或文件。"),
        (("next", "advance"), "Advances to the next item or position.", "推进到下一项或位置。"),
        (("mount", "device", "dev", "fs", "disk"), "Handles filesystem or device information.",
         "处理文件系统或设备信息。"),
        (("regexp", "regex", "pattern"), "Compiles or handles regular expressions.",
         "编译或处理正则表达式。"),
        (("add_", "append"), "Adds an entry to a data structure.", "向数据结构中添加条目。"),
    )

    @classmethod
    def _infer_function_purpose(cls, name: str, body: str) -> str:
        lowered = name.lower()
        for tokens, english, _chinese in cls._PURPOSE_RULES:
            if lowered == "main" and "main" in tokens:
                return english
            if any(token in lowered for token in tokens) and lowered != "main":
                return english
        if "usage" in body.lower() or "help" in body.lower():
            return f"{name} handles help or usage related logic."
        return f"{name} participates in the command execution flow."

    @classmethod
    def _infer_function_purpose_zh(cls, name: str, body: str) -> str:
        lowered = name.lower()
        for tokens, _english, chinese in cls._PURPOSE_RULES:
            if lowered == "main" and "main" in tokens:
                return chinese
            if any(token in lowered for token in tokens) and lowered != "main":
                return chinese
        if "usage" in body.lower() or "help" in body.lower():
            return f"{name} 负责帮助或用法相关信息。"
        return f"{name} 参与命令的执行流程。"
