# Build a partir da raiz do repositório (para copiar a biblioteca comum):
#   docker build -f servicos/notificacoes/Dockerfile .
FROM python:3.15-slim

# Não roda como root dentro do contêiner
RUN useradd --create-home --uid 10001 helpdesk && mkdir /dados && chown helpdesk /dados

WORKDIR /servico
COPY servicos/notificacoes/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY comum/helpdesk_comum ./helpdesk_comum
COPY servicos/notificacoes/app ./app

USER helpdesk
ENV DATABASE_URL=sqlite:////dados/notificacoes.db \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude', timeout=2)"]
# --proxy-headers: lê o IP real do cliente enviado pelo gateway (X-Forwarded-For).
# Seguro porque, na rede interna do Docker, só o gateway alcança este serviço.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
