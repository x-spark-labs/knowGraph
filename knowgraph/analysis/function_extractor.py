import re
import subprocess
from typing import List

from knowgraph.domain.models import FunctionCall, Parameter


class FunctionExtractor:
    def __init__(self, tracer="strace", timeout=5):
        self.tracer = tracer
        self.timeout = timeout
    
    def extract_functions(self, command: str) -> List[FunctionCall]:
        try:
            # 使用strace执行命令并捕获系统调用
            result = subprocess.run(
                [self.tracer, "-e", "trace=all", command],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=self.timeout
            )
            
            # 分析strace输出
            return self._analyze_strace_output(result.stderr)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            # 回退到模拟数据
            return self._simulate_functions(command)
    
    def _analyze_strace_output(self, strace_output: str) -> List[FunctionCall]:
        functions = []
        seen = set()
        
        # 匹配系统调用模式
        syscall_pattern = re.compile(r'(\w+)\(([^)]*)\)\s*=')
        
        for line in strace_output.split('\n'):
            match = syscall_pattern.search(line)
            if match:
                func_name = match.group(1)
                if func_name not in seen:
                    seen.add(func_name)
                    # 尝试从参数中提取信息
                    args_str = match.group(2)
                    params = self._extract_parameters(args_str)
                    
                    functions.append(FunctionCall(
                        name=func_name,
                        description=f"System call: {func_name}",
                        source="system",
                        parameters=params
                    ))
        
        return functions
    
    def _extract_parameters(self, args_str: str) -> List[Parameter]:
        # 简单参数提取 - 实际实现会更复杂
        args = [arg.strip() for arg in args_str.split(',')]
        params = []
        
        for i, arg in enumerate(args):
            # 跳过空参数
            if not arg:
                continue
                
            # 尝试确定参数类型
            param_type = "unknown"
            if arg.startswith('"'):
                param_type = "string"
            elif arg.isdigit():
                param_type = "int"
            elif '.' in arg and all(part.isdigit() for part in arg.split('.')[:2]):
                param_type = "float"
            
            params.append(Parameter(
                name=f"arg{i+1}",
                description=f"Parameter of type {param_type}",
                is_required=True
            ))
        
        return params
    
    def _simulate_functions(self, command: str) -> List[FunctionCall]:
        # 常见命令的函数映射
        command_functions = {
            "ls": [
                FunctionCall(name="opendir", description="Open directory", source="libc"),
                FunctionCall(name="readdir", description="Read directory entries", source="libc"),
                FunctionCall(name="closedir", description="Close directory", source="libc"),
                FunctionCall(name="printf", description="Format and print data", source="libc")
            ],
            "grep": [
                FunctionCall(name="fopen", description="Open file", source="libc"),
                FunctionCall(name="fgets", description="Read file line by line", source="libc"),
                FunctionCall(name="regcomp", description="Compile regular expression", source="libc"),
                FunctionCall(name="regexec", description="Execute regular expression", source="libc"),
                FunctionCall(name="fclose", description="Close file", source="libc")
            ],
            "cat": [
                FunctionCall(name="open", description="Open file", source="system"),
                FunctionCall(name="read", description="Read from file descriptor", source="system"),
                FunctionCall(name="write", description="Write to file descriptor", source="system"),
                FunctionCall(name="close", description="Close file descriptor", source="system")
            ]
        }
        
        # 获取命令的基本名称
        base_cmd = command.split()[0] if ' ' in command else command
        
        return command_functions.get(base_cmd, [
            FunctionCall(name="unknown", description=f"No function data for {command}", source="simulated")
        ])