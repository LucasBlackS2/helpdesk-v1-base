import os

# Configuração de teste: definida antes de importar o serviço
os.environ.setdefault("JWT_SEGREDO", "segredo-de-teste-com-mais-de-32-caracteres-123")
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DADOS_EXEMPLO"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from helpdesk_comum import tokens  # noqa: E402


def cabecalho(usuario_id: int, perfil: str) -> dict:
    """Este serviço não faz login: os tokens são criados como o serviço de Usuários faria."""
    token, _ = tokens.criar(usuario_id, perfil)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def cliente():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Sessao = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def db_de_teste():
        db = Sessao()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = db_de_teste
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def contas():
    return {"admin": cabecalho(1, "admin"), "ana": cabecalho(2, "solicitante"), "carla": cabecalho(4, "tecnico")}
