from core.command_engine.analyzer.relation_detector import RelationDetector
from core.command_engine.models import Command, FunctionCall


def test_dynamic_pipeline_relation_detection():
    ls = Command(
        name="ls",
        description="List directory contents and output file names",
        examples=["ls -la"],
        category="File Management",
        functions=[FunctionCall(name="readdir", source="libc")],
    )
    grep = Command(
        name="grep",
        description="Search text patterns from input lines",
        examples=['grep "py"'],
        category="Text Processing",
        functions=[FunctionCall(name="regexec", source="libc")],
    )
    sort = Command(
        name="sort",
        description="Sort text lines from standard input",
        examples=["sort file.txt"],
        category="Text Processing",
        functions=[FunctionCall(name="qsort", source="libc")],
    )

    relations = RelationDetector().detect_relations(ls, {"ls": ls, "grep": grep, "sort": sort})

    assert "grep" in relations["pipeline_candidate"]
    assert "sort" in relations["pipeline_candidate"]
