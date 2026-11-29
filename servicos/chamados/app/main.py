"""Serviço de Chamados: abrir, atribuir, acompanhar e resolver chamados.

Depende de Usuários e Inventário (por HTTP, com timeout e disjuntor) e publica
eventos para Notificações (por fila). Continua funcionando, com erro claro,
se algum deles cair.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import clientes, config, dados_exemplo, eventos
from app.database import Base, SessionLocal, engine
from app.database import verificar as verificar_banco
from app.rotas import router
from helpdesk_comum.aplicacao import criar_servico
from helpdesk_comum.config import jwt_segredo


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    jwt_segredo()  # falha logo ao subir se o segredo não estiver configurado
    Base.metadata.create_all(engine)
    if config.DADOS_EXEMPLO:
        with SessionLocal() as db:
            dados_exemplo.carregar(db)
    eventos.iniciar_publicador(SessionLocal)
    yield
    eventos.parar_publicador()


def verificar() -> dict:
    """Saúde: o banco precisa responder. Mostra também os disjuntores e a caixa de saída."""
    verificar_banco()
    with SessionLocal() as db:
        pendentes = eventos.contar_pendentes(db)
    return {"disjuntores": clientes.estado_dos_disjuntores(), "eventos_aguardando_fila": pendentes}


app = criar_servico("chamados", "HelpDesk TI · Serviço de Chamados", ciclo_de_vida, verificar)
app.include_router(router)
