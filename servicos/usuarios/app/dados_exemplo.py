"""Cria os usuários de exemplo quando o banco está vazio (só para aula).

Os ids gerados (1 a 5) são os mesmos que os serviços de Inventário e Chamados
usam nos seus próprios dados de exemplo.
"""
from sqlalchemy.orm import Session

from app import servico
from app.config import SENHA_EXEMPLO
from app.esquemas import UsuarioCriar

CONTAS = [
    ("Admin TI", "admin@empresa.com", "admin"),        # id 1
    ("Ana Souza", "ana@empresa.com", "solicitante"),   # id 2
    ("Bruno Lima", "bruno@empresa.com", "solicitante"),  # id 3
    ("Carla Dias", "carla@empresa.com", "tecnico"),    # id 4
    ("Diego Rocha", "diego@empresa.com", "tecnico"),   # id 5
]


def carregar(db: Session) -> None:
    if servico.listar(db):
        return
    for nome, email, perfil in CONTAS:
        servico.criar(db, UsuarioCriar(nome=nome, email=email, perfil=perfil, senha=SENHA_EXEMPLO))
