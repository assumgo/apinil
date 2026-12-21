"""Resolução de fontes de dados (manual, CSV, consulta ao banco, HTTP/JSON)."""

from __future__ import annotations

import csv
import io
import json
from urllib.parse import urlparse
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import auth, db

router = APIRouter(prefix="/etiquetas/api", tags=["fontes"])

exigir = auth.exigir("etiquetas.fontes")


class FonteValoresIn(BaseModel):
    limite: int = 200


def _config(texto: str) -> dict:
    texto = (texto or "").strip()
    if not texto:
        return {}
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Configuração JSON inválida: {exc.msg}.") from exc
    if not isinstance(dados, dict):
        raise HTTPException(status_code=400, detail="A configuração deve ser um objeto JSON.")
    return dados


def _linhas_texto(linhas) -> list[dict]:
    registros = []
    for linha in linhas:
        if isinstance(linha, dict):
            registros.append({str(k): ("" if v is None else str(v)) for k, v in linha.items()})
    return registros


def _de_manual(cfg: dict, limite: int) -> tuple[list[str], list[dict]]:
    campos = [str(c) for c in (cfg.get("campos") or [])]
    linhas = cfg.get("linhas") or []
    if not isinstance(linhas, list):
        raise HTTPException(status_code=400, detail="'linhas' deve ser uma lista de objetos.")
    registros = _linhas_texto(linhas)[:limite]
    if not campos and registros:
        campos = list(registros[0].keys())
    return campos, registros


def _de_csv(cfg: dict, limite: int) -> tuple[list[str], list[dict]]:
    conteudo = cfg.get("conteudo") or ""
    if not conteudo.strip():
        raise HTTPException(status_code=400, detail="Informe o conteúdo CSV em 'conteudo'.")
    leitor = csv.DictReader(io.StringIO(conteudo.strip()))
    if not leitor.fieldnames:
        raise HTTPException(status_code=400, detail="CSV sem linha de cabeçalho.")
    campos = [str(c) for c in leitor.fieldnames]
    registros = []
    for i, linha in enumerate(leitor):
        if i >= limite:
            break
        registros.append({k: ("" if v is None else str(v)) for k, v in linha.items()})
    return campos, registros


def _de_consulta(cfg: dict, limite: int) -> tuple[list[str], list[dict]]:
    sql = (cfg.get("sql") or "").strip().rstrip(";")
    if not sql:
        raise HTTPException(status_code=400, detail="Informe a consulta SQL em 'sql'.")
    if not sql.lower().startswith("select"):
        raise HTTPException(status_code=400, detail="A consulta deve começar com SELECT (somente leitura).")
    if ";" in sql:
        raise HTTPException(status_code=400, detail="A consulta deve ter um único comando.")
    with db.connect() as conn:
        try:
            cur = conn.execute(sql)
            campos = [d[0] for d in (cur.description or [])]
            rows = cur.fetchmany(limite)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"Erro na consulta: {exc}.") from exc
    registros = [dict(zip(campos, ["" if v is None else str(v) for v in r])) for r in rows]
    return campos, registros


def _de_http(cfg: dict, limite: int) -> tuple[list[str], list[dict]]:
    url = (cfg.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="Informe a URL em 'url'.")
    if urlparse(url).scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="A URL deve ser http(s).")
    try:
        with urlopen(url, timeout=8) as resp:  # noqa: S310
            dados = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Falha ao buscar a URL: {exc}.") from exc
    if isinstance(dados, dict):
        dados = dados.get("dados") or dados.get("data") or dados.get("itens") or [dados]
    if not isinstance(dados, list):
        raise HTTPException(status_code=400, detail="A resposta deve ser uma lista JSON.")
    registros = _linhas_texto(dados)[:limite]
    campos = list(registros[0].keys()) if registros else []
    return campos, registros


RESOLVEDORES = {"manual": _de_manual, "csv": _de_csv, "consulta": _de_consulta, "http": _de_http}


def resolver(tipo: str, config: str, limite: int = 200) -> tuple[list[str], list[dict]]:
    resolvedor = RESOLVEDORES.get(tipo)
    if not resolvedor:
        raise HTTPException(status_code=400, detail="Tipo de fonte inválido.")
    return resolvedor(_config(config), max(1, min(int(limite or 200), 1000)))


@router.post("/fontes/{item_id}/valores")
def valores_fonte(item_id: int, dados: FonteValoresIn, user: dict = Depends(exigir)) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT nome, tipo, config FROM etq_fonte WHERE id = %s", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Fonte não encontrada.")
    nome, tipo, config = row
    campos, registros = resolver(tipo, config, dados.limite)
    return {"fonte": nome, "tipo": tipo, "campos": campos, "registros": registros, "total": len(registros)}
