# Comparação das 4 versões

As quatro versões cumprem **todos os requisitos obrigatórios** do [DESAFIO.md](DESAFIO.md) e têm a mesma
base: os mesmos serviços (Usuários, Inventário, Chamados, Notificações), as mesmas regras de negócio,
token conferido em cada serviço, timeout + disjuntor + 503 claro, caixa de saída (*outbox*), consumidor
idempotente, só o gateway exposto e testes por serviço. Cada uma está numa **branch** deste repositório:

| Versão | Branch | Ideia central |
|---|---|---|
| **1 · Base** | `main` | Gateway em FastAPI, SQLite por serviço, fila no Redis Streams |
| **2 · PostgreSQL** | `versao-2-postgres` | Um **PostgreSQL por serviço**, cada banco numa **rede exclusiva** com o seu serviço |
| **3 · Nginx + RabbitMQ** | `versao-3-nginx-rabbitmq` | Gateway em **Nginx** (só configuração) e fila no **RabbitMQ** |
| **4 · Escala + observabilidade** | `versao-4-escala-observabilidade` | **2 réplicas** do Chamados, **métricas** (Prometheus), **logs em JSON** e página **/status** |

Para trocar de versão: `git checkout <branch>` e `docker compose down -v && docker compose up --build`.

## Lado a lado

| | V1 · Base | V2 · PostgreSQL | V3 · Nginx + RabbitMQ | V4 · Escala + observabilidade |
|---|---|---|---|---|
| Gateway | FastAPI + httpx | FastAPI + httpx | **Nginx** | FastAPI + httpx (+ repete GET em réplica morta) |
| Token na entrada do gateway | ✅ (e de novo nos serviços) | ✅ | ❌ só nos serviços | ✅ |
| `/saude` juntando todos | ✅ | ✅ | ⚠️ um por serviço (`/saude/<serviço>`) | ✅ + `/status` por réplica |
| Banco | SQLite, 1 volume por serviço | **PostgreSQL × 4**, 1 rede por banco | SQLite | SQLite (WAL, compartilhado pelas réplicas) |
| Isolamento dos bancos | volume | **volume + rede** (serviço não acha o banco do outro) | volume | volume |
| Fila | Redis Streams | Redis Streams | **RabbitMQ** (topic, fila durável, confirms, dead letter) | Redis Streams |
| Limite de login | Redis (compartilhado) | Redis | Nginx por IP + memória | Redis |
| Réplicas | 1 de cada | 1 de cada | 1 de cada | **Chamados × 2** |
| Observabilidade | id de rastreio | id de rastreio | id de rastreio no log do Nginx | rastreio + **logs JSON** + **métricas** + **Prometheus** opcional |
| Contêineres ao subir | 7 | 11 | 7 | 8 (+1 com Prometheus) |
| Memória aproximada | baixa | **alta** (4 PostgreSQL) | média (RabbitMQ) | baixa/média |
| Risco de algo dar errado na hora | **baixo** | médio (mais coisas para subir) | médio (troca de 2 peças) | médio (concorrência entre réplicas) |

## Pelos critérios do professor

| Critério | V1 | V2 | V3 | V4 |
|---|:-:|:-:|:-:|:-:|
| Separação (3 serviços + banco cada) | ✅ | ✅✅ | ✅ | ✅ |
| Comunicação (HTTP, timeout, falha) | ✅ | ✅ | ✅ | ✅✅ |
| Gateway (ponto único, tela por ele) | ✅ | ✅ | ✅ | ✅ |
| Segurança | ✅✅ | ✅✅ | ✅ | ✅✅ |
| Execução (`up --build` sem ajuste) | ✅✅ | ✅ | ✅ | ✅ |
| Funcionalidades | ✅ | ✅ | ✅ | ✅ |
| Documentação | ✅ | ✅ | ✅ | ✅ |
| Vídeo (o que dá para mostrar) | bom | bom (rede isolada) | bom (painel do RabbitMQ não exposto) | **ótimo** (réplica caindo ao vivo na /status) |
| Bônus (eventos, testes, `/saude`) | ✅✅✅ | ✅✅✅ | ✅✅ (saúde separada) | ✅✅✅ + extras |
| **Criatividade na arquitetura** | boa | **muito boa** | **muito boa** | **a maior** |

## Qual enviar

1. **Envie as 4 branches para o GitHub.** O GitHub Actions roda os testes e o teste de ponta a ponta
   (`docker compose up --build` de verdade) **em cada branch**. Veja na aba *Actions* quais ficaram verdes.
2. **Se a V4 ficar verde, ela é a melhor aposta**: tem tudo da V1 e acrescenta réplicas, métricas e a página
   `/status`, que rendem a demonstração mais forte no vídeo (derrubar uma réplica e ver a outra atender).
3. **Se o tempo estiver curto, ou a V4 falhar, envie a V1**: é a mais simples de subir e explicar, e já
   cumpre todos os requisitos e bônus.
4. A **V2** é a escolha se você quiser mostrar "um banco de verdade por serviço" com isolamento de rede.
   A **V3** é interessante para mostrar ferramentas de mercado (Nginx e RabbitMQ), mas perde o `/saude`
   juntando todos os serviços no gateway, que é um dos bônus.

Depois de escolher, deixe a versão escolhida na `main` (por exemplo, `git checkout main && git reset --hard
versao-4-escala-observabilidade && git push --force`) e grave o vídeo com ela.
