"""Impressão de etiquetas: rede (TCP 9100) e USB (agente local)."""

from __future__ import annotations

import base64
import socket

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from . import auth, db, fontes, gerador

router = APIRouter(prefix="/etiquetas/api", tags=["impressao"])

exigir_imprimir = auth.exigir("etiquetas.imprimir")
exigir_ver = auth.exigir("etiquetas.ver")


class ImprimirIn(BaseModel):
    modelo_id: int
    impressora_id: int
    quantidade: int = 1
    linguagem: str = ""
    rotacao: int = 0
    valores: dict = {}
    fonte_id: int | None = None
    limite: int = 100


def _carregar_modelo(conn, modelo_id: int):
    row = conn.execute(
        "SELECT largura_mm, altura_mm, dpi, artefato_zpl, artefato_epl, fidelidade FROM etq_modelo WHERE id = %s",
        (modelo_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Etiqueta não encontrada.")
    campos_rows = conn.execute(
        "SELECT tipo, x_mm, y_mm, largura_mm, altura_mm, fonte, tamanho, rotacao, "
        "alinhamento, conteudo, tag, subtipo FROM etq_campo WHERE modelo_id = %s ORDER BY ordem, id",
        (modelo_id,),
    ).fetchall()
    modelo = {"largura_mm": float(row[0]), "altura_mm": float(row[1]), "dpi": row[2]}
    campos = [
        {"tipo": c[0], "x_mm": c[1], "y_mm": c[2], "largura_mm": c[3], "altura_mm": c[4],
         "fonte": c[5], "tamanho": c[6], "rotacao": c[7], "alinhamento": c[8],
         "conteudo": c[9], "tag": c[10], "subtipo": c[11]}
        for c in campos_rows
    ]
    return modelo, campos, row[3], row[4], bool(row[5])


def _carregar_impressora(conn, impressora_id: int):
    row = conn.execute(
        "SELECT nome, marca, linguagem, conexao, endereco, porta, nome_local, gap_mm, margem_mm "
        "FROM etq_impressora WHERE id = %s",
        (impressora_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Impressora não encontrada.")
    return {
        "nome": row[0], "marca": row[1], "linguagem": row[2], "conexao": row[3],
        "endereco": row[4], "porta": row[5], "nome_local": row[6],
        "gap_mm": float(row[7]), "margem_mm": float(row[8]),
    }


def _enviar_rede(endereco: str, porta: int, dados: bytes) -> None:
    with socket.create_connection((endereco, int(porta)), timeout=5) as sock:
        sock.sendall(dados)


def _payload_bytes(payload: str) -> bytes:
    # latin-1 preserva os bytes 0-255 usados nos gráficos (QR via GW).
    return payload.encode("latin-1", "replace")


def _dados_para_base64(dados: str) -> str:
    """O payload é guardado como 'b64:<base64>' porque o QR traz bytes NUL."""
    if dados.startswith("b64:"):
        return dados[4:]
    return base64.b64encode(_payload_bytes(dados)).decode("ascii")


@router.post("/imprimir")
def imprimir(dados: ImprimirIn, user: dict = Depends(exigir_imprimir)) -> dict:
    if dados.quantidade < 1 or dados.quantidade > 1000:
        raise HTTPException(status_code=400, detail="Quantidade deve ser entre 1 e 1000.")
    with db.connect() as conn:
        modelo, campos, artefato_zpl, artefato_epl, fidelidade = _carregar_modelo(conn, dados.modelo_id)
        impressora = _carregar_impressora(conn, dados.impressora_id)
    modelo["gap_mm"] = impressora["gap_mm"]

    linguagem = dados.linguagem or impressora["linguagem"]
    if linguagem not in ("zpl", "epl"):
        raise HTTPException(status_code=400, detail="Linguagem inválida.")

    registros: list[dict] = [{}]
    if dados.fonte_id:
        with db.connect() as conn:
            fonte = conn.execute("SELECT tipo, config FROM etq_fonte WHERE id = %s", (dados.fonte_id,)).fetchone()
        if not fonte:
            raise HTTPException(status_code=404, detail="Fonte de dados não encontrada.")
        _, registros = fontes.resolver(fonte[0], fonte[1], dados.limite)
        if not registros:
            raise HTTPException(status_code=400, detail="A fonte não retornou registros.")
    elif dados.valores:
        registros = [{str(k): "" if v is None else str(v) for k, v in dados.valores.items()}]

    artefato = artefato_epl if linguagem == "epl" else artefato_zpl
    margem = impressora["margem_mm"]
    blocos: list[bytes] = []
    for reg in registros:
        if fidelidade and artefato:
            # Código importado como veio (fidelidade total, ex.: etiqueta do BarTender).
            codigo = gerador.decodificar_artefato(artefato)
        elif campos:
            resolvidos = gerador.aplicar_valores(campos, reg)
            codigo = gerador.para_codigo(modelo, resolvidos, linguagem)
        elif artefato:
            codigo = gerador.decodificar_artefato(artefato)
        else:
            raise HTTPException(status_code=400, detail="A etiqueta não tem campos nem código para imprimir.")
        codigo = gerador.aplicar_margem(codigo, linguagem, margem, modelo["dpi"])
        if linguagem == "epl" and int(dados.rotacao or 0) in (90, 180, 270):
            codigo = gerador.rotacionar_epl(codigo, dados.rotacao)
        codigo = gerador.uma_etiqueta(codigo, linguagem)
        base = _payload_bytes(codigo)
        blocos.append((base + b"\n") * dados.quantidade)
    payload_bytes = b"".join(blocos)
    total = dados.quantidade * len(registros)

    if impressora["conexao"] == "rede":
        try:
            _enviar_rede(impressora["endereco"], impressora["porta"], payload_bytes)
            status, mensagem = "ok", f"Enviado para {impressora['endereco']}:{impressora['porta']}."
        except OSError as exc:
            status, mensagem = "erro", f"Falha ao enviar: {exc.__class__.__name__}."
    else:
        status, mensagem = "pendente", f"Aguardando o agente local ({impressora['nome_local']})."

    guardado = "b64:" + base64.b64encode(payload_bytes).decode("ascii")
    with db.connect() as conn:
        row = conn.execute(
            """
            INSERT INTO etq_impressao
                (modelo_id, impressora_id, usuario, quantidade, dados, status, mensagem)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id
            """,
            (dados.modelo_id, dados.impressora_id, user.get("username", ""), total, guardado, status, mensagem),
        ).fetchone()
    return {"id": row[0], "status": status, "mensagem": mensagem, "total": total}


@router.get("/impressoes")
def historico(user: dict = Depends(exigir_ver)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT i.id, i.modelo_id, m.nome, i.impressora_id, p.nome, i.usuario,
                   i.quantidade, i.status, i.mensagem, i.created_at
            FROM etq_impressao i
            LEFT JOIN etq_modelo m ON m.id = i.modelo_id
            LEFT JOIN etq_impressora p ON p.id = i.impressora_id
            ORDER BY i.id DESC LIMIT 100
            """
        ).fetchall()
    return {"impressoes": [
        {"id": r[0], "modelo_id": r[1], "modelo": r[2], "impressora_id": r[3], "impressora": r[4],
         "usuario": r[5], "quantidade": r[6], "status": r[7], "mensagem": r[8], "criado_em": r[9].isoformat()}
        for r in rows
    ]}


# ------------------------------ Agente local ------------------------------


def _token_agente() -> str:
    import os

    return os.environ.get("ETQ_AGENT_TOKEN", "").strip()


def exigir_agente(request: Request) -> dict:
    token = _token_agente()
    if token and request.headers.get("x-agente-token", "") == token:
        return {"username": "agente", "name": "Agente local", "role": "agente"}
    user = auth.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    if not auth.tem_permissao(user, "etiquetas.imprimir"):
        raise HTTPException(status_code=403, detail="Sem permissão.")
    return user


@router.get("/agente/impressao")
def agente_impressao(user: dict = Depends(exigir_agente)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT i.id, p.nome, p.nome_local, p.linguagem, i.quantidade, i.dados
            FROM etq_impressao i JOIN etq_impressora p ON p.id = i.impressora_id
            WHERE i.status = 'pendente'
            ORDER BY i.id
            """
        ).fetchall()
    return {"trabalhos": [
        {"id": r[0], "impressora": r[1], "nome_local": r[2], "linguagem": r[3],
         "quantidade": r[4], "payload_base64": _dados_para_base64(r[5] or "")}
        for r in rows
    ]}


class ResultadoImpressaoIn(BaseModel):
    status: str = "ok"
    mensagem: str = ""


@router.post("/agente/impressao/{job_id}")
def agente_impressao_resultado(job_id: int, dados: ResultadoImpressaoIn, user: dict = Depends(exigir_agente)) -> dict:
    if dados.status not in ("ok", "erro"):
        raise HTTPException(status_code=400, detail="Status inválido.")
    with db.connect() as conn:
        removidos = conn.execute(
            "UPDATE etq_impressao SET status = %s, mensagem = %s WHERE id = %s",
            (dados.status, dados.mensagem, job_id),
        ).rowcount
    if not removidos:
        raise HTTPException(status_code=404, detail="Trabalho não encontrado.")
    return {"ok": True}
