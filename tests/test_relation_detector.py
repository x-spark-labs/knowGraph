from core.command_engine.analyzer.relation_detector import RelationDetector
from core.command_engine.models import Command

def test_relation_detection():
    # 创建测试命令
    ls = Command(name="ls", description="List files", category="File Management")
    grep = Command(name="grep", description="Search text", category="Text Processing")
    find = Command(name="find", description="Find files", category="File Management")
    stop = Command(name="stop", description="Stop service")
    
    all_commands = {cmd.name: cmd for cmd in [ls, grep, find, stop]}
    
    detector = RelationDetector()
    
    # 测试ls的关系
    ls_relations = detector.detect_relations(ls, all_commands)
    assert "find" in ls_relations["similar"]  # 相同类别
    assert "grep" in ls_relations["complementary"]  # 预设互补关系
    
    # 测试预设的互补关系
    grep_relations = detector.detect_relations(grep, all_commands)
    assert "find" in grep_relations["complementary"]
    assert "sed" in grep_relations["complementary"]
    
    # 测试预设的相反关系
    start_cmd = Command(name="start", description="Start service")
    start_relations = detector.detect_relations(start_cmd, all_commands)
    assert "stop" in start_relations["opposite"]
    
    # 测试依赖关系
    ssh_cmd = Command(name="ssh", description="Secure shell")
    ssh_relations = detector.detect_relations(ssh_cmd, all_commands)
    assert "ssh-keygen" in ssh_relations["dependency"]