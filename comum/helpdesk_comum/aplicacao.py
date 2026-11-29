"""Fábrica que monta um serviço FastAPI com as proteções padrão do HelpDesk."""
import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from helpdesk_comum.config import DOCS_ATIVA
from helpdesk_comum.erros import registrar_tratadores
from helpdesk_comum.http import CabecalhosDeSeguranca

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def criar_servico(
    nome: str,
    titulo: str,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[Any]] | None = None,
    verificar_saude: Callable[[], None] | None = None,
) -> FastAPI:
    """Cria o app do serviço já com cabeçalhos de segurança, erros padronizados e GET /saude.

    `verificar_saude` deve lançar uma exceção se algo essencial (como o banco) não responder.
    """
    app = FastAPI(
        title=titulo, version="3.0.0", lifespan=lifespan,
        docs_url="/docs" if DOCS_ATIVA else None, redoc_url=None,
        openapi_url="/openapi.json" if DOCS_ATIVA else None,
    )
    app.add_middleware(CabecalhosDeSeguranca)
    registrar_tratadores(app)

    @app.get("/saude", tags=["Saúde"])
    def saude():
        if verificar_saude is not None:
            try:
                verificar_saude()
            except Exception:  # noqa: BLE001 - qualquer falha deixa o serviço "fora"
                return JSONResponse(status_code=503, content={"status": "falha", "servico": nome})
        return {"status": "ok", "servico": nome}

    return app
