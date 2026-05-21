import pytest
from core.command_engine.parser.man_parser import ManPageParser

def test_man_parser_with_special_chars():
    man_content = """
OPTIONS
     -@      Extended attributes
     --color=when
             Color output
     -D format
             Custom format
     -a, --all
             Show all files
     [--version]
             Show version
    """
    
    parser = ManPageParser()
    params = parser._parse_options(man_content)
    
    param_names = {p.name for p in params}
    assert '-@' in param_names
    assert '--color=when' in param_names
    assert '-D format' in param_names
    assert '-a' in param_names or '--all' in param_names
    assert '--version' in param_names


def test_man_parser_uses_first_alias_as_command_name():
    man_content = """
NAME
     grep, egrep, fgrep - file pattern searcher
    """

    command = ManPageParser().parse(man_content)

    assert command.name == "grep"
    assert command.description == "file pattern searcher"


def test_man_parser_handles_wrapped_aliases_and_shortens_description():
    man_content = """
NAME
     grep, egrep, fgrep, rgrep, bzgrep, bzegrep, bzfgrep, zgrep, zegrep,
     zfgrep - file pattern searcher

DESCRIPTION
     The grep utility searches any given input files, selecting lines that
     match one or more patterns.

     grep is used for simple patterns and basic regular expressions.

     The following options are available:

     -A num, --after-context=num
             Print num lines of trailing context after each match.
    """

    command = ManPageParser().parse(man_content)

    assert command.name == "grep"
    assert command.description.startswith("file pattern searcher")
    assert "zfgrep - file pattern searcher" not in command.description
    assert "The following options are available" not in command.description
    assert "--after-context" not in command.description
