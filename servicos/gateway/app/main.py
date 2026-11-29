"""API Gateway do HelpDesk TI: o único ponto de entrada (porta 8000).

- serve a tela do HelpDesk (mesmo endereço de antes, a tela não mudou de lugar);
- encaminha cada rota para o serviço dono dela;
- confere o token já na entrada (defesa em profundidade: os serviços conferem de novo);
- cria o id de rastreio (X-Request-ID) que acompanha a requisição por todos os serviços;
- transforma serviço fora do ar ou lento em 503/504 com mensagem clara;
- GET /saude mostra quais serviços estão no ar.
"""
import asyncio
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from helpdesk_comum import tokens
from helpdesk_comum.config import TAMANHO_MAXIMO_REQUISICAO, jwt_segredo
from helpdesk_comum.http import CABECALHO_RASTREIO, CabecalhosDeSeguranca, rastreio_atual

WEB = Path(__file__).parent.parent / "web"

# chave: (nome para mensagens, endereço dentro da rede do Docker)
SERVICOS = {
    "usuarios": ("Usuários", os.getenv("USUARIOS_URL", "http://usuarios:8000")),
    "inventario": ("Inventário", os.getenv("INVENTARIO_URL", "http://inventario:8000")),
    "chamados": ("Chamados", os.getenv("CHAMADOS_URL", "http://chamados:8000")),
    "notificacoes": ("Notificações", os.getenv("NOTIFICACOES_URL", "http://notificacoes:8000")),
}

# Tabela de roteamento: prefixo da rota -> serviço dono
ROTAS = (
    ("/auth", "usuarios"),
    ("/usuarios", "usuarios"),
    ("/ativos", "inventario"),
    ("/chamados", "chamados"),
    ("/notificacoes", "notificacoes"),
)

# Única rota que não exige token
ROTAS_PUBLICAS = {("POST", "/auth/login")}

# Só estes cabeçalhos passam (nada de cabeçalhos internos ou de cookies)
CABECALHOS_DE_IDA = ("authorization", "content-type", "accept", "accept-language")
CABECALHOS_DE_VOLTA = ("content-type", "www-authenticate", "retry-after", "cache-control")

TIMEOUT_SEGUNDOS = float(os.getenv("GATEWAY_TIMEOUT_SEGUNDOS", "5"))

# Os testes trocam isto por um transporte simulado
transporte: httpx.AsyncBaseTransport | None = None


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    jwt_segredo()  # falha logo ao subir se o segredo não estiver configurado
    # Um único cliente HTTP reaproveita as conexões com os serviços (keep-alive)
    async with httpx.AsyncClient(timeout=TIMEOUT_SEGUNDOS, transport=transporte) as cliente:
        app.state.http = cliente
        yield


app = FastAPI(title="HelpDesk TI · API Gateway", version="3.0.0", lifespan=ciclo_de_vida,
              docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CabecalhosDeSeguranca)


def servico_da_rota(caminho: str) -> str | None:
    for prefixo, servico in ROTAS:
        if caminho == prefixo or caminho.startswith(prefixo + "/"):
            return servico
    return None


def _erro(status: int, mensagem: str, **cabecalhos: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": mensagem}, headers=cabecalhos or None)


def _token_valido(request: Request) -> bool:
    esquema, _, token = request.headers.get("authorization", "").partition(" ")
    if esquema.lower() != "bearer" or not token:
        return False
    try:
        tokens.ler(token)
    except tokens.TokenInvalido:
        return False
    return True


# ---------- saúde ----------

@app.get("/saude")
async def saude(request: Request):
    """Mostra quais serviços estão no ar (a tela usa isto para os indicadores do topo)."""
    async def checar(chave: str) -> tuple[str, dict]:
        nome, url = SERVICOS[chave]
        inicio = time.perf_counter()
        info: dict = {"nome": nome, "status": "fora do ar"}
        try:
            r = await request.app.state.http.get(f"{url}/saude", timeout=1.5)
            if r.status_code == 200:
                info["status"] = "no ar"
                if detalhes := r.json().get("detalhes"):
                    info["detalhes"] = detalhes
        except (httpx.HTTPError, ValueError):
            pass
        info["ms"] = round((time.perf_counter() - inicio) * 1000)
        return chave, info

    servicos = dict(await asyncio.gather(*(checar(c) for c in SERVICOS)))
    todos_no_ar = all(s["status"] == "no ar" for s in servicos.values())
    return {"status": "ok" if todos_no_ar else "degradado", "gateway": "no ar", "servicos": servicos}


# ---------- tela ----------

@app.get("/", include_in_schema=False)
def tela_inicial():
    return FileResponse(WEB / "index.html")


@app.get("/app.js", include_in_schema=False)
def script():
    return FileResponse(WEB / "app.js", media_type="text/javascript")


@app.get("/estilo.css", include_in_schema=False)
def estilo():
    return FileResponse(WEB / "estilo.css", media_type="text/css")


# ---------- encaminhamento ----------

@app.api_route("/{caminho:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
async def encaminhar(caminho: str, request: Request):
    rota = "/" + caminho
    chave = servico_da_rota(rota)
    if chave is None or ".." in rota.split("/"):
        return _erro(404, "Rota não encontrada.")

    if (request.method, rota) not in ROTAS_PUBLICAS and not _token_valido(request):
        return _erro(401, "Faça login para continuar.", **{"WWW-Authenticate": "Bearer"})

    corpo = await request.body()
    if len(corpo) > TAMANHO_MAXIMO_REQUISICAO:  # vale também para corpos sem Content-Length
        return _erro(413, "Requisição grande demais.")

    cabecalhos = {nome: valor for nome in CABECALHOS_DE_IDA if (valor := request.headers.get(nome))}
    cabecalhos[CABECALHO_RASTREIO] = rastreio_atual()
    cabecalhos["X-Forwarded-For"] = request.client.host if request.client else ""
    cabecalhos["X-Forwarded-Proto"] = request.url.scheme

    nome, url = SERVICOS[chave]
    alvo = url + rota + (f"?{request.url.query}" if request.url.query else "")
    try:
        resposta = await request.app.state.http.request(request.method, alvo, content=corpo, headers=cabecalhos)
    except httpx.TimeoutException:
        return _erro(504, f"O serviço de {nome} demorou demais para responder.")
    except httpx.HTTPError:
        return _erro(503, f"O serviço de {nome} está fora do ar no momento. Tente novamente em instantes.",
                     **{"Retry-After": "15"})

    volta = {nome_cab: valor for nome_cab in CABECALHOS_DE_VOLTA if (valor := resposta.headers.get(nome_cab))}
    return Response(content=resposta.content, status_code=resposta.status_code, headers=volta)
