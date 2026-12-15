"""Application use case: refresh a local snapshot from live command data."""

from __future__ import annotations

from typing import Optional

from knowgraph.application.ports import CommandDataCollector, CommandRepository
from knowgraph.domain.models import CommandSnapshot
from knowgraph.parsing import ManPageParser, TldrParser


def refresh_local_snapshot(
    name: str,
    collector: CommandDataCollector,
    repository: CommandRepository,
    base: Optional[CommandSnapshot] = None,
) -> CommandSnapshot:
    data = collector.collect(name)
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

    if command is not None:
        if command.description:
            snapshot.description = command.description
            snapshot.summary = command.description.split("\n", 1)[0][:200]
        if command.usage:
            snapshot.usage = command.usage
        if command.parameters:
            snapshot.parameters = command.parameters
        if command.examples:
            snapshot.examples = command.examples
    if data.summary and not snapshot.summary:
        snapshot.summary = data.summary

    repository.save_snapshot(snapshot)
    return snapshot
