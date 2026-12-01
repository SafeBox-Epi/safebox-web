# SafeBox EPI

Aplicação web para uma estação ESP32-S3 que verifica Equipamentos de Proteção Individual (EPIs). O ESP lê o crachá NFC, envia uma foto por HTTP e recebe o resultado por MQTT. A visão computacional apenas detecta objetos; o backend compara as detecções com a regra aplicável e decide a conformidade.

## Arquitetura

```text
Navegador ── HTTP ──► safebox-app (FastAPI + React compilado + SQLite)
ESP32 ───── HTTP ──► safebox-app
ESP32 ◄──── MQTT ─── Mosquitto ◄──── safebox-app
safebox-app ── HTTP interno ──► vision (YOLO26m v3, safebox-ia)
```

O Docker Compose sobe `app`, `mosquitto` e `vision`. O aplicativo serve React e FastAPI na mesma porta. A IA carrega o modelo no início e atende somente pela rede interna do Compose. SQLite fica em `data/safebox.db`, persistido pelo bind mount `./data:/app/data`. As imagens originais e processadas ficam temporariamente em `data/debug-images/`.

Tecnologias: React, TypeScript, Vite, Tailwind CSS, FastAPI, SQLAlchemy, Pydantic, SQLite, paho-mqtt, Eclipse Mosquitto, Pillow e Ultralytics YOLO.

## Estrutura

```text
backend/app/       API, modelos, schemas, serviços e VisionProvider
backend/tests/     testes da API e do fluxo de inspeção
frontend/src/      páginas, componentes, serviços e hooks React
scripts/           simulador HTTP/MQTT do ESP
docs/              guia de integração do firmware ESP32-S3
mosquitto/         configuração do broker
data/              SQLite e imagens anotadas temporárias
Dockerfile         build multi-stage
compose.yaml       aplicativo + broker + visão computacional
```

## Firmware para nossa placa

O firmware integrado da montagem **ESP32-S3 / OV2640 / ST7796S / RC522** está em
[`firmware/SafeShot`](firmware/README.md). Ele usa o leitor físico e a câmera,
consulta a API por HTTP, recebe o resultado por MQTT e atualiza tela, LEDs e buzzer.
O Monitor Serial também aceita o código do crachá para teste de bancada.

## Início rápido

1. Clone com o submódulo da IA (se já clonou sem ele, rode `git submodule update --init`):

   ```bash
   git clone --recursive git@github.com:SafeBox-Epi/safebox-web.git
   ```

2. Copie `.env.example` para `.env` e altere **ADMIN_PASSWORD**, **JWT_SECRET** e **DEVICE_KEY** antes de expor o serviço na rede. `ADMIN_USERNAME` também pode ser alterado. O Compose lê `.env`; as demais variáveis têm padrões no arquivo Compose.
   Para usar um checkout local da IA, defina `VISION_BUILD_CONTEXT` no `.env`.

3. Execute:

   ```bash
   docker compose up -d --build --wait
   ```

   O primeiro build baixa o PyTorch (CPU) para a IA e leva alguns minutos. O app só sobe depois que o modelo estiver carregado.

4. Acesse o dashboard em **http://localhost:8000** e a documentação Swagger em **http://localhost:8000/docs**.
5. Configure o SafeShot com o IP do host na rede Wi-Fi, `APP_PORT`, `MQTT_PUBLIC_PORT` e a mesma `DEVICE_KEY`. Consulte o [guia do firmware](firmware/README.md).

Se a porta 8000 estiver ocupada, defina `APP_PORT=18000` no `.env` e acesse `http://localhost:18000`.

Credenciais iniciais de desenvolvimento: **admin / admin**. Chave inicial do ESP: **change-device-key**. São valores de demonstração; troque-os no `.env`. O broker MQTT escuta na porta `1883`: clientes anônimos (ESP) só leem `safebox/#` e apenas o backend publica, com **MQTT_USERNAME/MQTT_PASSWORD** (troque `MQTT_PASSWORD` no `.env`). Sem TLS; use em rede confiável.

`SEED_DEMO=true` cria, de modo idempotente, o dispositivo `safebox-01`, Lucas (`ABC123`), Marina (`DEF456`), Rafael (`GHI789`) e duas regras. Desative com `SEED_DEMO=false` se quiser começar vazio. Após mudar valores do `.env`, recrie o app com `docker compose up -d --build`. Para acompanhar logs: `docker compose logs -f app`. Para parar: `docker compose down` (os dados permanecem em `./data`).

O YOLO v3 verifica capacete, colete, óculos de proteção e máscara respiratória. Use `ABC123` ou `DEF456` para testar a análise real. Uma regra que exige luvas ou botas, como a regra de demonstração de Rafael, requer um modelo compatível e retorna um erro de configuração. As regras cadastradas continuam disponíveis para revisão em **Regras de EPI**.

## Fluxo da inspeção

Para implementar o firmware, consulte o [guia detalhado de integração do ESP32-S3](docs/esp32-integration.md), que traz a ordem das chamadas, headers, payloads, tópicos MQTT e recuperação de falhas.

1. O ESP envia `POST /api/devices/{device_id}/heartbeat` com `X-Device-Key`. O heartbeat registra/atualiza o dispositivo e publica `safebox/{device_id}/status`.
2. O ESP envia `POST /api/inspections` com `{ "device_id": "safebox-01", "nfc_id": "ABC123" }` e `X-Device-Key`. A API localiza colaborador ativo e a regra mais específica (função + setor, depois função ou setor), registra uma inspeção `pending` e devolve `inspection_id`.
3. O ESP envia bytes JPEG para `POST /api/inspections/{id}/image`, com `Content-Type: image/jpeg` e `X-Device-Key`. O limite padrão é 5 MiB (`MAX_IMAGE_BYTES`). A API valida o JPEG, chama `VisionProvider.analyze`, salva detecções e calcula EPIs ausentes. Só o backend define `compliant` ou `non_compliant`.
4. O resultado persiste no SQLite antes da publicação MQTT no tópico `safebox/{device_id}/inspection/result`. O payload contém `inspection_id`, `status`, `missing_ppe` e `annotated_image_url` (ou `null`). Falha do broker é registrada em log e não apaga a inspeção.
5. Se houver imagem anotada, o ESP pode fazer `GET /api/inspections/{id}/image/annotated` com `X-Device-Key`. A resposta é `image/jpeg`. A ausência ou expiração da imagem retorna 404 e não altera o resultado.

## Área de desenvolvimento

O menu **Desenvolvimento** está sempre disponível para administradores autenticados:

- `/dev`: saúde do backend, SQLite, MQTT e VisionProvider; dispositivos, inspeção e atividade recente. Atualiza a cada 5 segundos.
- `/dev/images`: galeria dos JPEGs realmente enviados à API, comparação entre original e anotado, resolução, tamanho, detecções e bounding boxes. Também aceita um JPEG local para executar apenas o VisionProvider.
- `/dev/mqtt`: conexão com o broker, buffer de mensagens em `safebox/#`, payload formatado e publicação manual. Atualiza a cada 2 segundos.
- `/dev/inspection`: cria e envia uma inspeção pelo navegador usando `POST /api/inspections` e `POST /api/inspections/{id}/image`, as mesmas rotas usadas pelo ESP. O JWT administrativo autoriza essas duas rotas; o ESP usa `X-Device-Key`.

As APIs `/api/dev/*` exigem JWT administrativo. O buffer MQTT mantém até `DEV_MQTT_LOG_LIMIT` mensagens em memória (padrão: 200). Os JPEGs de debug ficam em `data/debug-images/` por até `DEV_IMAGE_RETENTION_MINUTES` minutos (padrão: 10) e limitados a `DEV_MAX_IMAGES` capturas (padrão: 20). A limpeza ocorre em novas capturas e consultas. `DELETE /api/dev/images` limpa somente esse buffer de imagens; inspeções e detecções no banco permanecem.

Rotas administrativas (listas, CRUD, dashboard e desenvolvimento) exigem `Authorization: Bearer <JWT>`. `POST /api/auth/login` fornece o token. A consulta NFC e os detalhes/imagem da inspeção aceitam JWT ou chave do dispositivo. A criação e o upload da inspeção aceitam a chave do ESP ou o JWT administrativo para os testes pelo navegador. O heartbeat exige a chave. O dashboard mostra o estado online se o último heartbeat ocorreu nos últimos `DEVICE_ONLINE_SECONDS` (padrão: 120 s).

Há uma única inspeção `pending` ou `processing` por dispositivo, protegida por índice parcial no SQLite. Um segundo início recebe HTTP 409 enquanto ela estiver ativa. Após um upload inválido, o dispositivo pode reenviar a foto dentro dos 120 segundos da criação. Ao consultar ou tentar usar uma pendência expirada, a API registra `error` e libera a estação. Falhas de visão ou análises interrompidas por reinício também ficam no histórico como `error`.

## Simulador do ESP

Com Python 3.12, instale as dependências e rode:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
.venv/bin/python scripts/simulate_esp.py --key SUA_DEVICE_KEY
```

O script envia heartbeat, cria inspeção com NFC `ABC123`, gera um JPEG, envia a imagem, mostra o JSON e salva `annotated-simulation.jpg` se disponível. Use `--image foto.jpg` para uma foto própria, `--nfc DEF456`, `--device safebox-01`, `--url http://HOST:8000` e `--output resultado.jpg` para personalizar. Com `--mqtt`, ele também se inscreve antes do upload e mostra a mensagem recebida; `--mqtt-host` e `--mqtt-port` configuram o broker.

Com a IA real (padrão no Compose), o resultado depende da foto enviada; a imagem de exemplo sem `--image` não tem pessoa nem EPI, então sai **não conforme**. Com o mock (`VISION_PROVIDER=mock`), ele detecta `helmet,vest` por padrão, logo Lucas fica **não conforme** por falta de `glasses`; para testar conformidade, defina `MOCK_DETECTED_PPE=helmet,vest,glasses`.

Para testar com detecções simuladas, suba o broker e o aplicativo com `VISION_PROVIDER=mock`.

```bash
docker compose up -d mosquitto
VISION_PROVIDER=mock docker compose up -d --build --no-deps app
```


## Desenvolvimento sem Docker

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
PYTHONPATH=backend SEED_DEMO=true .venv/bin/uvicorn app.main:app --reload
```

Se usar o Mosquitto do Compose, exporte também `MQTT_USERNAME` e `MQTT_PASSWORD` (os mesmos do `.env`); sem eles o backend conecta como anônimo, que só pode ler, e os resultados não são publicados.

Em outro terminal:

```bash
cd frontend
npm ci
npm run dev
```

Vite serve em `http://localhost:5173` e encaminha `/api` para a API local. Para testar:

```bash
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
cd frontend && npm run build
```

## IA real (safebox-ia)

O modelo YOLO do repositório [safebox-ia](https://github.com/SafeBox-Epi/safebox-ia) roda no serviço `vision` do Compose, separado do app: a imagem do app continua leve e o PyTorch (CPU) fica só no container da IA. O backend envia o JPEG para `POST /analyze` do serviço e recebe as detecções; o `HttpVisionProvider` converte as classes para os rótulos das regras (`goggles` vira `glasses`; `person` é registrado, mas não é EPI) e desenha a imagem anotada. A conformidade continua sendo decidida apenas pelo backend.

O `safebox-ia` é um submódulo git em `safebox-ia/`, fixado num commit específico: a versão do modelo acompanha a versão do sistema web. No Docker Compose a IA real é o padrão, sem configuração extra. O mock continua sendo o padrão do backend fora do Docker e nos testes automatizados.

Para atualizar o modelo para a versão mais recente do `safebox-ia`:

```bash
git submodule update --remote safebox-ia
git add safebox-ia && git commit -m "chore: atualiza safebox-ia"
docker compose up -d --build
```

Se o serviço estiver fora, o upload retorna 502 e a inspeção fica com status `error` (o dispositivo fica livre para nova tentativa). `VISION_URL` (padrão `http://vision:8001`) e `VISION_TIMEOUT_SECONDS` (padrão 30) configuram a chamada. O modelo detecta capacete, colete, máscara e óculos; luvas e botas ainda não são detectadas, então regras que as exigem resultam sempre em não conforme.

## Substituir o modelo de visão

O `YoloVisionProvider` envia o JPEG ao `POST /analyze` de `safebox-ia`, traduz `goggles` para a chave `glasses` e gera o JPEG anotado. O backend decide a conformidade a partir da regra do colaborador. Enquadre somente a pessoa identificada, já que a regra é aplicada às detecções no quadro inteiro. Para executar a API fora do Docker com a IA em execução, defina `VISION_PROVIDER=yolo` e `VISION_URL` apontando para o serviço (por exemplo, `http://127.0.0.1:8000` para a API independente).

## Limitações atuais

### Estação no navegador

Abra `/station` após entrar no painel. Selecione o ESP online, digite um crachá cadastrado, posicione-se na prévia e clique em **Estou pronto**. Após três segundos, o ESP captura e envia uma foto. A página exibe o resultado da análise e retorna ao início após 20 segundos. A prévia dura no máximo 30 segundos. O leitor físico inicia uma inspeção diretamente na estação. Essas inspeções ficam disponíveis no histórico do painel.

As sessões da estação são temporárias em RAM e exigem um único worker. Reiniciar o servidor perde sessões em andamento. Uma falha de conexão pode exigir reiniciar o posicionamento; se a captura já foi solicitada, confira o histórico antes de repetir.

### Outras limitações

- Autenticação tem apenas uma conta administrativa vinda do ambiente, sem recuperação de senha ou permissões por usuário.
- O backend mantém uma conexão MQTT persistente e publica em *best effort*: com o broker fora, a publicação falha na hora (sem bloquear a API) e não há fila para reenviar. O estado final permanece consultável por HTTP.
- A limpeza das imagens anotadas e de debug ocorre em novos uploads e consultas; não há tarefa periódica. `IMAGE_RETENTION_MINUTES` controla a imagem da inspeção, enquanto `DEV_IMAGE_RETENTION_MINUTES` controla as cópias de diagnóstico. Consultas expiradas retornam 404.
- O histórico da API limita listagens a 500 inspeções; não há paginação avançada ou migrations. Alterações futuras no esquema SQLite precisarão de migração manual.
- O Compose expõe HTTP e MQTT sem TLS (leitura MQTT anônima), adequados apenas a desenvolvimento/rede controlada. Para produção, configure proxy HTTPS e acesso restrito ao broker.
- `MockVisionProvider` (padrão fora do Docker e nos testes) retorna detecções configuradas e desenha caixas ilustrativas; para análise real, use a IA (seção acima).
