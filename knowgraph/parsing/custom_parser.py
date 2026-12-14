import json
from pathlib import Path
from typing import List

import yaml

from knowgraph.domain.models import Command, FunctionCall, Parameter


class CustomParser:
    def __init__(self, custom_data_path: str = "data/custom"):
        self.custom_data_path = Path(custom_data_path)

    def parse_json(self, json_content: str) -> Command:
        return self._parse_dict(json.loads(json_content))

    def parse_yaml(self, yaml_content: str) -> Command:
        return self._parse_dict(yaml.safe_load(yaml_content))

    def parse_all(self) -> List[Command]:
        commands: List[Command] = []
        if not self.custom_data_path.exists():
            return commands

        for file_path in sorted(self.custom_data_path.glob("*")):
            if file_path.suffix == ".json":
                commands.append(self.parse_json(file_path.read_text(encoding="utf-8")))
            elif file_path.suffix in {".yaml", ".yml"}:
                commands.append(self.parse_yaml(file_path.read_text(encoding="utf-8")))
        return commands

    def _parse_dict(self, data: dict) -> Command:
        parameters = [
            Parameter(
                name=param.get("name", ""),
                description=param.get("description", ""),
                is_required=param.get("required", False),
                default=param.get("default"),
            )
            for param in data.get("parameters", [])
        ]

        functions = []
        for func in data.get("functions", []):
            func_params = [
                Parameter(
                    name=param.get("name", ""),
                    description=param.get("description", ""),
                    is_required=param.get("required", False),
                    default=param.get("default"),
                )
                for param in func.get("parameters", [])
            ]
            functions.append(
                FunctionCall(
                    name=func.get("name", ""),
                    description=func.get("description", ""),
                    source=func.get("source", "custom"),
                    parameters=func_params,
                )
            )

        return Command(
            name=data.get("name", ""),
            description=data.get("description", ""),
            usage=data.get("usage", ""),
            category=data.get("category", "Uncategorized"),
            examples=data.get("examples", []),
            parameters=parameters,
            related_commands=data.get("related_commands", []),
            functions=functions,
            source="custom",
            metadata=data.get("metadata", {}),
        )
