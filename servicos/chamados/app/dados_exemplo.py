"""Cria os chamados de exemplo quando o banco está vazio (só para aula).

Usa os ids dos dados de exemplo dos outros serviços (Ana = 2, Bruno = 3,
Carla = 4; equipamentos 1 e 2). Os dados de exemplo não consultam os outros
serviços, para que cada um possa subir sozinho, em qualquer ordem.
Os eventos são gravados na caixa de saída, como em qualquer chamado.
"""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import eventos
from app.modelos import Chamado
from app.servico import calcular_prazo, dados_do_evento

ANA, BRUNO, CARLA = 2, 3, 4
EXEMPLOS = [
    ("Computador não liga", "Apertei o botão e nada acontece.", "alta", 1, ANA),
    ("Impressora atolando papel", "Atola a cada 3 folhas.", "media", 2, BRUNO),
    ("Acesso ao sistema de RH", "Preciso de acesso para a nova estagiária.", "baixa", None, BRUNO),
]


def carregar(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(Chamado)):
        return
    agora = datetime.now()
    criados = []
    for titulo, descricao, prioridade, ativo_id, solicitante_id in EXEMPLOS:
        chamado = Chamado(titulo=titulo, descricao=descricao, prioridade=prioridade, ativo_id=ativo_id,
                          solicitante_id=solicitante_id, status="aberto", criado_em=agora,
                          prazo_sla=calcular_prazo(prioridade, agora))
        db.add(chamado)
        db.flush()
        eventos.registrar(db, "ChamadoAberto", dados_do_evento(chamado))
        criados.append(chamado)

    primeiro = criados[0]
    primeiro.tecnico_id, primeiro.status = CARLA, "em_atendimento"
    db.flush()
    eventos.registrar(db, "ChamadoAtribuido", dados_do_evento(primeiro))
    db.commit()
