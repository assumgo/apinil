"""Acesso ao PostgreSQL compartilhado com a área restrita."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

import psycopg

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


@contextmanager
def connect():
    with psycopg.connect(database_url(), autocommit=True) as conn:
        yield conn


def run_schema() -> None:
    """Cria/atualiza as tabelas do projeto etiquetas (idempotente)."""
    url = database_url()
    if not url:
        print("DATABASE_URL ausente; o projeto etiquetas fica indisponível.")
        return
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    statements = [part.strip() for part in schema.split(";") if part.strip()]
    with psycopg.connect(url, autocommit=True) as conn:
        for statement in statements:
            conn.execute(statement)
    print("Schema do etiquetas aplicado.")
