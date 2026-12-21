"""Painel inicial do módulo Etiquetas (contadores e itens recentes)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from . import auth, db

router = APIRouter(prefix="/etiquetas/api", tags=["painel"])

exigir_ver = auth.exigir("etiquetas.ver")


@router.get("/painel")
def painel(user: dict = Depends(exigir_ver)) -> dict:
    with db.connect() as conn:
        etiquetas = conn.execute("SELECT count(*) FROM etq_modelo").fetchone()[0]
        impressoras = conn.execute("SELECT count(*) FROM etq_impressora WHERE ativo").fetchone()[0]
        fontes = conn.execute("SELECT count(*) FROM etq_fonte").fetchone()[0]
        impressoes = conn.execute("SELECT count(*) FROM etq_impressao").fetchone()[0]
        hoje = conn.execute(
            "SELECT count(*) FROM etq_impressao WHERE created_at >= date_trunc('day', now())"
        ).fetchone()[0]
        pendentes = conn.execute(
            "SELECT count(*) FROM etq_conversao WHERE status IN ('pendente', 'processando')"
        ).fetchone()[0]
        recentes = conn.execute(
            """
            SELECT id, nome, largura_mm, altura_mm, dpi, origem
            FROM etq_modelo ORDER BY id DESC LIMIT 6
            """
        ).fetchall()
        ultimas = conn.execute(
            """
            SELECT i.id, m.nome, p.nome, i.quantidade, i.status, i.created_at
            FROM etq_impressao i
            LEFT JOIN etq_modelo m ON m.id = i.modelo_id
            LEFT JOIN etq_impressora p ON p.id = i.impressora_id
            ORDER BY i.id DESC LIMIT 5
            """
        ).fetchall()
    return {
        "contadores": {
            "etiquetas": etiquetas,
            "impressoras": impressoras,
            "fontes": fontes,
            "impressoes": impressoes,
            "impressoes_hoje": hoje,
            "conversoes_pendentes": pendentes,
        },
        "recentes": [
            {"id": r[0], "nome": r[1], "largura_mm": float(r[2]), "altura_mm": float(r[3]),
             "dpi": r[4], "origem": r[5]}
            for r in recentes
        ],
        "ultimas_impressoes": [
            {"id": r[0], "etiqueta": r[1], "impressora": r[2], "quantidade": r[3],
             "status": r[4], "criado_em": r[5].isoformat()}
            for r in ultimas
        ],
    }
