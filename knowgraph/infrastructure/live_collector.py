from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class LiveCommandData:
    name: str
    man_content: str = ""
    tldr_content: str = ""
    help_content: str = ""
    summary: str = ""
    executable_path: str = ""
    version: str = ""
    related_commands: List[str] = field(default_factory=list)
    metadata: Dict[str, str] = field(default_factory=dict)


class LiveCommandCollector:
    def __init__(self, timeout: int = 4):
        self.timeout = timeout

    def collect(self, command_name: str) -> LiveCommandData:
        name = command_name.strip()
        if not name:
            raise ValueError("Command name is required")

        executable_path = shutil.which(name) or ""
        man_content, man_trusted = self._read_man_page(name)
        tldr_content = self._read_tldr_page(name)
        help_content = self._read_help_text(name, executable_path)
        derived_summary = self._derive_summary(man_content, help_content, name)
        summary = (self._read_whatis(name) or derived_summary) if man_trusted else derived_summary
        version = self._read_version(name, executable_path)
        related_commands = self._infer_related_commands(name, man_content, tldr_content, help_content)

        metadata = {
            "collector": "live",
            "executable_path": executable_path,
            "version": version,
            "has_man": str(bool(man_content)).lower(),
            "has_tldr": str(bool(tldr_content)).lower(),
            "has_help": str(bool(help_content)).lower(),
        }
        return LiveCommandData(
            name=name,
            man_content=man_content,
            tldr_content=tldr_content,
            help_content=help_content,
            summary=summary,
            executable_path=executable_path,
            version=version,
            related_commands=related_commands,
            metadata=metadata,
        )

    def _read_man_page(self, command_name: str) -> tuple[str, bool]:
        if not shutil.which("man"):
            return "", True
        result = self._run(["man", command_name])
        if not result:
            return "", True
        text = self._strip_backspaces(result)
        if not self._man_page_matches(command_name, text):
            return "", False
        return text, True

    _NAME_SECTION_RE = re.compile(
        r"^\s*NAME\s*$\n(.*?)(?:\n^\s*[A-Z][A-Z ]+\s*$|\Z)",
        re.MULTILINE | re.DOTALL,
    )

    def _man_page_matches(self, command_name: str, text: str) -> bool:
        match = self._NAME_SECTION_RE.search(text)
        if not match:
            return True
        name_block = match.group(1).strip()
        if not name_block:
            return True
        first_line = name_block.splitlines()[0]
        first_name = re.split(r"[,\s]", first_line, maxsplit=1)[0].strip()
        return not first_name or first_name == command_name

    def _read_tldr_page(self, command_name: str) -> str:
        if not shutil.which("tldr"):
            return ""
        return self._run(["tldr", command_name]) or ""

    def _read_help_text(self, command_name: str, executable_path: str) -> str:
        if not executable_path:
            return ""
        for flag in ("--help", "-h"):
            output = self._run([command_name, flag])
            if output and self._looks_like_help(output, command_name):
                return output
        return ""

    def _read_whatis(self, command_name: str) -> str:
        if not shutil.which("whatis"):
            return ""
        output = self._run(["whatis", command_name])
        if not output or "nothing appropriate" in output.lower():
            return ""
        line = output.splitlines()[0].strip()
        match = re.match(r"^.+?\)\s+-\s+(.*)$", line)
        return match.group(1).strip() if match else line

    def _read_version(self, command_name: str, executable_path: str) -> str:
        if not executable_path:
            return ""
        for flag in ("--version", "-V", "-v"):
            output = self._run([command_name, flag], timeout=2)
            if output and not self._looks_like_option_error(output):
                return output.splitlines()[0].strip()
        return ""

    def _run(self, args: List[str], timeout: Optional[int] = None) -> str:
        try:
            result = subprocess.run(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout or self.timeout,
            )
        except (FileNotFoundError, PermissionError, subprocess.TimeoutExpired, OSError):
            return ""
        output = result.stdout or result.stderr
        return output.strip()

    def _strip_backspaces(self, text: str) -> str:
        return re.sub(r".\x08", "", text)

    def _looks_like_help(self, text: str, command_name: str) -> bool:
        lowered = text.lower()
        return (
            "usage:" in lowered
            or "options:" in lowered
            or command_name.lower() in lowered[:200]
        )

    def _looks_like_option_error(self, text: str) -> bool:
        lowered = text.lower()
        markers = (
            "unrecognized option",
            "illegal option",
            "invalid option",
            "unknown option",
            "usage:",
        )
        return any(marker in lowered for marker in markers)

    def _derive_summary(self, man_content: str, help_content: str, command_name: str) -> str:
        name_match = re.search(
            rf"^\s*{re.escape(command_name)}\s+[-–—:]\s+(.*)$",
            man_content,
            re.MULTILINE,
        )
        if name_match:
            return name_match.group(1).strip()
        for line in help_content.splitlines():
            stripped = line.strip()
            if stripped and not stripped.lower().startswith("usage:"):
                return stripped[:240]
        return ""

    def _infer_related_commands(self, command_name: str, *texts: str) -> List[str]:
        common_commands = {
            "awk",
            "cat",
            "cp",
            "cut",
            "find",
            "grep",
            "head",
            "less",
            "ls",
            "mkdir",
            "mv",
            "rm",
            "sed",
            "sort",
            "tail",
            "tar",
            "tr",
            "uniq",
            "xargs",
        }
        haystack = "\n".join(texts).lower()
        related = [
            candidate
            for candidate in sorted(common_commands)
            if candidate != command_name and re.search(rf"\b{re.escape(candidate)}\b", haystack)
        ]
        return related[:8]
