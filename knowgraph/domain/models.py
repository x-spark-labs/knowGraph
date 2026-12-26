from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class Parameter(BaseModel):
    name: str
    description: str = ""
    is_required: bool = False
    default: Optional[str] = None


class FunctionCall(BaseModel):
    name: str
    description: str = ""
    source: str = "system"
    parameters: List[Parameter] = Field(default_factory=list)
    line_number: Optional[int] = None
    depth: int = 1


class Command(BaseModel):
    name: str
    description: str = ""
    usage: str = ""
    category: str = "Uncategorized"
    examples: List[str] = Field(default_factory=list)
    parameters: List[Parameter] = Field(default_factory=list)
    related_commands: List[str] = Field(default_factory=list)
    functions: List[FunctionCall] = Field(default_factory=list)
    source: str = "man"
    metadata: Dict[str, str] = Field(default_factory=dict)


class SourceFunction(BaseModel):
    name: str
    line_number: int
    file_path: str
    body: str = ""
    callees: List[str] = Field(default_factory=list)
    purpose: str = ""
    purpose_zh: str = ""


class SourceCommandAnalysis(BaseModel):
    command_name: str
    file_path: str
    description: str = ""
    primary_functions: List[SourceFunction] = Field(default_factory=list)
    secondary_functions: List[SourceFunction] = Field(default_factory=list)
    call_chain: Dict[str, List[str]] = Field(default_factory=dict)


class Triple(BaseModel):
    subject: str
    predicate: str
    object: str
    attributes: Dict[str, str] = Field(default_factory=dict)


class GraphDocument(BaseModel):
    command: Command
    source_analysis: Optional[SourceCommandAnalysis] = None
    relations: Dict[str, List[str]] = Field(default_factory=dict)
    triples: List[Triple] = Field(default_factory=list)


class CommandAnalysisResult(BaseModel):
    command: Command
    function_calls: List[FunctionCall] = Field(default_factory=list)
    relations: Dict[str, List[str]] = Field(default_factory=dict)
    source_analysis: Optional[SourceCommandAnalysis] = None


SNAPSHOT_SCHEMA_VERSION = 1


class ExampleDetail(BaseModel):
    """One tldr example: the raw prototype, its purpose and a concrete command."""

    template: str = ""
    template_zh: str = ""
    description: str = ""
    description_zh: str = ""
    command: str = ""


class CommandSnapshot(BaseModel):
    """Versioned knowledge-pack snapshot for one command.

    `relations` is the single source of truth for command relations; triples
    are derived at export time and are never persisted.
    """

    name: str
    aliases: List[str] = Field(default_factory=list)
    summary: str = ""
    description: str = ""
    description_zh: str = ""
    usage: str = ""
    parameters: List[Parameter] = Field(default_factory=list)
    examples: List[str] = Field(default_factory=list)
    example_details: List[ExampleDetail] = Field(default_factory=list)
    category: str = "Uncategorized"
    family: str = "GNU"
    source_url: str = ""
    license: str = ""
    relations: Dict[str, List[str]] = Field(default_factory=dict)
    source_analysis: Optional[SourceCommandAnalysis] = None
    schema_version: int = SNAPSHOT_SCHEMA_VERSION
    pack_version: str = ""
    analyzer_version: str = ""
    corpus_hash: str = ""

    @classmethod
    def from_command(
        cls,
        command: Command,
        relations: Optional[Dict[str, List[str]]] = None,
        family: str = "GNU",
        pack_version: str = "",
        source_analysis: Optional[SourceCommandAnalysis] = None,
    ) -> "CommandSnapshot":
        description = command.description
        return cls(
            name=command.name,
            aliases=[],
            summary=command.metadata.get("summary", description.split("\n", 1)[0][:200]),
            description=description,
            description_zh=command.metadata.get("description_zh", ""),
            usage=command.usage,
            parameters=command.parameters,
            examples=command.examples,
            category=command.category,
            family=family,
            relations={key: list(values) for key, values in (relations or {}).items() if values},
            source_analysis=source_analysis,
            pack_version=pack_version,
        )
