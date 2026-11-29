import os
import tempfile

# Configuração de teste: definida antes de importar o serviço
os.environ.setdefault("JWT_SEGREDO", "segredo-de-teste-com-mais-de-32-caracteres-123")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "chamados-teste.db")
os.environ["DADOS_EXEMPLO"] = "0"
os.environ.pop("REDIS_URL", None)

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import clientes  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from helpdesk_comum import tokens  # noqa: E402

# Dados que os serviços de Usuários e Inventário "simulados" conhecem
USUARIOS = {1: "admin", 2: "solicitante", 3: "solicitante", 4: "tecnico"}
ATIVOS = {1: "PAT-1"}


class OutrosServicos:
    """Simula Usuários e Inventário pela rede (httpx.MockTransport).

    `fora` guarda o nome dos serviços que estão "fora do ar";
    `lento` guarda os que demoram demais (timeout).
    """

    def __init__(self):
        self.fora: set[str] = set()
        self.lento: set[str] = set()
        self.chamadas: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.chamadas.append(request)
        servico = request.url.host
        if servico in self.fora:
            raise httpx.ConnectError("serviço fora do ar", request=request)
        if servico in self.lento:
            raise httpx.ReadTimeout("demorou demais", request=request)
        if not request.headers.get("authorization", "").startswith("Bearer "):
            return httpx.Response(401, json={"detail": "Faça login para continuar."})
        _, recurso, ident = request.url.path.split("/")
        ident = int(ident)
        if servico == "usuarios" and recurso == "usuarios" and ident in USUARIOS:
            return httpx.Response(200, json={"id": ident, "nome": f"Pessoa {ident}", "perfil": USUARIOS[ident]})
        if servico == "inventario" and recurso == "ativos" and ident in ATIVOS:
            return httpx.Response(200, json={"id": ident, "patrimonio": ATIVOS[ident], "tipo": "computador",
                                             "descricao": "Desktop", "setor": "TI"})
        return httpx.Response(404, json={"detail": "não encontrado"})


def cabecalho(usuario_id: int, perfil: str) -> dict:
    token, _ = tokens.criar(usuario_id, perfil)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def outros():
    simulado = OutrosServicos()
    clientes.configurar(httpx.MockTransport(simulado))
    yield simulado
    clientes.configurar()


@pytest.fixture
def cliente(outros):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def sessao():
    return SessionLocal


@pytest.fixture
def contas():
    return {"admin": {"headers": cabecalho(1, "admin"), "id": 1},
            "ana": {"headers": cabecalho(2, "solicitante"), "id": 2},
            "bia": {"headers": cabecalho(3, "solicitante"), "id": 3},
            "carla": {"headers": cabecalho(4, "tecnico"), "id": 4}}


@pytest.fixture
def ativo():
    return {"id": 1}
