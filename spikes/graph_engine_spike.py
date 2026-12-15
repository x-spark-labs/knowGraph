#!/usr/bin/env python3
"""Graph engine spike for knowGraph phase 2.

Compares Kùzu, CozoDB and DuckDB on a deterministic synthetic dataset of
120 commands: build time, artifact size, and the five graph queries that
the app needs (neighborhood, shortest path, pipelines, alternatives,
clusters). Prints a JSON report to stdout. Run with spikes/.venv/python.
"""

import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
import traceback

COMMANDS = [
    "ls", "cp", "mv", "rm", "mkdir", "rmdir", "find", "xargs", "tar", "gzip",
    "gunzip", "grep", "egrep", "fgrep", "sed", "awk", "gawk", "sort", "uniq", "cut",
    "tr", "wc", "head", "tail", "cat", "less", "more", "tee", "diff", "cmp",
    "patch", "ssh", "scp", "sftp", "curl", "wget", "ping", "ps", "top", "htop",
    "kill", "pkill", "df", "du", "free", "uname", "uptime", "date", "cal", "chmod",
    "chown", "chgrp", "ln", "touch", "stat", "file", "which", "whereis", "locate", "mount",
]
COMMANDS += [f"util{i:03d}" for i in range(1, 61)]

CATEGORIES = [
    "Text Processing",
    "File Management",
    "System Information",
    "Networking",
    "Archiving",
    "Permissions",
]


def build_dataset(seed: int = 7) -> dict:
    rng = random.Random(seed)
    categories = {name: CATEGORIES[index % len(CATEGORIES)] for index, name in enumerate(COMMANDS)}

    similar = set()
    for category in CATEGORIES:
        members = [name for name in COMMANDS if categories[name] == category]
        for name in members:
            peers = rng.sample([m for m in members if m != name], min(4, len(members) - 1))
            for peer in peers:
                similar.add((name, peer))
                similar.add((peer, name))

    chains = [
        ("find", "xargs", "grep", "sort", "uniq"),
        ("ls", "grep", "cut", "sort", "head"),
        ("cat", "grep", "awk", "sort", "tail"),
        ("tar", "gzip", "scp", "ssh", "curl"),
        ("ps", "grep", "cut", "sort", "uniq"),
        ("find", "grep", "wc", "sort", "head"),
    ]
    complementary = set()
    for chain in chains:
        for left, right in zip(chain, chain[1:]):
            complementary.add((left, right))

    alternative_pairs = [
        ("grep", "egrep"), ("grep", "fgrep"), ("cat", "less"), ("cat", "more"),
        ("diff", "cmp"), ("awk", "gawk"), ("which", "whereis"), ("top", "htop"),
        ("curl", "wget"), ("gzip", "gunzip"),
    ]
    alternatives = set()
    for left, right in alternative_pairs:
        if left in categories and right in categories:
            alternatives.add((left, right))
            alternatives.add((right, left))

    return {
        "commands": list(COMMANDS),
        "categories": categories,
        "similar": sorted(similar),
        "complementary": sorted(complementary),
        "alternatives": sorted(alternatives),
    }


def dir_size(path: str) -> int:
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            total += os.path.getsize(os.path.join(root, name))
    return total


def timed(func, repeat: int = 5) -> float:
    samples = []
    for _ in range(repeat):
        started = time.perf_counter()
        func()
        samples.append((time.perf_counter() - started) * 1000)
    return round(statistics.median(samples), 3)


def run_kuzu(dataset: dict, workdir: str) -> dict:
    report = {"engine": "kuzu", "errors": []}
    started = time.perf_counter()
    import kuzu  # noqa: F401

    report["import_ms"] = round((time.perf_counter() - started) * 1000, 3)
    report["version"] = getattr(kuzu, "__version__", "unknown")

    db_path = os.path.join(workdir, "kuzu_db")
    db = kuzu.Database(db_path)
    conn = kuzu.Connection(db)
    started = time.perf_counter()
    conn.execute("CREATE NODE TABLE Command(name STRING, category STRING, PRIMARY KEY(name))")
    conn.execute("CREATE REL TABLE SIMILAR(FROM Command TO Command)")
    conn.execute("CREATE REL TABLE COMPLEMENTARY(FROM Command TO Command)")
    conn.execute("CREATE REL TABLE ALTERNATIVE(FROM Command TO Command)")
    try:
        conn.execute("BEGIN TRANSACTION")
    except Exception:  # noqa: BLE001 - older/newer versions may auto-commit
        pass
    for name in dataset["commands"]:
        conn.execute(
            "CREATE (:Command {name: $name, category: $category})",
            {"name": name, "category": dataset["categories"][name]},
        )
    for src, dst in dataset["similar"]:
        conn.execute(
            "MATCH (a:Command {name: $src}), (b:Command {name: $dst}) CREATE (a)-[:SIMILAR]->(b)",
            {"src": src, "dst": dst},
        )
    for src, dst in dataset["complementary"]:
        conn.execute(
            "MATCH (a:Command {name: $src}), (b:Command {name: $dst}) "
            "CREATE (a)-[:COMPLEMENTARY]->(b)",
            {"src": src, "dst": dst},
        )
    for src, dst in dataset["alternatives"]:
        conn.execute(
            "MATCH (a:Command {name: $src}), (b:Command {name: $dst}) CREATE (a)-[:ALTERNATIVE]->(b)",
            {"src": src, "dst": dst},
        )
    try:
        conn.execute("COMMIT")
    except Exception:  # noqa: BLE001
        pass
    report["build_ms"] = round((time.perf_counter() - started) * 1000, 3)

    queries = {
        "neighborhood": (
            "MATCH (a:Command {name: $name})-[:SIMILAR*1..2]-(b:Command) "
            "RETURN DISTINCT b.name LIMIT 50",
            {"name": "grep"},
        ),
        "shortest_path": (
            "MATCH (a:Command {name: $src})-[e*1..4]-(b:Command {name: $dst}) "
            "RETURN length(e) AS d ORDER BY d LIMIT 1",
            {"src": "find", "dst": "sort"},
        ),
        "pipelines": (
            "MATCH p = (a:Command {name: $name})-[:COMPLEMENTARY*2..3]->(b:Command) "
            "RETURN b.name LIMIT 5",
            {"name": "find"},
        ),
        "alternatives": (
            "MATCH (a:Command {name: $name})-[:ALTERNATIVE]-(b:Command) RETURN b.name",
            {"name": "cat"},
        ),
        "clusters": (
            "MATCH (c:Command) RETURN c.category, count(*) ORDER BY count(*) DESC",
            {},
        ),
    }
    report["queries"] = {}
    for label, (cypher, params) in queries.items():
        try:
            def execute(cypher=cypher, params=params):
                result = conn.execute(cypher, params)
                while result.has_next():
                    result.get_next()

            report["queries"][label] = {"ms": timed(execute), "ok": True}
        except Exception as exc:  # noqa: BLE001 - spike records engine errors
            report["queries"][label] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    for closer in (getattr(conn, "close", None), getattr(db, "close", None)):
        if closer is not None:
            try:
                closer()
            except Exception:  # noqa: BLE001
                pass
    report["size_bytes"] = dir_size(db_path)
    return report


def _cozo_column(result, column: str) -> list:
    if isinstance(result, dict):
        headers = result.get("headers") or []
        if column in headers:
            index = headers.index(column)
            return [str(row[index]) for row in result.get("rows", [])]
    if hasattr(result, "to_dict"):
        try:
            return [str(value) for value in result[column]]
        except Exception:  # noqa: BLE001 - result formats differ across pycozo versions
            pass
    try:
        return [str(row[0]) for row in result.rows()]
    except Exception:  # noqa: BLE001
        return []


def run_cozo(dataset: dict, workdir: str) -> dict:
    report = {"engine": "cozo", "errors": []}
    started = time.perf_counter()
    from pycozo.client import Client

    report["import_ms"] = round((time.perf_counter() - started) * 1000, 3)
    db_path = os.path.join(workdir, "cozo.db")
    try:
        client = Client("sqlite", db_path)
        storage = "sqlite"
    except Exception:  # noqa: BLE001 - fallback to in-memory client
        client = Client()
        storage = "mem"
    report["storage"] = storage

    started = time.perf_counter()
    client.run(":create command {name: String => category: String}")
    client.run(":create similar {src: String, dst: String}")
    client.run(":create complementary {src: String, dst: String}")
    client.run(":create alternative {src: String, dst: String}")
    command_rows = [[name, dataset["categories"][name]] for name in dataset["commands"]]
    client.run("?[name, category] <- $rows :put command {name => category}", {"rows": command_rows})
    client.run("?[src, dst] <- $rows :put similar {src, dst}", {"rows": [list(pair) for pair in dataset["similar"]]})
    client.run(
        "?[src, dst] <- $rows :put complementary {src, dst}",
        {"rows": [list(pair) for pair in dataset["complementary"]]},
    )
    client.run(
        "?[src, dst] <- $rows :put alternative {src, dst}",
        {"rows": [list(pair) for pair in dataset["alternatives"]]},
    )
    report["build_ms"] = round((time.perf_counter() - started) * 1000, 3)
    if storage == "sqlite" and os.path.exists(db_path):
        report["size_bytes"] = dir_size(db_path)

    hop_rules = """
hop[a, b] := *similar[a, b]
hop[a, b] := *complementary[a, b]
hop[a, b] := *alternative[a, b]
reach2[a, b] := hop[a, b]
reach2[a, b] := hop[a, c], hop[c, b]
p2[a, b] := *complementary[a, c], *complementary[c, b]
p3[a, b] := p2[a, c], *complementary[c, b]
"""
    scripts = {
        "neighborhood": (hop_rules + '?[b] := reach2["grep", b]', {}),
        "pipelines": (
            "p2[a, b] := *complementary[a, c], *complementary[c, b]\n"
            "p3[a, b] := p2[a, c], *complementary[c, b]\n"
            '?[b] := p2["find", b]\n'
            '?[b] := p3["find", b]\n',
            {},
        ),
        "alternatives": ('?[b] := *alternative["cat", b]', {}),
        "clusters": ("?[category, count(name)] := *command[name, category]", {}),
    }

    report["queries"] = {}
    for label in ("neighborhood", "pipelines", "alternatives", "clusters"):
        script, params = scripts[label]
        try:
            def execute(script=script, params=params):
                client.run(script, params)

            report["queries"][label] = {"ms": timed(execute), "ok": True}
        except Exception as exc:  # noqa: BLE001
            report["queries"][label] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    # shortest path: check increasing depth until a path exists
    start = time.perf_counter()
    try:
        found = None
        for depth, script in enumerate(
            [
                'p1[a, b] := *similar[a, b]\np1[a, b] := *complementary[a, b]\n'
                'p1[a, b] := *alternative[a, b]\n?[b] := p1["find", b]',
                'p1[a, b] := *similar[a, b]\np1[a, b] := *complementary[a, b]\n'
                'p1[a, b] := *alternative[a, b]\n'
                'p2[a, b] := p1[a, c], p1[c, b]\n?[b] := p2["find", b]',
                'p1[a, b] := *similar[a, b]\np1[a, b] := *complementary[a, b]\n'
                'p1[a, b] := *alternative[a, b]\n'
                'p2[a, b] := p1[a, c], p1[c, b]\n'
                'p3[a, b] := p2[a, c], p1[c, b]\n?[b] := p3["find", b]',
                'p1[a, b] := *similar[a, b]\np1[a, b] := *complementary[a, b]\n'
                'p1[a, b] := *alternative[a, b]\n'
                'p2[a, b] := p1[a, c], p1[c, b]\n'
                'p3[a, b] := p2[a, c], p1[c, b]\n'
                'p4[a, b] := p3[a, c], p1[c, b]\n?[b] := p4["find", b]',
            ],
            start=1,
        ):
            result = client.run(script)
            names = _cozo_column(result, "b")
            if "sort" in names:
                found = depth
                break
        report["queries"]["shortest_path"] = {
            "ms": round((time.perf_counter() - start) * 1000, 3),
            "ok": found is not None,
            "depth": found,
        }
    except Exception as exc:  # noqa: BLE001
        report["queries"]["shortest_path"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return report


def run_duckdb(dataset: dict, workdir: str) -> dict:
    report = {"engine": "duckdb", "errors": []}
    started = time.perf_counter()
    import duckdb

    report["import_ms"] = round((time.perf_counter() - started) * 1000, 3)
    report["version"] = duckdb.__version__

    db_path = os.path.join(workdir, "duck.db")
    conn = duckdb.connect(db_path)
    started = time.perf_counter()
    conn.execute("CREATE TABLE commands(name TEXT PRIMARY KEY, category TEXT)")
    conn.execute("CREATE TABLE edges(src TEXT, dst TEXT, kind TEXT)")
    conn.executemany(
        "INSERT INTO commands VALUES (?, ?)",
        [(name, dataset["categories"][name]) for name in dataset["commands"]],
    )
    edges = (
        [(src, dst, "similar") for src, dst in dataset["similar"]]
        + [(src, dst, "complementary") for src, dst in dataset["complementary"]]
        + [(src, dst, "alternative") for src, dst in dataset["alternatives"]]
    )
    conn.executemany("INSERT INTO edges VALUES (?, ?, ?)", edges)
    conn.execute("CREATE INDEX edges_src ON edges(src)")
    conn.execute("CREATE INDEX edges_dst ON edges(dst)")
    report["build_ms"] = round((time.perf_counter() - started) * 1000, 3)
    report["size_bytes"] = dir_size(db_path)

    duckpgq_available = False
    try:
        conn.execute("INSTALL duckpgq; LOAD duckpgq;")
        duckpgq_available = True
    except Exception as exc:  # noqa: BLE001
        report["errors"].append(f"duckpgq unavailable: {type(exc).__name__}")
    report["duckpgq_available"] = duckpgq_available

    neighborhood_sql = """
        WITH RECURSIVE walk(node, depth) AS (
            SELECT ?, 0
            UNION
            SELECT CASE WHEN e.src = walk.node THEN e.dst ELSE e.src END, walk.depth + 1
            FROM walk
            JOIN edges e ON e.src = walk.node OR e.dst = walk.node
            WHERE walk.depth < 2 AND e.kind IN ('similar', 'complementary')
        )
        SELECT DISTINCT node FROM walk WHERE depth > 0 LIMIT 50
    """
    path_sql = """
        WITH RECURSIVE bfs(node, depth) AS (
            SELECT ?, 0
            UNION
            SELECT CASE WHEN e.src = bfs.node THEN e.dst ELSE e.src END, bfs.depth + 1
            FROM bfs
            JOIN edges e ON e.src = bfs.node OR e.dst = bfs.node
            WHERE bfs.depth < 4
        )
        SELECT MIN(depth) FROM bfs WHERE node = ?
    """
    queries = {
        "neighborhood": (neighborhood_sql, ("grep",)),
        "shortest_path": (path_sql, ("find", "sort")),
        "pipelines": (
            "SELECT e2.dst FROM edges e1 JOIN edges e2 ON e1.dst = e2.src "
            "WHERE e1.src = ? AND e1.kind = 'complementary' AND e2.kind = 'complementary' LIMIT 5",
            ("find",),
        ),
        "alternatives": (
            "SELECT dst FROM edges WHERE src = ? AND kind = 'alternative'",
            ("cat",),
        ),
        "clusters": (
            "SELECT category, count(*) FROM commands GROUP BY category ORDER BY count(*) DESC",
            (),
        ),
    }
    report["queries"] = {}
    for label, (sql, params) in queries.items():
        try:
            def execute(sql=sql, params=params):
                conn.execute(sql, params).fetchall()

            report["queries"][label] = {"ms": timed(execute), "ok": True}
        except Exception as exc:  # noqa: BLE001
            report["queries"][label] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return report


def main() -> None:
    dataset = build_dataset()
    report = {
        "platform": {
            "machine": platform.machine(),
            "system": platform.system(),
            "python": sys.version.split()[0],
        },
        "dataset": {
            "commands": len(dataset["commands"]),
            "similar_edges": len(dataset["similar"]),
            "complementary_edges": len(dataset["complementary"]),
            "alternative_edges": len(dataset["alternatives"]),
        },
        "engines": {},
    }
    runners = {"kuzu": run_kuzu, "cozo": run_cozo, "duckdb": run_duckdb}
    for name, runner in runners.items():
        with tempfile.TemporaryDirectory() as workdir:
            try:
                report["engines"][name] = runner(dataset, workdir)
            except Exception as exc:  # noqa: BLE001
                report["engines"][name] = {
                    "engine": name,
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "trace": traceback.format_exc(limit=3),
                }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
