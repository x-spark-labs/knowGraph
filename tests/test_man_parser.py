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