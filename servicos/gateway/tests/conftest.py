import os

os.environ.setdefault("JWT_SEGREDO", "segredo-de-teste-com-mais-de-32-caracteres-123")

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.main as gateway  # noqa: E402
from helpdesk_comum import tokens  # noqa: E402


class Servicos:
    """Simula os quatro serviços atrás do gateway."""

    def __init__(self):
        self.fora: set[str] = set()
        self.lento: set[str] = set()
        self.recebidas: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        servico = request.url.host
        if servico in self.fora:
            raise httpx.ConnectError("fora do ar", request=request)
        if servico in self.lento:
            raise httpx.ReadTimeout("lento", request=request)
        self.recebidas.append(request)
        if request.url.path == "/saude":
            return httpx.Response(200, json={"status": "ok", "servico": servico})
        return httpx.Response(200, json={"servico": servico, "caminho": request.url.path,
                                         "query": request.url.query.decode()},
                              headers={"X-Interno": "segredo", "Set-Cookie": "x=1"})


@pytest.fixture
def servicos():
    simulado = Servicos()
    gateway.transporte = httpx.MockTransport(simulado)
    yield simulado
    gateway.transporte = None


@pytest.fixture
def cliente(servicos):
    with TestClient(gateway.app) as c:
        yield c


@pytest.fixture
def logado():
    token, _ = tokens.criar(2, "solicitante")
    return {"Authorization": f"Bearer {token}"}
