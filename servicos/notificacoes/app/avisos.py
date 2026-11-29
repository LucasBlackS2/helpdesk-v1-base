"""Transforma um evento de chamado no aviso que será enviado.

O serviço de Chamados só conta o que aconteceu; é aqui que se decide quem
recebe o aviso e qual é o texto. Para mudar uma mensagem (ou criar um aviso
novo), só este serviço precisa ser alterado e publicado.
"""
from datetime import datetime


def montar(tipo: str, dados: dict) -> tuple[int, str] | None:
    """Devolve (destinatário, mensagem), ou None se o evento não gera aviso."""
    chamado = dados["chamado_id"]
    if tipo == "ChamadoAberto":
        prazo = datetime.fromisoformat(dados["prazo_sla"])
        return int(dados["solicitante_id"]), f"Seu chamado #{chamado} foi aberto. Prazo: {prazo:%d/%m %H:%M}."
    if tipo == "ChamadoAtribuido":
        return int(dados["tecnico_id"]), f"O chamado #{chamado} foi atribuído a você."
    if tipo == "ChamadoResolvido":
        return int(dados["solicitante_id"]), f"Seu chamado #{chamado} foi resolvido. Confirme se está tudo certo."
    return None
