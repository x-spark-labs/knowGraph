from core.command_engine.parser.custom_parser import CustomParser
from core.command_engine.models import Parameter, FunctionCall

def test_custom_json_parser():
    json_content = """
    {
        "name": "docker",
        "description": "Container management tool",
        "usage": "docker [OPTIONS] COMMAND",
        "category": "Container",
        "examples": [
            "docker run hello-world",
            "docker ps -a"
        ],
        "parameters": [
            {
                "name": "--help",
                "description": "Show help",
                "required": false
            }
        ],
        "functions": [
            {
                "name": "create_container",
                "description": "Create a new container",
                "source": "docker",
                "parameters": [
                    {"name": "image", "description": "Container image", "required": true}
                ]
            }
        ]
    }
    """
    
    parser = CustomParser()
    command = parser.parse_json(json_content)
    
    assert command.name == "docker"
    assert command.category == "Container"
    assert len(command.parameters) == 1
    assert command.parameters[0].name == "--help"
    assert len(command.functions) == 1
    assert command.functions[0].name == "create_container"
    assert command.functions[0].parameters[0].name == "image"

def test_custom_yaml_parser():
    yaml_content = """
    name: git
    description: Distributed version control system
    usage: git [--version] [--help] [-C <path>] command [args]
    category: Version Control
    examples:
      - git clone https://github.com/user/repo.git
      - git status -s
    parameters:
      - name: --version
        description: Show version information
        required: false
    functions:
      - name: commit
        description: Record changes to repository
        source: git
        parameters:
          - name: message
            description: Commit message
            required: true
    """
    
    parser = CustomParser()
    command = parser.parse_yaml(yaml_content)
    
    assert command.name == "git"
    assert command.category == "Version Control"
    assert "git clone" in command.examples[0]
    assert len(command.functions) == 1
    assert command.functions[0].name == "commit"
    assert command.functions[0].parameters[0].name == "message"