"""Importação de etiquetas: ZPL/EPL (texto ou arquivo) e .btw/.lbl (via agente BarTender)."""

from __future__ import annotations

import base64
import os

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from . import auth, db, gerador

router = APIRouter(prefix="/etiquetas/api", tags=["importar"])

exigir_importar = auth.exigir("etiquetas.importar")
exigir_ver = auth.exigir("etiquetas.ver")

MM = 25.4
TEXTO_EXT = (".zpl", ".prn", ".txt", ".epl")


def _mm(dots, dpi=203) -> float:
    try:
        return round(float(dots) / int(dpi or 203) * MM, 2)
    except (TypeError, ValueError):
        return 0.0


def _num(valor, padrao=0.0) -> float:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return padrao


def _campo(tipo, x=0.0, y=0.0, conteudo="", **extra) -> dict:
    base = {
        "tipo": tipo, "x_mm": round(_num(x), 2), "y_mm": round(_num(y), 2),
        "largura_mm": 0.0, "altura_mm": 0.0, "fonte": "A", "tamanho": 30,
        "rotacao": 0, "alinhamento": "left", "conteudo": conteudo, "tag": "", "subtipo": "",
    }
    base.update(extra)
    return base


def _parte_com_aspas(resto: str) -> tuple[list[str], str]:
    if '"' in resto:
        antes, _, depois = resto.partition('"')
        return antes.rstrip(",").split(","), depois.rsplit('"', 1)[0]
    return resto.split(","), ""


def parse_zpl(texto: str, dpi: int = 203) -> dict:
    limpo = (texto or "").replace("\r", "").replace("\n", "")
    partes = [p for p in limpo.split("^") if p.strip()]
    largura, altura = 100.0, 50.0
    x = y = 0.0
    campos: list[dict] = []
    pendente: dict | None = None
    for p in partes:
        up = p.upper()
        if up.startswith("PW"):
            largura = _mm(_num(p[2:], 799), dpi) or 100.0
        elif up.startswith("LL"):
            altura = _mm(_num(p[2:], 400), dpi) or 50.0
        elif up.startswith("FO"):
            par = p[2:].split(",")
            x = _mm(_num(par[0] if len(par) > 0 else 0), dpi)
            y = _mm(_num(par[1] if len(par) > 1 else 0), dpi)
        elif up.startswith("A0") or up.startswith("AA"):
            par = p[3:].split(",")
            alt_pts = int(_num(par[0] if par else 30, 30))
            rot = {"N": 0, "R": 90, "I": 180, "B": 270}.get(up[2:3], 0)
            pendente = {"tipo": "texto", "tamanho": max(6, alt_pts), "rotacao": rot}
        elif up.startswith("BC") or up.startswith("BE") or up.startswith("B3"):
            par = p[2:].split(",")
            if up.startswith("B3"):
                alt = _num(par[2] if len(par) > 2 else 80, 80)
                sub = "code39"
            else:
                alt = _num(par[1] if len(par) > 1 else 80, 80)
                sub = "ean13" if up.startswith("BE") else "code128"
            pendente = {"tipo": "barcode", "subtipo": sub, "altura_mm": _mm(alt, dpi),
                        "largura_mm": 45.0, "tamanho": int(alt)}
        elif up.startswith("BQ"):
            par = p[2:].split(",")
            mag = int(_num(par[2] if len(par) > 2 else 4, 4))
            pendente = {"tipo": "qr", "tamanho": max(1, mag), "largura_mm": 20.0, "altura_mm": 20.0}
        elif up.startswith("GB"):
            par = p[2:].split(",")
            w = _mm(_num(par[0] if len(par) > 0 else 10, 10), dpi)
            h = _mm(_num(par[1] if len(par) > 1 else 10, 10), dpi)
            t = max(1, int(_num(par[2] if len(par) > 2 else 2, 2)))
            tipo = "linha" if h <= 0.6 else "retangulo"
            campos.append(_campo(tipo, x, y, largura_mm=w, altura_mm=h, tamanho=t))
        elif up.startswith("FD") and pendente is not None:
            conteudo = p[2:]
            if conteudo.upper().startswith("QA,"):
                conteudo = conteudo[3:]
            pendente["conteudo"] = conteudo
            campos.append(_campo(x=x, y=y, **pendente))
            pendente = None
    return {"largura_mm": largura, "altura_mm": altura, "dpi": dpi, "campos": campos}


def parse_epl(texto: str, dpi: int = 203) -> dict:
    largura, altura = 100.0, 50.0
    campos: list[dict] = []
    for linha in (texto or "").replace("\r", "").split("\n"):
        linha = linha.strip()
        if not linha:
            continue
        cmd = linha[0].upper()
        resto = linha[1:]
        if cmd == "Q":
            altura = _mm(_num(resto.split(",")[0], 400), dpi) or 50.0
        elif cmd == "q":
            largura = _mm(_num(resto.split(",")[0], 799), dpi) or 100.0
        elif cmd == "A":
            par, txt = _parte_com_aspas(resto)
            x, y, rot = _num(par[0] if len(par) > 0 else 0), _num(par[1] if len(par) > 1 else 0), int(_num(par[2] if len(par) > 2 else 0))
            alt = int(_num(par[5] if len(par) > 5 else 30, 30))
            campos.append(_campo("texto", _mm(x, dpi), _mm(y, dpi), txt, tamanho=max(6, alt), rotacao=rot))
        elif cmd == "B":
            par, txt = _parte_com_aspas(resto)
            x, y = _num(par[0] if len(par) > 0 else 0), _num(par[1] if len(par) > 1 else 0)
            cod = str(par[3] if len(par) > 3 else "1").upper()
            alt = _num(par[6] if len(par) > 6 else 80, 80)
            sub = "ean13" if cod.startswith("E") else ("code39" if cod == "3" else "code128")
            campos.append(_campo("barcode", _mm(x, dpi), _mm(y, dpi), txt, subtipo=sub,
                                 altura_mm=_mm(alt, dpi), largura_mm=45.0, tamanho=int(alt)))
        elif cmd == "b":
            par, txt = _parte_com_aspas(resto)
            x, y = _num(par[0] if len(par) > 0 else 0), _num(par[1] if len(par) > 1 else 0)
            mag = 4
            for item in par:
                if item.strip().lower().startswith("m"):
                    mag = max(1, int(_num(item.strip()[1:], 4)))
            campos.append(_campo("qr", _mm(x, dpi), _mm(y, dpi), txt, tamanho=mag,
                                 largura_mm=20.0, altura_mm=20.0))
        elif linha.upper().startswith("LO"):
            par = resto.split(",")
            x, y = _num(par[0] if len(par) > 0 else 0), _num(par[1] if len(par) > 1 else 0)
            w = _mm(_num(par[2] if len(par) > 2 else 10, 10), dpi)
            t = max(1, int(_num(par[3] if len(par) > 3 else 2, 2)))
            campos.append(_campo("linha", _mm(x, dpi), _mm(y, dpi), largura_mm=w, altura_mm=0.5, tamanho=t))
        elif cmd == "X":
            par = resto.split(",")
            x, y = _num(par[0] if len(par) > 0 else 0), _num(par[1] if len(par) > 1 else 0)
            t = max(1, int(_num(par[2] if len(par) > 2 else 2, 2)))
            h = _mm(_num(par[3] if len(par) > 3 else 20, 20), dpi)
            w = _mm(_num(par[4] if len(par) > 4 else 40, 40), dpi)
            campos.append(_campo("retangulo", _mm(x, dpi), _mm(y, dpi), largura_mm=w, altura_mm=h, tamanho=t))
    return {"largura_mm": largura, "altura_mm": altura, "dpi": dpi, "campos": campos}


def _gravar_campos(conn, modelo_id, campos) -> None:
    conn.execute("DELETE FROM etq_campo WHERE modelo_id = %s", (modelo_id,))
    for ordem, c in enumerate(campos):
        conn.execute(
            """
            INSERT INTO etq_campo
                (modelo_id, ordem, tipo, x_mm, y_mm, largura_mm, altura_mm, fonte, tamanho,
                 rotacao, alinhamento, conteudo, tag, subtipo)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (modelo_id, ordem, c.get("tipo", "texto"), c.get("x_mm", 0), c.get("y_mm", 0),
             c.get("largura_mm", 0), c.get("altura_mm", 0), c.get("fonte", "A"), c.get("tamanho", 30),
             c.get("rotacao", 0), c.get("alinhamento", "left"), c.get("conteudo", ""),
             c.get("tag", ""), c.get("subtipo", "")),
        )


def _inserir_modelo(conn, nome, largura, altura, dpi, origem, campos, criado_por, artefato_zpl="", artefato_epl="", arquivo_nome="", btw=None):
    row = conn.execute(
        """
        INSERT INTO etq_modelo
            (nome, descricao, largura_mm, altura_mm, dpi, origem, artefato_zpl, artefato_epl,
             arquivo_nome, btw, fidelidade, criado_por)
        VALUES (%s, '', %s, %s, %s, %s, %s, %s, %s, %s, true, %s) RETURNING id
        """,
        (nome, largura, altura, dpi, origem,
         gerador.codificar_artefato(artefato_zpl) if artefato_zpl else "",
         gerador.codificar_artefato(artefato_epl) if artefato_epl else "",
         arquivo_nome, btw, criado_por),
    ).fetchone()
    modelo_id = row[0]
    _gravar_campos(conn, modelo_id, campos)
    return modelo_id


class ImportarTextoIn(BaseModel):
    nome: str
    linguagem: str = "zpl"
    conteudo: str
    dpi: int = 203


@router.post("/importar/texto")
def importar_texto(dados: ImportarTextoIn, user: dict = Depends(exigir_importar)) -> dict:
    if not dados.conteudo.strip():
        raise HTTPException(status_code=400, detail="Cole o conteúdo ZPL ou EPL.")
    if dados.linguagem not in ("zpl", "epl"):
        raise HTTPException(status_code=400, detail="Linguagem inválida.")
    if dados.linguagem == "epl":
        modelo = parse_epl(dados.conteudo, dados.dpi)
        artefatos = {"artefato_zpl": "", "artefato_epl": dados.conteudo}
    else:
        modelo = parse_zpl(dados.conteudo, dados.dpi)
        artefatos = {"artefato_zpl": dados.conteudo, "artefato_epl": ""}
    with db.connect() as conn:
        modelo_id = _inserir_modelo(
            conn, dados.nome.strip() or "Etiqueta importada",
            modelo["largura_mm"], modelo["altura_mm"], dados.dpi, "importado",
            modelo["campos"], user.get("username", ""), **artefatos,
        )
    return {"id": modelo_id, "campos": len(modelo["campos"])}


@router.post("/importar/arquivo")
async def importar_arquivo(arquivo: UploadFile = File(...), user: dict = Depends(exigir_importar)) -> dict:
    nome_arquivo = arquivo.filename or "arquivo"
    ext = os.path.splitext(nome_arquivo)[1].lower()
    conteudo = await arquivo.read()
    if ext in TEXTO_EXT:
        # latin-1 preserva os bytes 0-255 (o EPL/ZPL do BarTender tem gráficos binários).
        texto = conteudo.decode("latin-1")
        linguagem = "epl" if ext == ".epl" else "zpl"
        texto = gerador.uma_etiqueta(texto, linguagem)
        modelo = parse_epl(texto) if linguagem == "epl" else parse_zpl(texto)
        artefatos = ({"artefato_zpl": "", "artefato_epl": texto} if linguagem == "epl"
                     else {"artefato_zpl": texto, "artefato_epl": ""})
        with db.connect() as conn:
            modelo_id = _inserir_modelo(
                conn, os.path.splitext(nome_arquivo)[0], modelo["largura_mm"], modelo["altura_mm"],
                203, "importado", modelo["campos"], user.get("username", ""), arquivo_nome=nome_arquivo, **artefatos,
            )
        return {"id": modelo_id, "origem": "importado", "campos": len(modelo["campos"]), "conversao": None}
    if ext in (".btw", ".lbl"):
        with db.connect() as conn:
            modelo_id = _inserir_modelo(
                conn, os.path.splitext(nome_arquivo)[0], 100, 50, 203, "importado", [],
                user.get("username", ""), arquivo_nome=nome_arquivo, btw=conteudo,
            )
            conv = conn.execute(
                "INSERT INTO etq_conversao (modelo_id, status) VALUES (%s, 'pendente') RETURNING id",
                (modelo_id,),
            ).fetchone()
        return {"id": modelo_id, "origem": "importado", "campos": 0, "conversao": conv[0]}
    raise HTTPException(status_code=400, detail="Formato não suportado. Use .btw, .lbl, .zpl, .epl, .prn ou .txt.")


@router.get("/importar/conversoes")
def listar_conversoes(user: dict = Depends(exigir_ver)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.modelo_id, m.nome, m.arquivo_nome, c.status, c.mensagem, c.created_at,
                   (m.preview IS NOT NULL) AS tem_preview
            FROM etq_conversao c JOIN etq_modelo m ON m.id = c.modelo_id
            ORDER BY c.id DESC LIMIT 100
            """
        ).fetchall()
    return {"conversoes": [
        {"id": r[0], "modelo_id": r[1], "nome": r[2], "arquivo_nome": r[3], "status": r[4],
         "mensagem": r[5], "criado_em": r[6].isoformat(), "tem_preview": bool(r[7])}
        for r in rows
    ]}


# ------------------------------ Agente local ------------------------------


def _token_agente() -> str:
    return os.environ.get("ETQ_AGENT_TOKEN", "").strip()


def exigir_agente(request: Request) -> dict:
    token = _token_agente()
    if token and request.headers.get("x-agente-token", "") == token:
        return {"username": "agente", "name": "Agente local", "role": "agente"}
    user = auth.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    if not auth.tem_permissao(user, "etiquetas.importar"):
        raise HTTPException(status_code=403, detail="Sem permissão.")
    return user


@router.get("/agente/jobs")
def agente_jobs(user: dict = Depends(exigir_agente)) -> dict:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.modelo_id, m.nome, m.arquivo_nome
            FROM etq_conversao c JOIN etq_modelo m ON m.id = c.modelo_id
            WHERE c.status IN ('pendente', 'processando')
            ORDER BY c.id
            """
        ).fetchall()
    return {"jobs": [
        {"id": r[0], "modelo_id": r[1], "nome": r[2], "arquivo_nome": r[3]} for r in rows
    ]}


@router.get("/agente/jobs/{job_id}/arquivo")
def agente_arquivo(job_id: int, user: dict = Depends(exigir_agente)) -> Response:
    with db.connect() as conn:
        row = conn.execute(
            """
            SELECT m.btw, m.arquivo_nome
            FROM etq_conversao c JOIN etq_modelo m ON m.id = c.modelo_id
            WHERE c.id = %s
            """,
            (job_id,),
        ).fetchone()
    if not row or row[0] is None:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    nome = row[1] or "etiqueta.btw"
    return Response(content=bytes(row[0]), media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"'})


class ResultadoIn(BaseModel):
    status: str = "ok"
    zpl: str = ""
    epl: str = ""
    preview_base64: str = ""
    mensagem: str = ""


@router.post("/agente/jobs/{job_id}")
def agente_resultado(job_id: int, dados: ResultadoIn, user: dict = Depends(exigir_agente)) -> dict:
    if dados.status not in ("ok", "erro", "processando"):
        raise HTTPException(status_code=400, detail="Status inválido.")
    preview = None
    if dados.preview_base64:
        try:
            preview = base64.b64decode(dados.preview_base64.split(",")[-1])
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail="Preview inválido.") from exc
    with db.connect() as conn:
        row = conn.execute("SELECT modelo_id FROM etq_conversao WHERE id = %s", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Conversão não encontrada.")
        modelo_id = row[0]
        conn.execute(
            "UPDATE etq_conversao SET status = %s, mensagem = %s, updated_at = now() WHERE id = %s",
            (dados.status, dados.mensagem, job_id),
        )
        if dados.status == "ok":
            campos = parse_zpl(dados.zpl)["campos"] if dados.zpl.strip() else []
            conn.execute(
                """
                UPDATE etq_modelo SET artefato_zpl = %s, artefato_epl = %s,
                    preview = COALESCE(%s, preview), updated_at = now()
                WHERE id = %s
                """,
                (gerador.codificar_artefato(dados.zpl) if dados.zpl else "",
                 gerador.codificar_artefato(dados.epl) if dados.epl else "",
                 preview, modelo_id),
            )
            if campos:
                _gravar_campos(conn, modelo_id, campos)
    return {"ok": True}


class ImportarAgenteIn(BaseModel):
    nome: str = ""
    linguagem: str = "epl"
    conteudo_base64: str
    arquivo_nome: str = ""


@router.post("/agente/importar")
def agente_importar(dados: ImportarAgenteIn, user: dict = Depends(exigir_agente)) -> dict:
    """Importa (ou atualiza) uma etiqueta convertida pelo agente/coletor.

    Chamado pelo `coletor-btw.ps1` logo depois de capturar o código gerado pelo
    BarTender, com o token do agente — assim a etiqueta já aparece no sistema.
    """
    if dados.linguagem not in ("zpl", "epl"):
        raise HTTPException(status_code=400, detail="Linguagem inválida.")
    try:
        conteudo = base64.b64decode((dados.conteudo_base64 or "").split(",")[-1])
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail="Conteúdo inválido.") from exc
    if not conteudo:
        raise HTTPException(status_code=400, detail="Conteúdo vazio.")

    texto = conteudo.decode("latin-1")
    texto = gerador.uma_etiqueta(texto, dados.linguagem)
    if dados.linguagem == "epl":
        modelo = parse_epl(texto)
        artefato_zpl, artefato_epl = "", texto
    else:
        modelo = parse_zpl(texto)
        artefato_zpl, artefato_epl = texto, ""

    nome = (dados.nome or "").strip() or "Etiqueta importada"
    with db.connect() as conn:
        existente = conn.execute(
            "SELECT id FROM etq_modelo WHERE lower(nome) = lower(%s) AND origem = 'importado' ORDER BY id LIMIT 1",
            (nome,),
        ).fetchone()
        if existente:
            modelo_id = existente[0]
            # COALESCE(NULLIF(...)) preserva o código da outra linguagem (ex.: EPL e ZPL).
            conn.execute(
                """
                UPDATE etq_modelo SET largura_mm = %s, altura_mm = %s, dpi = %s,
                    artefato_zpl = COALESCE(NULLIF(%s, ''), artefato_zpl),
                    artefato_epl = COALESCE(NULLIF(%s, ''), artefato_epl),
                    arquivo_nome = %s, fidelidade = true, updated_at = now()
                WHERE id = %s
                """,
                (modelo["largura_mm"], modelo["altura_mm"], 203,
                 gerador.codificar_artefato(artefato_zpl) if artefato_zpl else "",
                 gerador.codificar_artefato(artefato_epl) if artefato_epl else "",
                 dados.arquivo_nome, modelo_id),
            )
            _gravar_campos(conn, modelo_id, modelo["campos"])
            acao = "atualizada"
        else:
            modelo_id = _inserir_modelo(
                conn, nome, modelo["largura_mm"], modelo["altura_mm"], 203, "importado",
                modelo["campos"], user.get("username", "agente"),
                artefato_zpl=artefato_zpl, artefato_epl=artefato_epl,
                arquivo_nome=dados.arquivo_nome,
            )
            acao = "criada"
    return {"id": modelo_id, "campos": len(modelo["campos"]), "acao": acao}
