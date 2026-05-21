import re
from typing import List

from core.command_engine.models import Command, Parameter


class ManPageParser:
    def parse(self, man_content: str) -> Command:
        name_desc = self._extract_section(man_content, "NAME")
        name, short_desc = self._parse_name_section(name_desc) if name_desc else ("Unknown", "")

        description = self._extract_section(man_content, "DESCRIPTION") or ""
        description = self._clean_description(description)
        full_description = (short_desc + "\n\n" + description).strip() if short_desc else description
        usage = self._extract_section(man_content, "SYNOPSIS") or ""
        options_text = self._extract_section(man_content, "OPTIONS") or ""
        examples_text = self._extract_section(man_content, "EXAMPLES") or ""

        return Command(
            name=name,
            description=full_description,
            usage=usage,
            parameters=self._parse_options(options_text),
            examples=self._parse_examples(examples_text),
            source="man",
        )

    def _extract_section(self, text: str, section_name: str) -> str:
        pattern = re.compile(
            rf"^\s*{section_name}\s*$\n(.*?)(?:\n^\s*[A-Z][A-Z ]+\s*$|\Z)",
            re.DOTALL | re.MULTILINE,
        )
        match = pattern.search(text)
        return match.group(1).strip() if match else ""

    def _parse_name_section(self, text: str):
        normalized = self._normalize_whitespace(text)
        match = re.match(r"^(.*?)\s+[-–—:]\s+(.*)$", normalized)
        if match:
            return self._normalize_command_name(match.group(1)), match.group(2)

        parts = re.split(r"\s{2,}", normalized, 1)
        return self._normalize_command_name(parts[0]), parts[1] if len(parts) > 1 else ""

    def _normalize_command_name(self, raw_name: str) -> str:
        return raw_name.split(",", 1)[0].strip()

    def _normalize_whitespace(self, text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    def _clean_description(self, text: str) -> str:
        if not text:
            return ""

        stop_markers = [
            "The following options are available:",
            "The options are as follows:",
            "Options are as follows:",
            "\nOPTIONS",
        ]
        cleaned = text.strip()
        for marker in stop_markers:
            index = cleaned.find(marker)
            if index >= 0:
                cleaned = cleaned[:index].strip()

        paragraphs = [self._normalize_whitespace(part) for part in re.split(r"\n\s*\n", cleaned) if part.strip()]
        return "\n\n".join(paragraphs[:2])

    def _parse_options(self, text: str) -> List[Parameter]:
        parameters: List[Parameter] = []
        current_name = ""
        current_desc: List[str] = []

        def flush() -> None:
            nonlocal current_name, current_desc
            if not current_name:
                return
            description = " ".join(part for part in current_desc if part).strip()
            parameters.append(
                Parameter(
                    name=current_name,
                    description=description,
                    is_required="required" in description.lower(),
                )
            )
            current_name = ""
            current_desc = []

        for raw_line in text.splitlines():
            line = raw_line.rstrip()
            stripped = line.strip()
            if not stripped:
                continue

            if stripped.startswith("-") or stripped.startswith("[--"):
                flush()
                column_parts = re.split(r"\s{2,}", stripped, maxsplit=1)
                if len(column_parts) == 2:
                    current_name = column_parts[0].rstrip(",")
                    current_desc = [column_parts[1]]
                    continue

                option_match = re.match(r"^\[?(--[^\s,\]]+(?:=[^\s\]]+)?)\]?", stripped)
                if option_match:
                    current_name = option_match.group(1)
                    remainder = stripped[option_match.end() :].lstrip(" ,")
                    current_desc = [remainder] if remainder else []
                    continue

                option_with_value = re.match(r"^(-[@A-Za-z0-9]\s+[A-Za-z][\w-]*)$", stripped)
                if option_with_value:
                    current_name = option_with_value.group(1)
                    current_desc = []
                    continue

                option_match = re.match(r"^(-[@A-Za-z0-9](?:\s+[A-Z][\w-]+)?)", stripped)
                if option_match:
                    current_name = option_match.group(1)
                    remainder = stripped[option_match.end() :].lstrip(" ,")
                    current_desc = [remainder] if remainder else []
                    continue

                current_name = column_parts[0].rstrip(",")
                current_desc = [column_parts[1]] if len(column_parts) > 1 else []
            elif current_name:
                current_desc.append(stripped)

        flush()
        return parameters

    def _parse_examples(self, text: str) -> List[str]:
        return [line.strip() for line in text.splitlines() if line.strip()]
