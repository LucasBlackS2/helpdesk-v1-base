# Build a partir da raiz do repositório (para copiar a biblioteca comum):
#   docker build -f servicos/gateway/Dockerfile .
FROM python:3.15-slim

# Não roda como root dentro do contêiner
RUN useradd --create-home --uid 10001 helpdesk

WORKDIR /servico
COPY servicos/gateway/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY comum/helpdesk_comum ./helpdesk_comum
COPY servicos/gateway/app ./app
COPY servicos/gateway/web ./web

USER helpdesk
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=2)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
