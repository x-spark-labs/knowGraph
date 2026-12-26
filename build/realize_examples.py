"""Turn tldr example templates into concrete, copy-pasteable commands.

tldr marks user-supplied values with {{...}}. A knowledge pack should ship real
examples instead, so this module substitutes common file names, flags and
values while keeping the original command shape.
"""

from __future__ import annotations

import re

TEMPLATE_RE = re.compile(r"\{\{([^{}]+)\}\}")
NESTED_TEMPLATE_RE = re.compile(r"\{\{(.+?)\}\}")

PATH_VALUES = {
    "compressed_file.bz2": "archive.bz2",
    "compressed_file.gz": "archive.gz",
    "compressed_files": "archives",
    "destination": "dest",
    "destination_directory": "dest",
    "device_file": "/dev/null",
    "diff.patch": "changes.patch",
    "directory": "dir",
    "directory1": "dir1",
    "directory2": "dir2",
    "existing_directory": "dir",
    "existing_file": "file.txt",
    "file": "file.txt",
    "file.b2": "file.b2",
    "file.gz": "file.gz",
    "file.img": "disk.img",
    "file.iso": "image.iso",
    "file.lzma": "file.lzma",
    "file.md5": "file.md5",
    "file.sha256": "file.sha256",
    "file.txt.gz": "file.txt.gz",
    "file.xz": "file.xz",
    "file1": "file1.txt",
    "file2": "file2.txt",
    "file_1GB": "file_1GB",
    "file_or_directory": "file.txt",
    "file_or_directory1": "file1.txt",
    "file_or_directory2": "file2.txt",
    "file_to_compress": "file.txt",
    "hardlink": "hardlink",
    "input_file": "input.txt",
    "merged_file": "merged.txt",
    "mounted_directory": "mnt",
    "new_directory": "newdir",
    "new_file": "new.txt",
    "old_directory": "olddir",
    "old_file": "old.txt",
    "output": "output.txt",
    "output_file": "output.txt",
    "pipe": "my_pipe",
    "random_file": "random.txt",
    "reference_file": "reference.txt",
    "script.sed": "script.sed",
    "source": "source.txt",
    "source.tar": "source.tar",
    "source.tar.ext": "source.tar.gz",
    "source1": "source1.txt",
    "source2": "source2.txt",
    "source_directory": "src",
    "source_file": "source.txt",
    "source_file1": "source1.txt",
    "source_file2": "source2.txt",
    "symlink": "link",
    "target": "target.txt",
    "target.tar": "target.tar",
    "target.tar.gz": "target.tar.gz",
    "target.tar.xz": "target.tar.xz",
    "target_directory": "target_dir",
    "target_file": "target.txt",
    "target_parent_directory": "parent_dir",
    "temporary_directory": "tmp",
    "uncompressed_file": "file.txt",
}

WORD_VALUES = {
    "arguments_source": "find . -type f",
    "chars": "abc",
    "col_width": "20",
    "command": "ls",
    "command1": "ls",
    "command2": "grep",
    "command3": "wc",
    "condition": "1",
    "count": "3",
    "custom_name": "custom_name",
    "date|seconds|ns": "date",
    "delimiter": ",",
    "d": "d",
    "expression1": "1 + 2",
    "expression2": "3 + 4",
    "exact_string": "error",
    "file1": "file1.txt",
    "file1_only": "file1.txt",
    "file2": "file2.txt",
    "file.txt": "file.txt",
    "find_character": "a",
    "format": "%Y-%m-%d",
    "from": "1",
    "group": "root",
    "group_id": "0",
    "header": "header",
    "Hello World": "Hello World",
    "Hello world": "Hello world",
    "HOME": "$HOME",
    "increment": "1",
    "input_characters": "abc",
    "jkmn": "jkmn",
    "length": "5",
    "line_number": "1",
    "link": "link",
    "max_value": "10",
    "message": "hello",
    "min_value": "1",
    "month": "12",
    "myvar": "myvar",
    "n": "3",
    "new": "new",
    "number": "3",
    "number_of_bytes": "1024",
    "offset": "1",
    "old": "old",
    "optional_extra_arguments": "",
    "page_length": "20",
    "pattern": "error",
    "process_group": "1234",
    "process_id": "1234",
    "program": "python3",
    "replace_character": "b",
    "search_pattern": "error",
    "seconds": "5",
    "separator": ",",
    "something": "hello",
    "string": "hello",
    "string1": "hello",
    "string2": "world",
    "string1 string2 ...": "hello world",
    "suffix": "bak",
    "terminal_id": "tty1",
    "text": "hello",
    "to": "2",
    "uid_number": "1000",
    "user": "root",
    "user_id|username": "root",
    "username": "root",
    "username1 username2 ...": "root daemon",
    "value": "42",
    "variable": "MYVAR",
    "variable1=value variable2=value variable3=value ...": "FOO=bar BAZ=qux",
    "width": "20",
    "x": "x",
    "x1": "x1",
    "year": "2026",
    "known_blake2_checksum_of_the_file": "786a02f742015903c6c6fd852552d272912f4740e15847618a86e217f71f5419",
    "known_md5_checksum_of_the_file": "d41d8cd98f00b204e9800998ecf8427e",
    "known_sha256_checksum_of_the_file": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "+x": "755",
    "*.ext": "*.txt",
    "*pattern*": "*error*",
    "*/path/*/*.ext": "*/path/*/*.txt",
    "YYYYMMDDHHMM.SS": "202612251200.00",
    "element_format": "%x",
    "end_format": "\\n",
}


def _path_value(name: str) -> str:
    if name in PATH_VALUES:
        return PATH_VALUES[name]
    value = PATH_VALUES.get(name.replace("-", "_"))
    if value:
        return value
    cleaned = name.replace("_", " ").split(" ")[0]
    return cleaned or "file.txt"


def _replace_paths(raw: str) -> str:
    raw = raw.replace("source/path/to/file", "source/file.txt")
    raw = re.sub(r"path/to/([A-Za-z0-9_.+-]+)", lambda m: _path_value(m.group(1)), raw)
    raw = re.sub(r"\bpath([123])\b", lambda m: f"file{m.group(1)}.txt", raw)
    raw = re.sub(r"\s*\.\.\.\s*$", "", raw)
    return raw


def _alternative(raw: str) -> str | None:
    if raw.startswith("[") and raw.endswith("]") and "|" in raw:
        inner = raw[1:-1]
        first = inner.split("|", 1)[0].strip()
        return first
    if "|" in raw and not raw.startswith("-$"):
        first = raw.split("|", 1)[0].strip()
        if first and first not in {"..."}:
            return first
    return None


def realize_placeholder(raw: str) -> str:
    raw = raw.strip()
    if "path/to/" in raw or re.search(r"\bpath[123]\b", raw):
        return _replace_paths(raw)
    alternative = _alternative(raw)
    if alternative is not None:
        return alternative
    if raw in WORD_VALUES:
        return WORD_VALUES[raw]
    return raw


def realize_example(example: str) -> str:
    def nested(match: re.Match[str]) -> str:
        inner = match.group(1)
        if "{" in inner:
            return inner.replace("path/to/", "")
        return match.group(0)

    realized = NESTED_TEMPLATE_RE.sub(nested, example)
    realized = TEMPLATE_RE.sub(lambda match: realize_placeholder(match.group(1)), realized)
    return re.sub(r"\s+", " ", realized).strip()


def realize_examples(examples: list[str]) -> list[str]:
    seen: list[str] = []
    for example in examples:
        value = realize_example(example)
        if value and value not in seen:
            seen.append(value)
    return seen
