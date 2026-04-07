from pathlib import Path

from core.command_engine.analyzer import CSourceAnalyzer


def test_c_source_analyzer_extracts_primary_and_secondary_functions(tmp_path: Path):
    source = """
    #include <stdio.h>

    static void print_help(void) {
        puts("Usage: sample [FILE]");
    }

    static int parse_args(int argc, char **argv) {
        print_help();
        return argc > 1;
    }

    int main(int argc, char **argv) {
        if (!parse_args(argc, argv)) {
            return 1;
        }
        print_help();
        return 0;
    }
    """
    path = tmp_path / "sample.c"
    path.write_text(source, encoding="utf-8")

    analysis = CSourceAnalyzer().analyze_file(str(path))

    assert analysis.command_name == "sample"
    assert analysis.primary_functions[0].name == "main"
    assert "parse_args" in analysis.call_chain["main"]
    assert any(func.name == "parse_args" for func in analysis.secondary_functions)
