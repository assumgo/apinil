"""Grupos de acesso e permissões (por grupo ou por usuário)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import auth, db

router = APIRouter(prefix="/etiquetas/api", tags=["acesso"])

exigir_grupos = auth.exigir("etiquetas.grupos")


class GrupoIn(BaseModel):
    nome: str
    descricao: str = ""


class UsuariosIn(BaseModel):
    ids: list[int] = []


class PermissoesIn(BaseModel):
    chaves: list[str] = []


def _limpar_chaves(chaves) -> list[str]:
    return sorted({c for c in chaves if c in auth.PERMISSOES_CHAVES})


@router.get("/grupos")
def listar_grupos(user: dict = Depends(exigir_grupos)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT g.id, g.nome, g.descricao,
                   (SELECT count(*) FROM etq_grupo_usuario gu WHERE gu.grupo_id = g.id),
                   (SELECT count(*) FROM etq_permissao p WHERE p.grupo_id = g.id)
            FROM etq_grupo g
            ORDER BY lower(g.nome)
            """
        ).fetchall()
    return {
        "grupos": [
            {"id": r[0], "nome": r[1], "descricao": r[2], "membros": r[3], "permissoes": r[4]}
            for r in rows
        ]
    }


@router.post("/grupos")
def criar_grupo(dados: GrupoIn, user: dict = Depends(exigir_grupos)) -> dict:
    nome = dados.nome.strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Informe o nome do grupo.")
    with db.connect() as conn:
        existe = conn.execute(
            "SELECT id FROM etq_grupo WHERE lower(nome) = lower(%s)", (nome,)
        ).fetchone()
        if existe:
            raise HTTPException(status_code=400, detail="Já existe um grupo com este nome.")
        row = conn.execute(
            "INSERT INTO etq_grupo (nome, descricao) VALUES (%s, %s) RETURNING id",
            (nome, dados.descricao.strip()),
        ).fetchone()
    return {"id": row[0]}


@router.get("/grupos/{grupo_id}")
def detalhe_grupo(grupo_id: int, user: dict = Depends(exigir_grupos)) -> dict:
    with db.connect() as conn:
        g = conn.execute(
            "SELECT id, nome, descricao FROM etq_grupo WHERE id = %s", (grupo_id,)
        ).fetchone()
        if not g:
            raise HTTPException(status_code=404, detail="Grupo não encontrado.")
        usuarios = [
            r[0]
            for r in conn.execute(
                "SELECT user_id FROM etq_grupo_usuario WHERE grupo_id = %s", (grupo_id,)
            ).fetchall()
        ]
        chaves = [
            r[0]
            for r in conn.execute(
                "SELECT chave FROM etq_permissao WHERE grupo_id = %s", (grupo_id,)
            ).fetchall()
        ]
    return {"id": g[0], "nome": g[1], "descricao": g[2], "usuarios": usuarios, "chaves": sorted(chaves)}


@router.put("/grupos/{grupo_id}")
def atualizar_grupo(grupo_id: int, dados: GrupoIn, user: dict = Depends(exigir_grupos)) -> dict:
    nome = dados.nome.strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Informe o nome do grupo.")
    with db.connect() as conn:
        if not conn.execute("SELECT id FROM etq_grupo WHERE id = %s", (grupo_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Grupo não encontrado.")
        dup = conn.execute(
            "SELECT id FROM etq_grupo WHERE lower(nome) = lower(%s) AND id <> %s", (nome, grupo_id)
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="Já existe um grupo com este nome.")
        conn.execute(
            "UPDATE etq_grupo SET nome = %s, descricao = %s WHERE id = %s",
            (nome, dados.descricao.strip(), grupo_id),
        )
    return {"ok": True}


@router.delete("/grupos/{grupo_id}")
def excluir_grupo(grupo_id: int, user: dict = Depends(exigir_grupos)) -> dict:
    with db.connect() as conn:
        removidos = conn.execute("DELETE FROM etq_grupo WHERE id = %s", (grupo_id,)).rowcount
    if not removidos:
        raise HTTPException(status_code=404, detail="Grupo não encontrado.")
    return {"ok": True}


@router.post("/grupos/{grupo_id}/usuarios")
def definir_usuarios(grupo_id: int, dados: UsuariosIn, user: dict = Depends(exigir_grupos)) -> dict:
    with db.connect() as conn:
        if not conn.execute("SELECT id FROM etq_grupo WHERE id = %s", (grupo_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Grupo não encontrado.")
        conn.execute("DELETE FROM etq_grupo_usuario WHERE grupo_id = %s", (grupo_id,))
        for uid in sorted(set(dados.ids)):
            conn.execute(
                "INSERT INTO etq_grupo_usuario (grupo_id, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (grupo_id, uid),
            )
    return {"ok": True}


@router.post("/grupos/{grupo_id}/permissoes")
def definir_permissoes_grupo(grupo_id: int, dados: PermissoesIn, user: dict = Depends(exigir_grupos)) -> dict:
    chaves = _limpar_chaves(dados.chaves)
    with db.connect() as conn:
        if not conn.execute("SELECT id FROM etq_grupo WHERE id = %s", (grupo_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Grupo não encontrado.")
        conn.execute("DELETE FROM etq_permissao WHERE grupo_id = %s", (grupo_id,))
        for chave in chaves:
            conn.execute(
                "INSERT INTO etq_permissao (grupo_id, chave) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (grupo_id, chave),
            )
    return {"ok": True, "chaves": chaves}


@router.get("/usuarios")
def listar_usuarios(user: dict = Depends(exigir_grupos)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT id, username, display_name, role, active
            FROM app_user
            ORDER BY lower(display_name), lower(username)
            """
        ).fetchall()
    return {
        "usuarios": [
            {"id": r[0], "login": r[1], "nome": r[2], "papel": r[3], "ativo": bool(r[4])}
            for r in rows
        ]
    }


@router.get("/usuarios/{usuario_id}/permissoes")
def permissoes_usuario(usuario_id: int, user: dict = Depends(exigir_grupos)) -> dict:
    with db.connect() as conn:
        chaves = [
            r[0]
            for r in conn.execute(
                "SELECT chave FROM etq_permissao WHERE user_id = %s", (usuario_id,)
            ).fetchall()
        ]
        grupos = [
            r[0]
            for r in conn.execute(
                "SELECT grupo_id FROM etq_grupo_usuario WHERE user_id = %s", (usuario_id,)
            ).fetchall()
        ]
    return {"chaves": sorted(chaves), "grupos": grupos}


@router.post("/usuarios/{usuario_id}/permissoes")
def definir_permissoes_usuario(usuario_id: int, dados: PermissoesIn, user: dict = Depends(exigir_grupos)) -> dict:
    chaves = _limpar_chaves(dados.chaves)
    with db.connect() as conn:
        if not conn.execute("SELECT id FROM app_user WHERE id = %s", (usuario_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Usuário não encontrado.")
        conn.execute("DELETE FROM etq_permissao WHERE user_id = %s", (usuario_id,))
        for chave in chaves:
            conn.execute(
                "INSERT INTO etq_permissao (user_id, chave) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (usuario_id, chave),
            )
    return {"ok": True, "chaves": chaves}
