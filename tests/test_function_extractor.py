import pytest
from unittest.mock import patch, MagicMock
from core.command_engine.analyzer.function_extractor import FunctionExtractor
from core.command_engine.models import FunctionCall

@patch('subprocess.run')
def test_function_extractor_success(mock_run):
    # 模拟strace输出
    strace_output = """
    execve("/bin/ls", ["ls"], 0x7ffd689e7e20 /* 23 vars */) = 0
    brk(NULL)                               = 0x55f5a1d1a000
    openat(AT_FDCWD, "/etc/ld.so.cache", O_RDONLY|O_CLOEXEC) = 3
    """
    
    # 配置模拟对象
    mock_result = MagicMock()
    mock_result.stderr = strace_output
    mock_run.return_value = mock_result
    
    extractor = FunctionExtractor()
    functions = extractor.extract_functions("ls")
    
    assert len(functions) >= 2
    assert any(f.name == "execve" for f in functions)
    assert any(f.name == "openat" for f in functions)
    assert functions[0].source == "system"

def test_function_extractor_fallback():
    extractor = FunctionExtractor()
    # 模拟命令执行失败
    with patch('subprocess.run', side_effect=FileNotFoundError):
        functions = extractor.extract_functions("unknown_command")
        
        assert len(functions) == 1
        assert "No function data" in functions[0].description

def test_function_extractor_parameter_extraction():
    extractor = FunctionExtractor()
    params = extractor._extract_parameters('"filename.txt", O_RDONLY, 0644')
    
    assert len(params) == 3
    assert params[0].name == "arg1"
    assert "string" in params[0].description
    assert params[1].name == "arg2"
    assert params[2].name == "arg3"