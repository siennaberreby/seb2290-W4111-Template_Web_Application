from __future__ import annotations

import os
from typing import Any, Iterable, Sequence

import pymysql
from pymysql.cursors import DictCursor

from .AbstractBaseDataService import AbstractBaseDataService


def _split_composite_key(primary_key: str) -> list[str]:
    return [p for p in str(primary_key).split(",")]


class MySQLDataService(AbstractBaseDataService):
    """Generic MySQL CRUD service.

    Config keys:
      - ``table``: target table (required)
      - ``primary_key_fields``: list of column names making up the primary key (required)
      - ``allowed_columns``: optional iterable of columns this service may read/write;
        defaults to whatever the caller provides in payloads/templates.
      - ``database`` / ``host`` / ``port`` / ``user`` / ``password`` / ``unix_socket``:
        optional overrides; when omitted they come from MYSQL_* environment variables.
    """

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        if "table" not in config:
            raise ValueError("MySQLDataService requires 'table' in config")
        if "primary_key_fields" not in config or not config["primary_key_fields"]:
            raise ValueError("MySQLDataService requires non-empty 'primary_key_fields'")
        self._table: str = str(config["table"])
        self._primary_key_fields: list[str] = list(config["primary_key_fields"])
        allowed = config.get("allowed_columns")
        self._allowed_columns: set[str] | None = (
            set(allowed) if allowed is not None else None
        )
        self._connection_kwargs = self._build_connection_kwargs(config)

    @staticmethod
    def _build_connection_kwargs(config: dict) -> dict[str, Any]:
        host = config.get("host", os.getenv("MYSQL_HOST", "localhost"))
        port = int(config.get("port", os.getenv("MYSQL_PORT", "3306")))
        user = config.get("user", os.getenv("MYSQL_USER", "root"))
        password = config.get("password", os.getenv("MYSQL_PASSWORD", ""))
        database = config.get("database", os.getenv("MYSQL_DATABASE"))
        unix_socket = config.get("unix_socket", os.getenv("MYSQL_UNIX_SOCKET"))
        kwargs: dict[str, Any] = {
            "host": host,
            "port": port,
            "user": user,
            "password": password,
            "database": database,
            "cursorclass": DictCursor,
            "autocommit": True,
            "charset": "utf8mb4",
        }
        if unix_socket:
            kwargs["unix_socket"] = unix_socket
        return kwargs

    def _connect(self) -> pymysql.connections.Connection:
        return pymysql.connect(**self._connection_kwargs)

    def _quote(self, identifier: str) -> str:
        if not identifier.replace("_", "").isalnum():
            raise ValueError(f"Invalid SQL identifier: {identifier!r}")
        return f"`{identifier}`"

    def _filter_columns(self, payload: dict) -> dict:
        if self._allowed_columns is None:
            return dict(payload)
        return {k: v for k, v in payload.items() if k in self._allowed_columns}

    def _primary_key_values(self, primary_key: str) -> list[str]:
        parts = _split_composite_key(primary_key)
        if len(parts) != len(self._primary_key_fields):
            raise ValueError(
                f"Primary key {primary_key!r} does not match expected fields "
                f"{self._primary_key_fields}"
            )
        return parts

    def _where_clause(self, fields: Sequence[str]) -> str:
        return " AND ".join(f"{self._quote(f)} = %s" for f in fields)

    def retrieveByPrimaryKey(self, primary_key: str) -> dict:
        values = self._primary_key_values(primary_key)
        sql = (
            f"SELECT * FROM {self._quote(self._table)} "
            f"WHERE {self._where_clause(self._primary_key_fields)} LIMIT 1"
        )
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(sql, values)
            row = cur.fetchone()
        return dict(row) if row else {}

    def retrieveByTemplate(self, template: dict) -> list[dict]:
        template = self._filter_columns(template or {})
        base = f"SELECT * FROM {self._quote(self._table)}"
        params: list[Any] = []
        if template:
            conditions = " AND ".join(
                f"{self._quote(col)} = %s" for col in template.keys()
            )
            sql = f"{base} WHERE {conditions}"
            params = list(template.values())
        else:
            sql = base
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return [dict(r) for r in rows]

    def create(self, payload: dict) -> str:
        data = self._filter_columns(payload)
        if not data:
            raise ValueError("create payload is empty")
        columns = list(data.keys())
        placeholders = ", ".join(["%s"] * len(columns))
        sql = (
            f"INSERT INTO {self._quote(self._table)} "
            f"({', '.join(self._quote(c) for c in columns)}) "
            f"VALUES ({placeholders})"
        )
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(sql, list(data.values()))
            last_id = cur.lastrowid
        pk_parts: list[str] = []
        for field in self._primary_key_fields:
            if field in data and data[field] is not None:
                pk_parts.append(str(data[field]))
            elif last_id and len(self._primary_key_fields) == 1:
                pk_parts.append(str(last_id))
            else:
                pk_parts.append("")
        return ",".join(pk_parts)

    def updateByPrimaryKey(self, primary_key: str, payload: dict) -> int:
        values = self._primary_key_values(primary_key)
        data = self._filter_columns(payload)
        for field in self._primary_key_fields:
            data.pop(field, None)
        if not data:
            return 0
        set_clause = ", ".join(f"{self._quote(c)} = %s" for c in data.keys())
        sql = (
            f"UPDATE {self._quote(self._table)} SET {set_clause} "
            f"WHERE {self._where_clause(self._primary_key_fields)}"
        )
        params = list(data.values()) + values
        with self._connect() as conn, conn.cursor() as cur:
            affected = cur.execute(sql, params)
        return int(affected)

    def deleteByPrimaryKey(self, primary_key: str) -> int:
        values = self._primary_key_values(primary_key)
        sql = (
            f"DELETE FROM {self._quote(self._table)} "
            f"WHERE {self._where_clause(self._primary_key_fields)}"
        )
        with self._connect() as conn, conn.cursor() as cur:
            affected = cur.execute(sql, values)
        return int(affected)
