from pathlib import Path

from knowgraph.analysis import CSourceAnalyzer


def test_cross_translation_unit_analysis(tmp_path: Path):
    header = """
    #ifndef SAMPLE_H
    #define SAMPLE_H
    char *render_name(const char *value);
    int parse_flags(int argc);
    #endif
    """
    source = """
    #include "sample.h"
    #include <stdio.h>

    static int helper(const char *value) {
        /* braces in comments should not confuse the parser: } */
        printf("brace in string: }\\n");
        return value != 0;
    }

    char *render_name(const char *value) {
        if (helper(value)) {
            return "ok";
        }
        return "missing";
    }

    int parse_flags(int argc) {
        return argc > 0;
    }

    int main(int argc, char **argv) {
        if (!parse_flags(argc)) {
            return 1;
        }
        printf("%s\\n", render_name(argv[0]));
        return 0;
    }
    """
    header_path = tmp_path / "sample.h"
    source_path = tmp_path / "sample.c"
    header_path.write_text(header, encoding="utf-8")
    source_path.write_text(source, encoding="utf-8")

    analysis = CSourceAnalyzer().analyze_sources(
        [(str(header_path), header), (str(source_path), source)],
        command_name="sample",
    )

    primary = [function.name for function in analysis.primary_functions]
    assert primary == ["main"]
    assert set(analysis.call_chain["main"]) == {"parse_flags", "render_name"}
    secondary = {function.name for function in analysis.secondary_functions}
    assert {"parse_flags", "render_name"} <= secondary
    render = next(function for function in analysis.secondary_functions if function.name == "render_name")
    assert render.line_number > 0
    assert "helper" in render.callees


def test_function_bodies_with_braces_in_strings_and_comments(tmp_path: Path):
    source = """
    int helper(void) {
        /* a closing brace in a comment } */
        return 0;
    }

    int main(void) {
        printf("a brace in a string: }");
        return helper();
    }
    """
    path = tmp_path / "braces.c"
    path.write_text(source, encoding="utf-8")

    analysis = CSourceAnalyzer().analyze_file(str(path))

    assert analysis.command_name == "braces"
    assert [function.name for function in analysis.primary_functions] == ["main"]
    assert "helper" in analysis.call_chain["main"]
    assert analysis.secondary_functions[0].name == "helper"


def test_multibinary_source_tree_selects_command_main():
    cmp_c = """
    static int compare_files(void) { return 0; }
    int main(void) { return compare_files(); }
    """
    sdiff_c = """
    static int check_stdout(void) { return 0; }
    int main(void) { check_stdout(); return 0; }
    """
    analysis = CSourceAnalyzer().analyze_sources(
        [
            ("/tmp/src/cmp.c", cmp_c),
            ("/tmp/src/sdiff.c", sdiff_c),
        ],
        command_name="cmp",
    )

    assert analysis.primary_functions[0].file_path.endswith("cmp.c")
    assert analysis.call_chain["main"] == ["compare_files"]
    assert all(not item.name.startswith("check_") for item in analysis.secondary_functions)


def test_reachable_callees_are_closed_transitively():
    source = """
    static int leaf(void) { return 1; }
    static int middle(void) { return leaf(); }
    int main(void) { return middle(); }
    """
    analysis = CSourceAnalyzer().analyze_sources(
        [("/tmp/sample.c", source)], command_name="sample"
    )

    names = {item.name for item in analysis.secondary_functions}
    assert {"middle", "leaf"} <= names
    assert analysis.call_chain["middle"] == ["leaf"]
    assert analysis.primary_functions[0].purpose_zh.startswith("命令入口")
