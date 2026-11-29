from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import servico
from app.database import get_db
from app.esquemas import NotificacaoSaida
from helpdesk_comum.seguranca import UsuarioLogado, usuario_atual

router = APIRouter(prefix="/notificacoes", tags=["Notificações"])


@router.get("", response_model=list[NotificacaoSaida])
def minhas_notificacoes(usuario: UsuarioLogado = Depends(usuario_atual), db: Session = Depends(get_db)):
    """Cada usuário vê só as próprias notificações (o destinatário vem do token)."""
    return servico.listar(db, usuario.id)
