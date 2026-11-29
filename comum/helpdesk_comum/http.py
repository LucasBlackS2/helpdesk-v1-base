"""Proteções e rastreio aplicados a todas as respostas HTTP de todos os serviços."""
import logging
import re
import time
import uuid
from contextvars import ContextVar

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from helpdesk_comum.config import TAMANHO_MAXIMO_REQUISICAO

log = logging.getLogger("helpdesk.http")

# A tela só carrega arquivos do próprio servidor (bloqueia scripts injetados)
CSP_TELA = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)
# A documentação (Swagger) carrega arquivos de um CDN
CSP_DOCS = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "frame-ancestors 'none'; base-uri 'none'"
)

# Id de rastreio: o gateway cria um por requisição e todos os serviços repassam.
# Assim, uma única ação na tela pode ser seguida nos logs de todos os contêineres.
CABECALHO_RASTREIO = "X-Request-ID"
_id_valido = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_rastreio_atual: ContextVar[str] = ContextVar("rastreio_atual", default="-")


def rastreio_atual() -> str:
    return _rastreio_atual.get()


class CabecalhosDeSeguranca(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        tamanho = request.headers.get("content-length")
        if tamanho and (not tamanho.isdigit() or int(tamanho) > TAMANHO_MAXIMO_REQUISICAO):
            return JSONResponse(status_code=413, content={"detail": "Requisição grande demais."})

        recebido = request.headers.get(CABECALHO_RASTREIO, "")
        rastreio = recebido if _id_valido.match(recebido) else uuid.uuid4().hex
        marca = _rastreio_atual.set(rastreio)
        inicio = time.perf_counter()
        try:
            resposta = await call_next(request)
        finally:
            _rastreio_atual.reset(marca)

        ms = (time.perf_counter() - inicio) * 1000
        log.info("%s %s -> %s (%.0f ms) rastreio=%s", request.method, request.url.path, resposta.status_code, ms, rastreio)

        documentacao = request.url.path in ("/docs", "/redoc", "/openapi.json")
        resposta.headers["Content-Security-Policy"] = CSP_DOCS if documentacao else CSP_TELA
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["X-Frame-Options"] = "DENY"
        resposta.headers["Referrer-Policy"] = "no-referrer"
        resposta.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        resposta.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        resposta.headers[CABECALHO_RASTREIO] = rastreio
        if request.headers.get("authorization"):
            resposta.headers["Cache-Control"] = "no-store"
        return resposta
