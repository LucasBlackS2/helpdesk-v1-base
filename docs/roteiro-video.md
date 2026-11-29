# Roteiro do vídeo (4 a 6 minutos)

Na ordem pedida no DESAFIO.md. Os tempos são aproximados. Fale com as suas palavras:
as frases abaixo são só um apoio.

**Antes de gravar:** rode `docker compose down -v` (começa com os dados de exemplo), deixe
abertos um terminal na pasta do projeto, o navegador e o README no GitHub.

---

## 1. A arquitetura · 0:00–1:00

Mostre o diagrama do README.

> "O HelpDesk era um monólito: uma aplicação e um banco. Eu separei em cinco serviços.
> O **gateway** é a única porta de entrada, na 8000, e também serve a tela.
> **Usuários** faz o login e é o único que emite o token. **Inventário** cuida dos equipamentos.
> **Chamados** tem as regras de SLA e status; para conferir o técnico e o equipamento ele chama
> Usuários e Inventário por HTTP, repassando o token do usuário, com timeout e um disjuntor.
> Quando um chamado é aberto, atribuído ou resolvido, o Chamados grava um evento e publica numa fila
> no Redis; o serviço de **Notificações** consome essa fila e grava os avisos.
> Cada serviço tem o seu banco e todos ficam numa rede interna, sem porta para fora."

## 2. Tudo subindo · 1:00–1:40

```bash
docker compose up --build -d
docker compose ps
```

> "Um comando sobe tudo: os cinco serviços, o Redis e o contêiner `segredos`, que gerou o segredo
> dos tokens na primeira vez e já terminou. Repare na coluna PORTS: só o gateway tem porta publicada."

## 3. Fluxo completo pela tela · 1:40–2:40

Abra http://localhost:8000. Mostre os **indicadores verdes** no topo (um por serviço).

1. Entre como **carla@empresa.com** / `Helpdesk2026`.
2. Abra um chamado com o equipamento **PAT-0001**.
3. Clique em **Atribuir** (Carla) → fica "em atendimento".
4. Clique em **Resolver** e depois em **Fechar**.
5. Mostre as **notificações** chegando à direita (vieram pela fila).

> "Tudo passou pelo gateway: a tela continua no mesmo endereço."

## 4. Segurança · 2:40–3:20

```bash
curl -i http://localhost:8000/chamados
```

> "Sem token: 401."

Na tela, saia e entre como **ana@empresa.com**: ela só vê os chamados dela, não os do Bruno.
Opcional, pelo terminal (troque o 2 pelo id de um chamado do Bruno):

```bash
TOKEN=$(curl -s -X POST localhost:8000/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"ana@empresa.com","senha":"Helpdesk2026"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -i localhost:8000/chamados/2 -H "Authorization: Bearer $TOKEN"   # 404: não revela que existe
```

## 5. Bancos separados · 3:20–3:40

```bash
docker volume ls | grep banco
docker compose exec usuarios ls /dados
docker compose exec chamados ls /dados
```

> "Um volume por serviço. O de Usuários só tem `usuarios.db`, o de Chamados só `chamados.db`.
> Não existe mais chave estrangeira entre eles."

## 6. A falha de um serviço · 3:40–4:40

**Importante:** deixe a tela aberta logada como Carla (sem recarregar), para o equipamento
continuar na lista do formulário.

```bash
docker compose stop inventario
```

1. O indicador **Inventário** fica **vermelho** no topo em até 5 segundos.
2. A lista de chamados e de usuários continua aparecendo (recarregue a página: só a lista de equipamentos some, com aviso).
3. Tente abrir um chamado **com** equipamento → mensagem clara:
   *"O serviço de Inventário está indisponível no momento. Tente novamente em instantes."*
   A resposta é na hora, sem travar (timeout de 2 s, e depois de 3 falhas o disjuntor responde sem nem tentar).
4. Abra um chamado **sem** equipamento → funciona.
5. Mostre http://localhost:8000/saude: `"status": "degradado"` e o disjuntor do inventário `"aberto"`.

```bash
docker compose start inventario
```

> "Ele volta, o indicador fica verde e, depois de alguns segundos, o disjuntor fecha sozinho."

## 7. O que é novo em relação ao monólito · 4:40–5:30

Mostre a tabela "O que mudou" e as "Decisões" do README.

> "Melhorou: cada serviço pode ser publicado sozinho e uma falha fica isolada — derrubei o
> Inventário e o resto continuou. Ficou mais difícil: agora existe a rede no meio, então precisei
> de timeout, disjuntor e mensagens de erro; os dados estão espalhados, sem join entre bancos; e
> para depurar eu uso o id de rastreio X-Request-ID, que aparece nos logs de todos os serviços.
> Também usei a caixa de saída: o evento é gravado junto com o chamado, então se a fila cair nada
> se perde."

## 8. Bônus · 5:30–6:00

```bash
docker compose logs notificacoes | tail          # avisos sendo gravados a partir dos eventos
docker compose stop notificacoes                  # abra um chamado na tela: funciona
docker compose start notificacoes                 # o aviso aparece quando ele volta
python3 scripts/teste_ponta_a_ponta.py            # teste de ponta a ponta
```

Mostre também a aba **Actions** do GitHub com os testes de cada serviço rodando em paralelo.
