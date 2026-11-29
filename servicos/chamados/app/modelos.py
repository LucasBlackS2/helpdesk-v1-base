from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Chamado(Base):
    __tablename__ = "chamados"

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(120))
    descricao: Mapped[str] = mapped_column(Text)
    prioridade: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="aberto")
    # Antes eram chaves estrangeiras para as tabelas de outros módulos.
    # Agora são só números: quem garante que existem é a chamada HTTP ao
    # serviço dono do dado (Usuários ou Inventário), feita antes de gravar.
    solicitante_id: Mapped[int] = mapped_column(index=True)
    tecnico_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    ativo_id: Mapped[int | None] = mapped_column(nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime)
    prazo_sla: Mapped[datetime] = mapped_column(DateTime)

    comentarios: Mapped[list["Comentario"]] = relationship(
        back_populates="chamado", order_by="Comentario.id", cascade="all, delete-orphan"
    )


class Comentario(Base):
    __tablename__ = "comentarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Esta chave estrangeira continua: as duas tabelas são do mesmo serviço
    chamado_id: Mapped[int] = mapped_column(ForeignKey("chamados.id"))
    autor_id: Mapped[int]  # usuário do serviço de Usuários (sem chave estrangeira)
    texto: Mapped[str] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(DateTime)

    chamado: Mapped[Chamado] = relationship(back_populates="comentarios")


class EventoPendente(Base):
    """Caixa de saída (padrão Transactional Outbox).

    O evento é gravado na MESMA transação que muda o chamado. Assim, nunca
    existe chamado aberto sem evento, nem evento de chamado que não foi salvo.
    Um processo em segundo plano lê esta tabela e publica na fila; se a fila
    estiver fora do ar, os eventos esperam aqui e são enviados depois.
    """
    __tablename__ = "eventos_pendentes"

    id: Mapped[int] = mapped_column(primary_key=True)
    evento_id: Mapped[str] = mapped_column(String(32), unique=True)
    tipo: Mapped[str] = mapped_column(String(40))
    dados: Mapped[str] = mapped_column(Text)  # JSON
    criado_em: Mapped[datetime] = mapped_column(DateTime)
    publicado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
