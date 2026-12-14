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
