def merge_command_template() -> str:
    return (
        "MERGE (c:Command {name: $name}) "
        "SET c.description = $description, c.category = $category, c.source = $source"
    )


def merge_relation_template(relation_type: str) -> str:
    return (
        "MATCH (a:Command {name: $source}), (b:Entity {name: $target}) "
        f"MERGE (a)-[:{relation_type.upper()}]->(b)"
    )
