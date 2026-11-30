"""Read tables and views from SQL Server catalog views. SELECT statements only."""

import pyodbc

# Only the objects the sample database shipped with: anything created later was
# added locally and does not belong in a public repository.
OBJECTS = """
SELECT o.object_id, s.name, o.name, o.type, CAST(ep.value AS nvarchar(4000)), m.definition
FROM sys.objects o
JOIN sys.schemas s ON s.schema_id = o.schema_id
LEFT JOIN sys.extended_properties ep ON ep.class = 1 AND ep.major_id = o.object_id
     AND ep.minor_id = 0 AND ep.name = 'MS_Description'
LEFT JOIN sys.sql_modules m ON m.object_id = o.object_id
WHERE o.type IN ('U', 'V') AND o.is_ms_shipped = 0 AND o.name <> 'sysdiagrams'
  AND CAST(o.create_date AS date) = (
      SELECT CAST(MIN(create_date) AS date) FROM sys.objects
      WHERE type IN ('U', 'V') AND is_ms_shipped = 0)
ORDER BY s.name, o.name
"""

COLUMNS = """
SELECT c.object_id, c.name,
       CASE WHEN t.is_assembly_type = 1 THEN t.name ELSE TYPE_NAME(c.system_type_id) END,
       c.max_length, c.precision, c.scale, c.is_nullable, CAST(ep.value AS nvarchar(4000))
FROM sys.columns c
JOIN sys.types t ON t.user_type_id = c.user_type_id
LEFT JOIN sys.extended_properties ep ON ep.class = 1 AND ep.major_id = c.object_id
     AND ep.minor_id = c.column_id AND ep.name = 'MS_Description'
ORDER BY c.object_id, c.column_id
"""

INDEXES = """
SELECT i.object_id, i.name, i.is_primary_key, i.is_unique_constraint, i.is_unique, c.name
FROM sys.indexes i
JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
WHERE i.type IN (1, 2, 5, 6) AND ic.is_included_column = 0
ORDER BY i.object_id, i.name, ic.key_ordinal, ic.index_column_id
"""

FOREIGN_KEYS = """
SELECT f.parent_object_id, f.name, s.name, o.name, pc.name, rc.name
FROM sys.foreign_keys f
JOIN sys.foreign_key_columns k ON k.constraint_object_id = f.object_id
JOIN sys.objects o ON o.object_id = f.referenced_object_id
JOIN sys.schemas s ON s.schema_id = o.schema_id
JOIN sys.columns pc ON pc.object_id = k.parent_object_id AND pc.column_id = k.parent_column_id
JOIN sys.columns rc ON rc.object_id = k.referenced_object_id AND rc.column_id = k.referenced_column_id
ORDER BY f.parent_object_id, f.name, k.constraint_column_id
"""

DEPENDENCIES = """
SELECT DISTINCT vs.name, v.name, os.name, o.name
FROM sys.sql_expression_dependencies d
JOIN sys.views v ON v.object_id = d.referencing_id
JOIN sys.schemas vs ON vs.schema_id = v.schema_id
JOIN sys.objects o ON o.object_id = d.referenced_id
JOIN sys.schemas os ON os.schema_id = o.schema_id
ORDER BY 1, 2, 3, 4
"""


def read(server: str, database: str) -> dict:
    connection = pyodbc.connect(
        f"Driver={{ODBC Driver 17 for SQL Server}};Server={server};Database={database};"
        "Trusted_Connection=yes;ApplicationIntent=ReadOnly",
        autocommit=True,
    )
    try:
        rows = lambda query: connection.cursor().execute(query).fetchall()

        objects = {}
        for object_id, schema, name, kind, description, sql in rows(OBJECTS):
            objects[object_id] = {
                "schema": schema, "name": name,
                "kind": "view" if kind.strip() == "V" else "table",
                "description": description, "sql": sql,
                "columns": [], "primary_key": [], "unique": [], "indexes": [], "foreign_keys": [],
            }

        for object_id, name, type_name, max_length, precision, scale, nullable, text in rows(COLUMNS):
            if object_id in objects:
                objects[object_id]["columns"].append({
                    "name": name, "type": type_name, "max_length": max_length,
                    "precision": precision, "scale": scale, "nullable": bool(nullable),
                    "description": text,
                })

        indexes = {}
        for object_id, name, primary, constraint, unique, column in rows(INDEXES):
            indexes.setdefault((object_id, name, primary, constraint, unique), []).append(column)
        for (object_id, name, primary, constraint, unique), columns in indexes.items():
            if object_id not in objects or objects[object_id]["kind"] == "view":
                continue
            if primary:
                objects[object_id]["primary_key"] = columns
            elif constraint:
                objects[object_id]["unique"].append(columns)
            else:
                objects[object_id]["indexes"].append(
                    {"name": name, "columns": columns, "unique": bool(unique)})

        keys = {}
        for object_id, name, schema, table, column, referenced in rows(FOREIGN_KEYS):
            key = keys.setdefault((object_id, name), {"name": name, "to": (schema, table), "columns": {}})
            key["columns"][column] = referenced
        known = {(o["schema"], o["name"]) for o in objects.values()}
        for (object_id, _), key in keys.items():
            if object_id in objects and key["to"] in known:
                objects[object_id]["foreign_keys"].append(key)

        return {
            "database": database,
            "objects": list(objects.values()),
            "dependencies": [tuple(row) for row in rows(DEPENDENCIES)],
        }
    finally:
        connection.close()
