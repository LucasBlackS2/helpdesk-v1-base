"""Regras do serviço de notificações."""
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import avisos
from app.modelos import Notificacao


def processar_evento(db: Session, campos: dict[str, str]) -> Notificacao | None:
    """Grava o aviso de um evento da fila. Consumidor idempotente: evento repetido é ignorado."""
    evento_id = campos["evento_id"]
    if db.scalar(select(Notificacao.id).where(Notificacao.evento_id == evento_id)):
        return None
    aviso = avisos.montar(campos["tipo"], json.loads(campos["dados"]))
    if aviso is None:
        return None
    destinatario_id, mensagem = aviso
    ocorrido = campos.get("ocorrido_em")
    notificacao = Notificacao(
        evento_id=evento_id, tipo=campos["tipo"], destinatario_id=destinatario_id, mensagem=mensagem[:300],
        criada_em=datetime.fromisoformat(ocorrido) if ocorrido else datetime.now(),
    )
    db.add(notificacao)
    db.commit()
    db.refresh(notificacao)
    return notificacao


def listar(db: Session, destinatario_id: int) -> list[Notificacao]:
    consulta = select(Notificacao).where(Notificacao.destinatario_id == destinatario_id).order_by(Notificacao.id)
    return list(db.scalars(consulta))
