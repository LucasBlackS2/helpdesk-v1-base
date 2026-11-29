import os
import tempfile

# Configuração de teste: definida antes de importar o serviço
os.environ.setdefault("JWT_SEGREDO", "segredo-de-teste-com-mais-de-32-caracteres-123")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "notificacoes-teste.db")
os.environ.pop("REDIS_URL", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from helpdesk_comum import tokens  # noqa: E402


def cabecalho(usuario_id: int, perfil: str) -> dict:
    token, _ = tokens.criar(usuario_id, perfil)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sessao():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    return SessionLocal


@pytest.fixture
def cliente(sessao):
    with TestClient(app) as c:
        yield c
