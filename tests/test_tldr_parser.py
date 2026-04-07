from core.command_engine.parser.tldr_parser import TldrParser

def test_tldr_parser_basic():
    tldr_content = """
# grep: Search for patterns in files using regular expressions.
- Search for a pattern within a file:
  grep "search_pattern" path/to/file

- Search for an exact string (disable regex):
  grep --fixed-strings "exact_string" path/to/file

- Search recursively in current directory for a pattern:
  grep --recursive "search_pattern" .

- Show line numbers in output:
  grep --line-number "search_pattern" path/to/file
    """
    
    parser = TldrParser()
    command = parser.parse(tldr_content)
    
    assert command.name == "grep"
    assert "Search for patterns" in command.description
    assert len(command.examples) == 4
    assert "grep \"search_pattern\" path/to/file" in command.examples[0]
    assert len(command.parameters) == 0  # tldr格式没有参数部分

def test_tldr_parser_with_parameters():
    tldr_content = """
# command: Description
- Example line

- --option: Description of option (required)
- -f: Short option description
    """
    
    parser = TldrParser()
    command = parser.parse(tldr_content)
    
    assert len(command.parameters) == 2
    assert command.parameters[0].name == "--option"
    assert "Description of option" in command.parameters[0].description
    assert command.parameters[0].is_required is True
    assert command.parameters[1].name == "-f"
    assert "Short option" in command.parameters[1].description