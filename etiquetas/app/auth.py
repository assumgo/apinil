"""Autenticação compartilhada com a área restrita (cookie apinil_session)."""

from __future__ import annotations

import hashlib

from fastapi import HTTPException, Request

from . import db

SESSION_COOKIE = "apinil_session"

# Chaves de permissão do projeto etiquetas.
PERMISSOES = (
    ("etiquetas.ver", "Ver as etiquetas e a lista"),
    ("etiquetas.criar", "Criar e editar etiquetas"),
    ("etiquetas.importar", "Importar etiquetas (ZPL/EPL/.btw)"),
    ("etiquetas.imprimir", "Imprimir etiquetas"),
    ("etiquetas.impressoras", "Administrar impressoras"),
    ("etiquetas.fontes", "Administrar fontes de dados"),
    ("etiquetas.grupos", "Administrar grupos e permissões"),
)
PERMISSOES_CHAVES = {chave for chave, _ in PERMISSOES}


def session_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _cookie_token(request) -> str:
    raw = request.headers.get("cookie", "")
    for part in raw.split(";"):
        name, _, value = part.strip().partition("=")
        if name == SESSION_COOKIE and value:
            return value
    return ""


def current_user(request) -> dict | None:
    token = _cookie_token(request)
    if not token or not db.database_url():
        return None
    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username, u.display_name, u.role
            FROM app_session s
            JOIN app_user u ON u.id = s.user_id
            WHERE s.id = %s AND s.expires_at > now() AND u.active
            """,
            (session_id(token),),
        ).fetchone()
    if not row:
        return None
    return {"id": row[0], "username": row[1], "name": row[2], "role": row[3]}


def permissoes_do_usuario(user: dict) -> list[str]:
    """Permissões efetivas (do usuário e dos seus grupos)."""
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT p.chave
            FROM etq_permissao p
            LEFT JOIN etq_grupo_usuario gu ON gu.grupo_id = p.grupo_id
            WHERE p.user_id = %s OR gu.user_id = %s
            """,
            (user["id"], user["id"]),
        ).fetchall()
    return sorted({row[0] for row in rows})


def tem_permissao(user: dict | None, chave: str) -> bool:
    if not user:
        return False
    if user.get("role") in ("master", "admin"):
        return True
    return chave in permissoes_do_usuario(user)


def usuario_atual(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    return user


def exigir(chave: str):
    """Dependência do FastAPI: exige login e a permissão indicada."""

    def dependencia(request: Request) -> dict:
        user = current_user(request)
        if not user:
            raise HTTPException(status_code=401, detail="Não autenticado.")
        if not tem_permissao(user, chave):
            raise HTTPException(status_code=403, detail="Sem permissão.")
        return user

    return dependencia
