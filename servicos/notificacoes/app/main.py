"""Serviço de Notificações: recebe os eventos dos chamados pela fila e grava os avisos.

Ninguém chama este serviço para "notificar": ele só escuta a fila.
Se ele cair, os chamados continuam funcionando e os avisos chegam quando ele voltar.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import config
from app.consumidor import Consumidor
from app.database import Base, SessionLocal, engine
from app.database import verificar as verificar_banco
from app.rotas import router
from helpdesk_comum.aplicacao import criar_servico
from helpdesk_comum.config import jwt_segredo

consumidor: Consumidor | None = None


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    global consumidor
    jwt_segredo()  # falha logo ao subir se o segredo não estiver configurado
    Base.metadata.create_all(engine)
    if config.REDIS_URL:
        consumidor = Consumidor(SessionLocal)
        consumidor.iniciar()
    yield
    if consumidor:
        consumidor.parar()


def verificar() -> dict:
    verificar_banco()
    return {"fila": "conectada" if consumidor and consumidor.conectado else "desconectada"}


app = criar_servico("notificacoes", "HelpDesk TI · Serviço de Notificações", ciclo_de_vida, verificar)
app.include_router(router)
