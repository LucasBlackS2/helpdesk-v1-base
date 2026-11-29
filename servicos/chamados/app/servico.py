"""Regras do serviço de chamados.

O que mudou em relação ao monólito:
- `usuarios.obter_tecnico(...)` e `inventario.obter(...)` viraram chamadas HTTP
  (veja `clientes.py`), repassando o token do usuário;
- `notificacoes.notificar(...)` virou evento (veja `eventos.py`), gravado na
  mesma transação do chamado.

As regras de negócio (SLA, transições de status e permissões) são as mesmas:
- solicitante: abre chamados e só vê, comenta e fecha os próprios;
- técnico e admin: veem todos, atribuem e mudam o status.
"""
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app import clientes, eventos, repositorio
from app.esquemas import ChamadoCriar, ComentarioCriar
from app.modelos import Chamado, Comentario
from helpdesk_comum.erros import NaoEncontrado, RegraDeNegocio, SemPermissao
from helpdesk_comum.seguranca import UsuarioLogado

# Prazo para resolver o chamado, conforme a prioridade (SLA)
HORAS_SLA = {"critica": 4, "alta": 8, "media": 24, "baixa": 72}

# De qual status para quais status um chamado pode ir
TRANSICOES = {
    "aberto": {"em_atendimento"},
    "em_atendimento": {"resolvido"},
    "resolvido": {"fechado", "em_atendimento"},  # reabrir se o problema voltar
    "fechado": set(),
}


def calcular_prazo(prioridade: str, inicio: datetime) -> datetime:
    return inicio + timedelta(hours=HORAS_SLA[prioridade])


def dados_do_evento(chamado: Chamado) -> dict:
    """O que o evento conta sobre o chamado (fatos, não mensagens prontas)."""
    return {
        "chamado_id": chamado.id, "titulo": chamado.titulo, "prioridade": chamado.prioridade,
        "status": chamado.status, "solicitante_id": chamado.solicitante_id, "tecnico_id": chamado.tecnico_id,
        "prazo_sla": chamado.prazo_sla.isoformat(),
    }


def _salvar_com_evento(db: Session, chamado: Chamado, tipo_evento: str | None = None) -> Chamado:
    """Grava o chamado e, se houver, o evento, numa única transação (caixa de saída)."""
    db.add(chamado)
    db.flush()  # gera o id do chamado antes de montar o evento
    if tipo_evento:
        eventos.registrar(db, tipo_evento, dados_do_evento(chamado))
    db.commit()
    db.refresh(chamado)
    if tipo_evento:
        eventos.avisar_publicador()
    return chamado


def abrir(db: Session, dados: ChamadoCriar, usuario: UsuarioLogado) -> Chamado:
    if dados.ativo_id is not None:
        clientes.obter_ativo(dados.ativo_id, usuario.token)              # chamada HTTP ao Inventário

    agora = datetime.now()
    chamado = Chamado(
        **dados.model_dump(), solicitante_id=usuario.id, status="aberto", criado_em=agora,
        prazo_sla=calcular_prazo(dados.prioridade, agora),
    )
    return _salvar_com_evento(db, chamado, "ChamadoAberto")             # evento ChamadoAberto


def obter(db: Session, chamado_id: int, usuario: UsuarioLogado) -> Chamado:
    chamado = repositorio.buscar_por_id(db, chamado_id)
    # Para quem não pode ver, responde "não encontrado": não revela que o chamado existe
    if chamado is None or not (usuario.eh_equipe or chamado.solicitante_id == usuario.id):
        raise NaoEncontrado(f"Chamado {chamado_id} não encontrado.")
    return chamado


def listar(db: Session, usuario: UsuarioLogado, status: str | None = None, tecnico_id: int | None = None) -> list[Chamado]:
    solicitante_id = None if usuario.eh_equipe else usuario.id
    return repositorio.listar(db, status, tecnico_id, solicitante_id)


def atribuir(db: Session, chamado_id: int, tecnico_id: int, usuario: UsuarioLogado) -> Chamado:
    if not usuario.eh_equipe:
        raise SemPermissao("Só técnicos e administradores atribuem chamados.")
    chamado = obter(db, chamado_id, usuario)
    if chamado.status in ("resolvido", "fechado"):
        raise RegraDeNegocio("Não é possível atribuir um chamado resolvido ou fechado.")
    # Só chama a rede depois de validar o que dá para validar localmente
    tecnico = clientes.obter_tecnico(tecnico_id, usuario.token)         # chamada HTTP a Usuários
    chamado.tecnico_id = tecnico["id"]
    if chamado.status == "aberto":
        chamado.status = "em_atendimento"
    return _salvar_com_evento(db, chamado, "ChamadoAtribuido")          # evento ChamadoAtribuido


def mudar_status(db: Session, chamado_id: int, novo_status: str, usuario: UsuarioLogado) -> Chamado:
    chamado = obter(db, chamado_id, usuario)
    # O solicitante só pode confirmar (fechar) ou reabrir o próprio chamado resolvido
    pode_solicitante = chamado.status == "resolvido" and novo_status in ("fechado", "em_atendimento")
    if not (usuario.eh_equipe or pode_solicitante):
        raise SemPermissao("Você não pode mudar o status deste chamado.")
    if novo_status not in TRANSICOES[chamado.status]:
        raise RegraDeNegocio(f"Não é possível ir de '{chamado.status}' para '{novo_status}'.")
    if novo_status == "em_atendimento" and chamado.tecnico_id is None:
        raise RegraDeNegocio("Atribua um técnico antes de iniciar o atendimento.")
    chamado.status = novo_status
    return _salvar_com_evento(db, chamado, "ChamadoResolvido" if novo_status == "resolvido" else None)


def comentar(db: Session, chamado_id: int, dados: ComentarioCriar, usuario: UsuarioLogado) -> Comentario:
    chamado = obter(db, chamado_id, usuario)
    if chamado.status == "fechado":
        raise RegraDeNegocio("Chamados fechados não recebem comentários.")
    return repositorio.salvar_comentario(db, Comentario(
        chamado_id=chamado.id, autor_id=usuario.id, texto=dados.texto, criado_em=datetime.now()
    ))


def painel(db: Session, usuario: UsuarioLogado) -> dict:
    chamados = listar(db, usuario)
    agora = datetime.now()
    atrasados = sum(1 for c in chamados if c.status in ("aberto", "em_atendimento") and c.prazo_sla < agora)
    return {"total": len(chamados), "por_status": dict(Counter(c.status for c in chamados)), "atrasados": atrasados}
