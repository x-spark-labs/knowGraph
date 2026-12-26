from build.realize_examples import realize_example, realize_examples


def test_realizes_paths_flags_and_values():
    assert realize_example("cmp {{path/to/file1}} {{path/to/file2}}") == "cmp file1.txt file2.txt"
    assert (
        realize_example("grep {{[-F|--fixed-strings]}} '{{search_pattern}}' {{path/to/file}}")
        == "grep -F 'error' file.txt"
    )
    assert realize_example("grep \"{{search_pattern}}\" {{path/to/file1 path/to/file2 ...}}") == (
        "grep \"error\" file1.txt file2.txt"
    )
    assert realize_example("timeout {{[-s|--signal]}} {{INT|HUP|KILL|...}} {{5s}} {{sleep 10}}") == (
        "timeout -s INT 5s sleep 10"
    )
    assert realize_example("install -m {{+x}} {{path/to/source_file}} {{path/to/destination}}") == (
        "install -m 755 source.txt dest"
    )


def test_realizes_brace_expansions_and_deduplicates():
    assert realize_example("touch {{path/to/file{1..10}}}") == "touch file{1..10}"
    assert (
        realize_example("mkdir -p {{path/to/{a,b}/{x,y,z}/{h,i,j}}}")
        == "mkdir -p {a,b}/{x,y,z}/{h,i,j}"
    )
    assert realize_examples(["echo {{string}}", "echo hello"]) == ["echo hello"]
    assert "{{" not in realize_example("od {{[-t|--format]}} {{xz}} {{path/to/file}}")
