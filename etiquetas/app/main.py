"""Serviço Etiquetas — API e SPA para criação/impressão de etiquetas."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, auth, db

BASE = "/etiquetas"
LOGIN_URL = "/restrito/login"
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.run_schema()
    yield


app = FastAPI(
    title="Apinil Etiquetas",
    version=__version__,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


def usuario_atual(request: Request) -> dict:
    user = auth.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    return user


def exigir(chave: str):
    def dependencia(request: Request) -> dict:
        user = auth.current_user(request)
        if not user:
            raise HTTPException(status_code=401, detail="Não autenticado.")
        if not auth.tem_permissao(user, chave):
            raise HTTPException(status_code=403, detail="Sem permissão.")
        return user

    return dependencia


@app.get(f"{BASE}/healthz")
def healthz() -> dict:
    return {"status": "ok", "versao": __version__}


@app.get(f"{BASE}/api/me")
def api_me(request: Request) -> dict:
    user = auth.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    return {
        "usuario": user,
        "versao": __version__,
        "permissoes": auth.permissoes_do_usuario(user),
        "admin": user.get("role") in ("master", "admin"),
    }


@app.get(f"{BASE}/api/permissoes")
def api_permissoes(user: dict = Depends(exigir("etiquetas.ver"))) -> dict:
    return {"disponiveis": [{"chave": c, "descricao": d} for c, d in auth.PERMISSOES]}


app.mount(f"{BASE}/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get(f"{BASE}")
@app.get(f"{BASE}/")
def index(request: Request):
    if not auth.current_user(request):
        return RedirectResponse(LOGIN_URL)
    return FileResponse(STATIC_DIR / "index.html")


@app.get(f"{BASE}/{{caminho:path}}")
def spa_fallback(request: Request, caminho: str):
    if not auth.current_user(request):
        return RedirectResponse(LOGIN_URL)
    return FileResponse(STATIC_DIR / "index.html")
