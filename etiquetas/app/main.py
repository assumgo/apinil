"""Serviço Etiquetas — API e SPA para criação/impressão de etiquetas."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, auth, db
from .cadastros import router as cadastros_router
from .fontes import router as fontes_router
from .grupos import router as grupos_router
from .importador import router as importador_router
from .impressao import router as impressao_router
from .modelos import router as modelos_router
from .painel import router as painel_router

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
    return auth.usuario_atual(request)


def exigir(chave: str):
    return auth.exigir(chave)


app.include_router(grupos_router)
app.include_router(cadastros_router)
app.include_router(fontes_router)
app.include_router(modelos_router)
app.include_router(importador_router)
app.include_router(impressao_router)
app.include_router(painel_router)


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


def _index() -> HTMLResponse:
    """Serve a SPA com a versão nos assets (evita cache antigo após deploy)."""
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(
        html.replace("__V__", f"v={__version__}"),
        headers={"Cache-Control": "no-store"},
    )


@app.get(f"{BASE}")
@app.get(f"{BASE}/")
def index(request: Request):
    if not auth.current_user(request):
        return RedirectResponse(LOGIN_URL)
    return _index()


@app.get(f"{BASE}/{{caminho:path}}")
def spa_fallback(request: Request, caminho: str):
    if not auth.current_user(request):
        return RedirectResponse(LOGIN_URL)
    return _index()
