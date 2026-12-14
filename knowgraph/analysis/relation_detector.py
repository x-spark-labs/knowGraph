from typing import Dict, List

from knowgraph.domain.models import Command


class RelationDetector:
    def detect_relations(self, command: Command, all_commands: Dict[str, Command]) -> Dict[str, List[str]]:
        relations = {
            "similar": [],
            "complementary": [],
            "opposite": [],
            "dependency": [],
            "predefined": list(command.related_commands),
            "pipeline_candidate": [],
            "shared_semantics": [],
            "shared_functions": [],
        }

        relations["similar"] = [
            candidate.name
            for candidate in all_commands.values()
            if candidate.name != command.name and self._is_similar(command, candidate)
        ]

        complementary_pairs = {
            "find": ["grep", "xargs"],
            "grep": ["find", "awk", "sed"],
            "cat": ["grep", "less", "more"],
            "ls": ["grep", "sort", "wc"],
            "cp": ["mv", "install"],
        }
        relations["complementary"] = complementary_pairs.get(command.name, [])

        opposite_map = {
            "start": "stop",
            "enable": "disable",
            "mount": "umount",
            "compress": "decompress",
        }
        for prefix, opposite in opposite_map.items():
            if command.name.startswith(prefix):
                relations["opposite"].append(opposite)

        dependencies = {
            "ssh": ["ssh-keygen"],
            "docker": ["dockerd"],
            "systemctl": ["systemd"],
        }
        relations["dependency"] = dependencies.get(command.name, [])

        dynamic_relations = self._detect_dynamic_relations(command, all_commands)
        for relation_type, related_names in dynamic_relations.items():
            merged = set(relations.get(relation_type, []))
            merged.update(related_names)
            relations[relation_type] = sorted(merged)
        return relations

    def detect_command_relations(self, commands: List[Command]) -> Dict[str, Dict[str, List[str]]]:
        all_commands = {command.name: command for command in commands}
        return {command.name: self.detect_relations(command, all_commands) for command in commands}

    def _is_similar(self, source: Command, candidate: Command) -> bool:
        if source.category and source.category == candidate.category:
            return True

        source_terms = set((source.description + " " + source.name).lower().split())
        candidate_terms = set((candidate.description + " " + candidate.name).lower().split())
        return len(source_terms & candidate_terms) >= 1

    def _detect_dynamic_relations(
        self, command: Command, all_commands: Dict[str, Command]
    ) -> Dict[str, List[str]]:
        relations = {
            "pipeline_candidate": [],
            "shared_semantics": [],
            "shared_functions": [],
        }

        source_tags = self._infer_capability_tags(command)
        source_functions = {function.name for function in command.functions}

        for candidate in all_commands.values():
            if candidate.name == command.name:
                continue

            candidate_tags = self._infer_capability_tags(candidate)
            if self._is_pipeline_candidate(source_tags, candidate_tags):
                relations["pipeline_candidate"].append(candidate.name)

            if len(source_tags & candidate_tags) >= 2:
                relations["shared_semantics"].append(candidate.name)

            candidate_functions = {function.name for function in candidate.functions}
            if source_functions and candidate_functions and source_functions & candidate_functions:
                relations["shared_functions"].append(candidate.name)

        for relation_type in relations:
            relations[relation_type] = sorted(set(relations[relation_type]))
        return relations

    def _infer_capability_tags(self, command: Command) -> set[str]:
        text = " ".join(
            [
                command.name,
                command.description,
                command.usage,
                " ".join(command.examples),
                " ".join(parameter.name + " " + parameter.description for parameter in command.parameters),
            ]
        ).lower()

        tag_rules = {
            "text_input": ["text", "line", "pattern", "regex", "stdin", "input"],
            "text_output": ["print", "display", "output", "line", "stdout", "result"],
            "file_input": ["file", "directory", "path", "read", "open"],
            "file_output": ["write", "copy", "move", "create", "save"],
            "filtering": ["filter", "search", "match", "grep", "select"],
            "listing": ["list", "show", "enumerate", "ls"],
            "transform": ["sort", "replace", "transform", "format", "convert", "sed", "awk"],
            "process": ["process", "system", "status", "kill", "top", "ps"],
        }

        tags = set()
        for tag, keywords in tag_rules.items():
            if any(keyword in text for keyword in keywords):
                tags.add(tag)
        return tags

    def _is_pipeline_candidate(self, source_tags: set[str], candidate_tags: set[str]) -> bool:
        if "text_output" in source_tags and ("text_input" in candidate_tags or "filtering" in candidate_tags):
            return True
        if "listing" in source_tags and ("filtering" in candidate_tags or "transform" in candidate_tags):
            return True
        if "file_input" in source_tags and "transform" in candidate_tags:
            return True
        return False
