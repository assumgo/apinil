"""Cadastros: impressoras (Zebra/Elgin) e fontes de dados."""

from __future__ import annotations

import socket

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import auth, db

router = APIRouter(prefix="/etiquetas/api", tags=["cadastros"])

exigir_impressoras = auth.exigir("etiquetas.impressoras")
exigir_fontes = auth.exigir("etiquetas.fontes")

MARCAS = ("zebra", "elgin")
LINGUAGENS = ("zpl", "epl")
CONEXOES = ("rede", "usb")
DPIS = (203, 300, 600)
TIPOS_FONTE = ("manual", "csv", "consulta", "http")


class ImpressoraIn(BaseModel):
    nome: str
    marca: str = "zebra"
    modelo: str = ""
    linguagem: str = "zpl"
    conexao: str = "rede"
    endereco: str = ""
    porta: int = 9100
    nome_local: str = ""
    dpi: int = 203
    largura_mm: float = 100
    altura_mm: float = 50
    gap_mm: float = 3
    margem_mm: float = 0
    ativo: bool = True


class FonteIn(BaseModel):
    nome: str
    tipo: str = "manual"
    config: str = ""


def _validar_impressora(dados: ImpressoraIn) -> None:
    if not dados.nome.strip():
        raise HTTPException(status_code=400, detail="Informe o nome da impressora.")
    if dados.marca not in MARCAS:
        raise HTTPException(status_code=400, detail="Marca inválida.")
    if dados.linguagem not in LINGUAGENS:
        raise HTTPException(status_code=400, detail="Linguagem inválida.")
    if dados.conexao not in CONEXOES:
        raise HTTPException(status_code=400, detail="Conexão inválida.")
    if dados.dpi not in DPIS:
        raise HTTPException(status_code=400, detail="DPI inválido.")
    if dados.conexao == "rede" and not dados.endereco.strip():
        raise HTTPException(status_code=400, detail="Informe o IP da impressora de rede.")
    if dados.conexao == "usb" and not dados.nome_local.strip():
        raise HTTPException(status_code=400, detail="Informe o nome local da impressora USB.")


# --------------------------- Impressoras ---------------------------


@router.get("/impressoras")
def listar_impressoras(user: dict = Depends(exigir_impressoras)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT id, nome, marca, modelo, linguagem, conexao, endereco, porta,
                   nome_local, dpi, largura_mm, altura_mm, gap_mm, margem_mm, ativo
            FROM etq_impressora ORDER BY lower(nome)
            """
        ).fetchall()
    return {"impressoras": [_impressora_para_dict(r) for r in rows]}


def _impressora_para_dict(r) -> dict:
    return {
        "id": r[0], "nome": r[1], "marca": r[2], "modelo": r[3], "linguagem": r[4],
        "conexao": r[5], "endereco": r[6], "porta": r[7], "nome_local": r[8],
        "dpi": r[9], "largura_mm": float(r[10]), "altura_mm": float(r[11]),
        "gap_mm": float(r[12]), "margem_mm": float(r[13]), "ativo": bool(r[14]),
    }


@router.post("/impressoras")
def criar_impressora(dados: ImpressoraIn, user: dict = Depends(exigir_impressoras)) -> dict:
    _validar_impressora(dados)
    with db.connect() as conn:
        row = conn.execute(
            """
            INSERT INTO etq_impressora
                (nome, marca, modelo, linguagem, conexao, endereco, porta, nome_local, dpi, largura_mm, altura_mm, gap_mm, margem_mm, ativo)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (dados.nome.strip(), dados.marca, dados.modelo.strip(), dados.linguagem, dados.conexao,
             dados.endereco.strip(), dados.porta, dados.nome_local.strip(), dados.dpi,
             dados.largura_mm, dados.altura_mm, dados.gap_mm, dados.margem_mm, dados.ativo),
        ).fetchone()
    return {"id": row[0]}


@router.put("/impressoras/{item_id}")
def atualizar_impressora(item_id: int, dados: ImpressoraIn, user: dict = Depends(exigir_impressoras)) -> dict:
    _validar_impressora(dados)
    with db.connect() as conn:
        if not conn.execute("SELECT id FROM etq_impressora WHERE id = %s", (item_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Impressora não encontrada.")
        conn.execute(
            """
            UPDATE etq_impressora
            SET nome = %s, marca = %s, modelo = %s, linguagem = %s, conexao = %s,
                endereco = %s, porta = %s, nome_local = %s, dpi = %s,
                largura_mm = %s, altura_mm = %s, gap_mm = %s, margem_mm = %s, ativo = %s,
                updated_at = now()
            WHERE id = %s
            """,
            (dados.nome.strip(), dados.marca, dados.modelo.strip(), dados.linguagem, dados.conexao,
             dados.endereco.strip(), dados.porta, dados.nome_local.strip(), dados.dpi,
             dados.largura_mm, dados.altura_mm, dados.gap_mm, dados.margem_mm, dados.ativo, item_id),
        )
    return {"ok": True}


@router.delete("/impressoras/{item_id}")
def excluir_impressora(item_id: int, user: dict = Depends(exigir_impressoras)) -> dict:
    with db.connect() as conn:
        removidos = conn.execute("DELETE FROM etq_impressora WHERE id = %s", (item_id,)).rowcount
    if not removidos:
        raise HTTPException(status_code=404, detail="Impressora não encontrada.")
    return {"ok": True}


@router.post("/impressoras/{item_id}/teste")
def testar_impressora(item_id: int, user: dict = Depends(exigir_impressoras)) -> dict:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT conexao, endereco, porta, nome_local FROM etq_impressora WHERE id = %s", (item_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Impressora não encontrada.")
    conexao, endereco, porta, nome_local = row
    if conexao == "usb":
        return {"ok": True, "mensagem": f"USB ({nome_local}): a impressão usa o agente local no PC."}
    try:
        with socket.create_connection((endereco, porta), timeout=3):
            pass
        return {"ok": True, "mensagem": f"Conexão com {endereco}:{porta} bem-sucedida."}
    except OSError as exc:
        return {"ok": False, "mensagem": f"Não foi possível conectar em {endereco}:{porta} ({exc.__class__.__name__})."}


# --------------------------- Fontes de dados ---------------------------


@router.get("/fontes")
def listar_fontes(user: dict = Depends(exigir_fontes)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, nome, tipo, config FROM etq_fonte ORDER BY lower(nome)"
        ).fetchall()
    return {"fontes": [{"id": r[0], "nome": r[1], "tipo": r[2], "config": r[3]} for r in rows]}


def _validar_fonte(dados: FonteIn) -> None:
    if not dados.nome.strip():
        raise HTTPException(status_code=400, detail="Informe o nome da fonte.")
    if dados.tipo not in TIPOS_FONTE:
        raise HTTPException(status_code=400, detail="Tipo de fonte inválido.")


@router.post("/fontes")
def criar_fonte(dados: FonteIn, user: dict = Depends(exigir_fontes)) -> dict:
    _validar_fonte(dados)
    with db.connect() as conn:
        row = conn.execute(
            "INSERT INTO etq_fonte (nome, tipo, config) VALUES (%s, %s, %s) RETURNING id",
            (dados.nome.strip(), dados.tipo, dados.config),
        ).fetchone()
    return {"id": row[0]}


@router.put("/fontes/{item_id}")
def atualizar_fonte(item_id: int, dados: FonteIn, user: dict = Depends(exigir_fontes)) -> dict:
    _validar_fonte(dados)
    with db.connect() as conn:
        if not conn.execute("SELECT id FROM etq_fonte WHERE id = %s", (item_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Fonte não encontrada.")
        conn.execute(
            "UPDATE etq_fonte SET nome = %s, tipo = %s, config = %s, updated_at = now() WHERE id = %s",
            (dados.nome.strip(), dados.tipo, dados.config, item_id),
        )
    return {"ok": True}


@router.delete("/fontes/{item_id}")
def excluir_fonte(item_id: int, user: dict = Depends(exigir_fontes)) -> dict:
    with db.connect() as conn:
        removidos = conn.execute("DELETE FROM etq_fonte WHERE id = %s", (item_id,)).rowcount
    if not removidos:
        raise HTTPException(status_code=404, detail="Fonte não encontrada.")
    return {"ok": True}
