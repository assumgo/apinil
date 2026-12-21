"""Modelos de etiqueta (campos, salvar e gerar ZPL/EPL)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import auth, db, gerador

router = APIRouter(prefix="/etiquetas/api", tags=["modelos"])

exigir_ver = auth.exigir("etiquetas.ver")
exigir_editar = auth.exigir("etiquetas.criar")

TIPOS_CAMPO = ("texto", "barcode", "qr", "linha", "retangulo", "imagem")
DPIS = (203, 300, 600)
LINGUAGENS = ("zpl", "epl")


class CampoIn(BaseModel):
    tipo: str = "texto"
    x_mm: float = 0
    y_mm: float = 0
    largura_mm: float = 0
    altura_mm: float = 0
    fonte: str = "A"
    tamanho: int = 30
    rotacao: int = 0
    alinhamento: str = "left"
    conteudo: str = ""
    tag: str = ""
    subtipo: str = ""


class ModeloIn(BaseModel):
    nome: str
    descricao: str = ""
    largura_mm: float = 100
    altura_mm: float = 50
    dpi: int = 203
    campos: list[CampoIn] = []


class GerarIn(BaseModel):
    largura_mm: float = 100
    altura_mm: float = 50
    dpi: int = 203
    linguagem: str = "zpl"
    campos: list[CampoIn] = []


def _validar(dados: ModeloIn) -> None:
    if not dados.nome.strip():
        raise HTTPException(status_code=400, detail="Informe o nome da etiqueta.")
    if dados.dpi not in DPIS:
        raise HTTPException(status_code=400, detail="DPI inválido.")
    if dados.largura_mm <= 0 or dados.altura_mm <= 0:
        raise HTTPException(status_code=400, detail="Informe largura e altura em mm.")
    for campo in dados.campos:
        if campo.tipo not in TIPOS_CAMPO:
            raise HTTPException(status_code=400, detail=f"Tipo de campo inválido: {campo.tipo}.")


def _campo_dict(c: CampoIn) -> dict:
    return {
        "tipo": c.tipo, "x_mm": c.x_mm, "y_mm": c.y_mm,
        "largura_mm": c.largura_mm, "altura_mm": c.altura_mm,
        "fonte": c.fonte, "tamanho": c.tamanho, "rotacao": c.rotacao,
        "alinhamento": c.alinhamento, "conteudo": c.conteudo, "tag": c.tag, "subtipo": c.subtipo,
    }


def _modelo_para_dict(row, campos) -> dict:
    return {
        "id": row[0], "nome": row[1], "descricao": row[2],
        "largura_mm": float(row[3]), "altura_mm": float(row[4]), "dpi": row[5],
        "origem": row[6],
        "campos": [
            {
                "id": c[0], "tipo": c[1], "x_mm": float(c[2]), "y_mm": float(c[3]),
                "largura_mm": float(c[4]), "altura_mm": float(c[5]), "fonte": c[6],
                "tamanho": c[7], "rotacao": c[8], "alinhamento": c[9],
                "conteudo": c[10], "tag": c[11], "subtipo": c[12],
            }
            for c in campos
        ],
    }


CAMPOS_SQL = (
    "SELECT id, tipo, x_mm, y_mm, largura_mm, altura_mm, fonte, tamanho, rotacao, "
    "alinhamento, conteudo, tag, subtipo FROM etq_campo WHERE modelo_id = %s ORDER BY ordem, id"
)


@router.get("/modelos")
def listar_modelos(user: dict = Depends(exigir_ver)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, nome, descricao, largura_mm, altura_mm, dpi, origem FROM etq_modelo ORDER BY lower(nome)"
        ).fetchall()
    return {
        "modelos": [
            {"id": r[0], "nome": r[1], "descricao": r[2], "largura_mm": float(r[3]),
             "altura_mm": float(r[4]), "dpi": r[5], "origem": r[6]}
            for r in rows
        ]
    }


@router.get("/modelos/{item_id}")
def detalhe_modelo(item_id: int, user: dict = Depends(exigir_ver)) -> dict:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, nome, descricao, largura_mm, altura_mm, dpi, origem FROM etq_modelo WHERE id = %s",
            (item_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Etiqueta não encontrada.")
        campos = conn.execute(CAMPOS_SQL, (item_id,)).fetchall()
    return _modelo_para_dict(row, campos)


def _gravar_campos(conn, modelo_id: int, campos: list[CampoIn]) -> None:
    conn.execute("DELETE FROM etq_campo WHERE modelo_id = %s", (modelo_id,))
    for ordem, c in enumerate(campos):
        conn.execute(
            """
            INSERT INTO etq_campo
                (modelo_id, ordem, tipo, x_mm, y_mm, largura_mm, altura_mm, fonte, tamanho,
                 rotacao, alinhamento, conteudo, tag, subtipo)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (modelo_id, ordem, c.tipo, c.x_mm, c.y_mm, c.largura_mm, c.altura_mm, c.fonte,
             c.tamanho, c.rotacao, c.alinhamento, c.conteudo, c.tag, c.subtipo),
        )


@router.post("/modelos")
def criar_modelo(dados: ModeloIn, user: dict = Depends(exigir_editar)) -> dict:
    _validar(dados)
    with db.connect() as conn:
        row = conn.execute(
            """
            INSERT INTO etq_modelo (nome, descricao, largura_mm, altura_mm, dpi, origem, criado_por)
            VALUES (%s, %s, %s, %s, %s, 'manual', %s) RETURNING id
            """,
            (dados.nome.strip(), dados.descricao.strip(), dados.largura_mm, dados.altura_mm,
             dados.dpi, user.get("username", "")),
        ).fetchone()
        _gravar_campos(conn, row[0], dados.campos)
    return {"id": row[0]}


@router.put("/modelos/{item_id}")
def atualizar_modelo(item_id: int, dados: ModeloIn, user: dict = Depends(exigir_editar)) -> dict:
    _validar(dados)
    with db.connect() as conn:
        if not conn.execute("SELECT id FROM etq_modelo WHERE id = %s", (item_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Etiqueta não encontrada.")
        conn.execute(
            """
            UPDATE etq_modelo SET nome = %s, descricao = %s, largura_mm = %s, altura_mm = %s,
                dpi = %s, updated_at = now() WHERE id = %s
            """,
            (dados.nome.strip(), dados.descricao.strip(), dados.largura_mm, dados.altura_mm, dados.dpi, item_id),
        )
        _gravar_campos(conn, item_id, dados.campos)
    return {"ok": True}


@router.delete("/modelos/{item_id}")
def excluir_modelo(item_id: int, user: dict = Depends(exigir_editar)) -> dict:
    with db.connect() as conn:
        removidos = conn.execute("DELETE FROM etq_modelo WHERE id = %s", (item_id,)).rowcount
    if not removidos:
        raise HTTPException(status_code=404, detail="Etiqueta não encontrada.")
    return {"ok": True}


def _gerar(payload: GerarIn) -> dict:
    if payload.linguagem not in LINGUAGENS:
        raise HTTPException(status_code=400, detail="Linguagem inválida.")
    modelo = {"largura_mm": payload.largura_mm, "altura_mm": payload.altura_mm, "dpi": payload.dpi}
    campos = [_campo_dict(c) for c in payload.campos]
    if payload.linguagem == "epl":
        codigo = gerador.para_epl(modelo, campos)
    else:
        codigo = gerador.para_zpl(modelo, campos)
    return {"linguagem": payload.linguagem, "codigo": codigo}


@router.post("/modelos/gerar")
def gerar_ad_hoc(payload: GerarIn, user: dict = Depends(exigir_ver)) -> dict:
    return _gerar(payload)


@router.post("/modelos/{item_id}/gerar")
def gerar_do_modelo(item_id: int, linguagem: str = "zpl", user: dict = Depends(exigir_ver)) -> dict:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT largura_mm, altura_mm, dpi FROM etq_modelo WHERE id = %s", (item_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Etiqueta não encontrada.")
        campos = conn.execute(CAMPOS_SQL, (item_id,)).fetchall()
    modelo = {"largura_mm": float(row[0]), "altura_mm": float(row[1]), "dpi": row[2]}
    lista = [
        {"tipo": c[1], "x_mm": c[2], "y_mm": c[3], "largura_mm": c[4], "altura_mm": c[5],
         "fonte": c[6], "tamanho": c[7], "rotacao": c[8], "alinhamento": c[9],
         "conteudo": c[10], "tag": c[11], "subtipo": c[12]}
        for c in campos
    ]
    codigo = gerador.para_epl(modelo, lista) if linguagem == "epl" else gerador.para_zpl(modelo, lista)
    return {"linguagem": linguagem, "codigo": codigo}
