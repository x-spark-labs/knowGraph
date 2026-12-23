"""Application use case: refresh a local snapshot from live command data."""

from __future__ import annotations

import re
from typing import List, Optional

from knowgraph.application.ports import CommandDataCollector, CommandRepository
from knowgraph.domain.models import CommandSnapshot, Parameter
from knowgraph.parsing import ManPageParser, TldrParser

_OPTION_RE = re.compile(
    r"^\s*((?:-[A-Za-z0-9?@],\s*)?--?[A-Za-z0-9][A-Za-z0-9-]*(?:[ =][A-Z_<][A-Z0-9_<>-]*)?)\s{2,}(.*)$"
)


def _usage_from_help(text: str) -> str:
    usage_lines: List[str] = []
    collecting = False
    for line in text.splitlines():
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


def _parameters_from_help(text: str) -> List[Parameter]:
    parameters: List[Parameter] = []
    seen: set[str] = set()
    for line in text.splitlines():
        match = _OPTION_RE.match(line)
        if not match:
            continue
        option = match.group(1).strip().rstrip(",")
        if option in seen:
            continue
        seen.add(option)
        parameters.append(Parameter(name=option, description=match.group(2).strip()))
    return parameters


def refresh_local_snapshot(
    name: str,
    collector: CommandDataCollector,
    repository: CommandRepository,
    base: Optional[CommandSnapshot] = None,
) -> CommandSnapshot:
    data = collector.collect(name)
    if base is None:
        base = repository.load_snapshot(name)
    snapshot = base.model_copy(deep=True) if base is not None else CommandSnapshot(name=name)

    command = None
    if data.man_content:
        command = ManPageParser().parse(data.man_content)
    elif data.tldr_content:
        command = TldrParser().parse(data.tldr_content)
        description = " ".join(
            line.strip().lstrip(">").strip()
            for line in data.tldr_content.splitlines()
            if line.strip().startswith(">")
        )
        if description:
            command.description = description
        examples = [
            line.strip().strip("`").strip()
            for line in data.tldr_content.splitlines()
            if line.strip().startswith("`") and line.strip().endswith("`") and len(line.strip()) > 2
        ]
        if examples:
            command.examples = examples

    if command is not None and command.name not in {"", "Unknown", name}:
        command = None

    updated = False
    if command is not None:
        if command.description:
            snapshot.description = command.description
            snapshot.summary = command.description.split("\n", 1)[0][:200]
            updated = True
        if command.usage:
            snapshot.usage = command.usage
            updated = True
        if command.parameters:
            snapshot.parameters = command.parameters
            updated = True
        if command.examples:
            snapshot.examples = command.examples
            updated = True
    if data.summary and not snapshot.summary:
        snapshot.summary = data.summary
        updated = True
    if command is None and data.help_content:
        usage = _usage_from_help(data.help_content)
        parameters = _parameters_from_help(data.help_content)
        if usage:
            snapshot.usage = usage
            updated = True
        if parameters:
            snapshot.parameters = parameters
            updated = True
    if not updated:
        raise ValueError(f"no live data collected for {name}")

    repository.save_snapshot(snapshot)
    return snapshot
