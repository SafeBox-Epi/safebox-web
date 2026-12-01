# Integração do firmware ESP32-S3

Este guia descreve o contrato atualmente implementado entre um SafeBox físico e o aplicativo. O ESP32-S3 lê o NFC, captura um JPEG, envia dados por HTTP e recebe o resultado por HTTP e MQTT. O backend identifica o colaborador, aplica a regra de EPI e decide a conformidade. O firmware não precisa executar visão computacional nem calcular EPIs ausentes.

## Endereços, identificação e configuração

| Item | Valor no ambiente de desenvolvimento | Uso no firmware |
| --- | --- | --- |
| API HTTP | `http://IP_DO_SERVIDOR:8000` | Heartbeat, inspeção, upload e imagem anotada |
| Broker MQTT | `IP_DO_SERVIDOR:1883` | Receber o resultado da inspeção |
| `device_id` de exemplo | `safebox-01` | Mesmo valor nas rotas, no JSON e no tópico MQTT |
| NFC de exemplo | `ABC123` | UID do crachá em hexadecimal maiúsculo, sem separadores (ex.: `04A31B2C`) |
| Chave de dispositivo | Valor de `DEVICE_KEY` no `.env` | Header `X-Device-Key` nas chamadas HTTP do ESP |

`IP_DO_SERVIDOR` é o IP alcançável pelo ESP na rede local. Não use `localhost` nem `mosquitto` no firmware: `localhost` aponta para o próprio ESP, e `mosquitto` é o nome do serviço dentro da rede Docker. Se `APP_PORT` ou `MQTT_PUBLIC_PORT` forem alterados, use as portas publicadas no host. A instalação local usada nos testes deste repositório também pode estar com HTTP na porta `18000`; confira o `.env` do ambiente.

O Mosquitto do Compose aceita o ESP **sem credenciais, apenas para leitura** de `safebox/#`; somente o backend, autenticado com `MQTT_USERNAME`/`MQTT_PASSWORD`, publica. Publicações anônimas são descartadas pelo broker, então nenhum host da rede consegue forjar um resultado. Não há TLS. A API exige `X-Device-Key` nas rotas usadas pelo ESP. A chave inicial de exemplo é `change-device-key`, mas use o valor configurado no deploy. Atualmente essa chave é **global**, compartilhada pelos dispositivos; não existe cadastro de chave individual. Mantenha HTTP e MQTT em uma rede controlada enquanto não houver proxy HTTPS e proteção do broker.

O administrador deve cadastrar ou ativar o colaborador e sua regra de EPI antes de usar o crachá. Com `SEED_DEMO=true`, o projeto cria `safebox-01`, Lucas (`ABC123`) e outros dados de exemplo. O heartbeat cadastra automaticamente um `device_id` ainda desconhecido.

## Visão do fluxo

```mermaid
sequenceDiagram
    participant ESP as ESP32-S3
    participant API as FastAPI
    participant MQTT as Mosquitto
    ESP->>MQTT: Conectar e assinar safebox/{device_id}/inspection/result
    ESP->>API: POST /api/devices/{device_id}/heartbeat
    API->>MQTT: Publicar safebox/{device_id}/status
    ESP->>ESP: Ler NFC e capturar JPEG
    ESP->>API: POST /api/inspections (device_id, nfc_id)
    API-->>ESP: 201 inspection_id, employee, required_ppe
    ESP->>API: POST /api/inspections/{id}/image (bytes JPEG)
    API->>API: Detectar, aplicar regra e salvar resultado
    API->>MQTT: Publicar safebox/{device_id}/inspection/result
    MQTT-->>ESP: Resultado JSON
    API-->>ESP: Resultado completo em JSON
    opt Há imagem anotada e o display precisa dela
        ESP->>API: GET /api/inspections/{id}/image/annotated
        API-->>ESP: Bytes JPEG
    end
```

O MQTT pode entregar o resultado **antes** da resposta HTTP do upload. Use `inspection_id` para associar as respostas e evitar mostrar o mesmo resultado duas vezes. A resposta HTTP e `GET /api/inspections/{id}` permitem recuperar o estado caso a mensagem MQTT seja perdida. As mensagens MQTT não são retidas pelo broker nesta implementação.

## 1. Inicialização e heartbeat

Após conectar o Wi-Fi, conecte ao MQTT e assine `safebox/{device_id}/inspection/result`. Em seguida, envie um heartbeat ao iniciar e periodicamente enquanto o dispositivo estiver ligado. Um intervalo de **30 segundos** é adequado para o limite padrão de `DEVICE_ONLINE_SECONDS=120`; após esse tempo sem heartbeat, o painel mostra o dispositivo como offline.

**Quem chama:** ESP. **Quando:** na inicialização e no intervalo de heartbeat.

```http
POST /api/devices/safebox-01/heartbeat HTTP/1.1
Host: IP_DO_SERVIDOR:8000
X-Device-Key: SUA_DEVICE_KEY
Content-Type: application/json

{"name":"SafeBox 01"}
```

O corpo pode ser `{}`; `name` é opcional e, quando enviado, atualiza o nome exibido no painel. A resposta é HTTP `200` com `id`, `device_id`, `name`, `last_seen`, `status` e `created_at`. Datas da API são ISO 8601 em UTC com sufixo `Z`. O backend grava `last_seen` e publica:

```text
Tópico: safebox/safebox-01/status
Payload: {"device_id":"safebox-01","status":"online"}
```

Esse tópico é **publicado pelo backend** após o heartbeat HTTP. Publicar manualmente em `status` pelo ESP não atualiza `last_seen` no banco.

## 2. Leitura NFC e criação da inspeção

Ao ler um crachá, envie o UID como `nfc_id` na **forma canônica: hexadecimal maiúsculo, sem separadores** (`04A31B2C`). O backend tolera minúsculas, espaços, `:` e `-` (`04:a3:1b:2c` vira `04A31B2C`) no cadastro, nas consultas e na criação, e sempre devolve a forma canônica, inclusive em `employee.nfc_id` da recuperação. Representações decimais do UID não são convertidas e resultam em `404`. O backend verifica se o colaborador existe e está ativo, escolhe a regra de EPI aplicável à função e/ou setor e salva a inspeção como `pending`. A rota não recebe imagem.

**Quem chama:** ESP. **Quando:** uma vez após cada leitura NFC que deve iniciar uma inspeção.

```http
POST /api/inspections HTTP/1.1
Host: IP_DO_SERVIDOR:8000
X-Device-Key: SUA_DEVICE_KEY
Content-Type: application/json

{"device_id":"safebox-01","nfc_id":"ABC123"}
```

Resposta HTTP `201`:

```json
{
  "inspection_id": 123,
  "employee": {"id": 5, "name": "Lucas"},
  "required_ppe": ["helmet", "vest", "glasses"]
}
```

Guarde `inspection_id` até o fim do ciclo. Use-o no upload, na leitura do resultado e no download opcional da imagem. Há no máximo **uma inspeção `pending` ou `processing` por dispositivo**; uma nova tentativa enquanto a anterior está aberta retorna HTTP `409`.

Consulta opcional antes de criar a inspeção: `GET /api/employees/nfc/{nfc_id}` com `X-Device-Key` devolve os dados do colaborador ou `404`. Essa consulta não é necessária para o fluxo e não substitui a validação feita por `POST /api/inspections`.

## 3. Captura e upload do JPEG

Capture um JPEG e envie os **bytes brutos** no corpo HTTP. Não envie JSON, Base64, URL ou `multipart/form-data`. O limite padrão definido no backend é **5 MiB**; use uma resolução e qualidade que caibam nesse limite e na memória do ESP.

**Quem chama:** ESP. **Quando:** depois de obter `inspection_id` e capturar a imagem.

```http
POST /api/inspections/123/image HTTP/1.1
Host: IP_DO_SERVIDOR:8000
X-Device-Key: SUA_DEVICE_KEY
Content-Type: image/jpeg
Content-Length: NUMERO_DE_BYTES

[bytes binários do JPEG]
```

Envie exatamente o buffer produzido pela câmera e seu tamanho real. O servidor verifica o tipo, o início/fim do arquivo e a integridade do JPEG. Ele marca a inspeção como `processing`, chama o `VisionProvider`, salva detecções e compara os rótulos encontrados com `required_ppe`. O provedor detecta objetos; **a decisão de conformidade é do backend**.

Resposta HTTP `200` (campos principais; os objetos `employee` e `device` também vêm completos):

```json
{
  "id": 123,
  "status": "non_compliant",
  "required_ppe": ["helmet", "vest", "glasses"],
  "detected_ppe": ["helmet", "vest"],
  "missing_ppe": ["glasses"],
  "processing_time_ms": 115,
  "error": null,
  "detections": [
    {"label": "helmet", "confidence": 0.96, "bbox": [110, 32, 240, 178]},
    {"label": "vest", "confidence": 0.91, "bbox": [85, 180, 300, 440]}
  ],
  "annotated_image_url": "/api/inspections/123/image/annotated"
}
```

`bbox` contém `[x1, y1, x2, y2]` em pixels da imagem. `confidence` varia de `0` a `1`. Os estados finais são `compliant`, `non_compliant` ou `error`. A resposta também contém `timestamp`, `employee` e `device`. O `MockVisionProvider` usa uma lista configurada em `MOCK_DETECTED_PPE` e **não analisa EPIs reais**; não use sua saída para validar a precisão da câmera ou do modelo.

## 4. Recebimento do resultado MQTT

O backend publica depois de salvar o resultado no SQLite:

```text
Tópico: safebox/{device_id}/inspection/result
Exemplo: safebox/safebox-01/inspection/result
QoS de publicação: 1
Retain: não
```

Payload:

```json
{
  "inspection_id": 123,
  "status": "non_compliant",
  "missing_ppe": ["glasses"],
  "annotated_image_url": "/api/inspections/123/image/annotated"
}
```

Se não houver imagem anotada, `annotated_image_url` será `null`. Em falha de análise, o backend publica `status: "error"`, `missing_ppe: []` e URL `null`. `inspection_id` deve ser comparado com a inspeção atual antes de acionar LEDs, buzzer ou display. Mensagens QoS 1 podem ser repetidas; trate o mesmo `inspection_id` de forma idempotente.

O ESP **não precisa publicar mensagens MQTT** no fluxo atual. Em especial, `safebox/{device_id}/inspection/request` não é consumido pelo backend. O MQTT transporta apenas mensagens JSON pequenas; a câmera e a imagem anotada usam HTTP.

## 5. Consulta e imagem anotada opcionais

Se o upload terminar sem uma resposta HTTP utilizável ou o MQTT cair, consulte `GET /api/inspections/{id}` com `X-Device-Key`. A resposta tem os mesmos campos de inspeção do upload, incluindo o status persistido. Use um intervalo moderado entre consultas; a inspeção normalmente já terminou quando o POST do JPEG retorna.

Quando `annotated_image_url` não for `null` e o display precisar da imagem, faça um `GET` HTTP nesse caminho usando o mesmo host e `X-Device-Key`. Exemplo:

```http
GET /api/inspections/123/image/annotated HTTP/1.1
Host: IP_DO_SERVIDOR:8000
X-Device-Key: SUA_DEVICE_KEY
```

A resposta é `Content-Type: image/jpeg` com **bytes JPEG**, não JSON nem Base64. O caminho recebido no JSON é relativo: prefixe `http://IP_DO_SERVIDOR:PORTA`. A imagem é opcional e expira; o padrão é `IMAGE_RETENTION_MINUTES=5`. Se vier `404`, mostre o resultado textual normalmente. O JPEG original não é disponibilizado ao ESP por essa rota. A área administrativa de desenvolvimento mantém cópias de diagnóstico por tempo limitado, separadamente.

## Estados e erros que o firmware deve tratar

| Situação | Resposta / estado | Ação sugerida no ESP |
| --- | --- | --- |
| Chave ausente ou incorreta | HTTP `401` | Verificar `DEVICE_KEY`; não repetir em laço rápido. |
| NFC desconhecido | HTTP `404` ao criar | Informar crachá não cadastrado; não capturar imagem. |
| Colaborador inativo ou sem regra | HTTP `409` ao criar | Informar indisponibilidade; cadastro/regra são corrigidos no painel. |
| Dispositivo desconhecido | HTTP `404` ao criar | Enviar heartbeat e tentar criar novamente. |
| Outra inspeção pendente ou em processamento | HTTP `409` ao criar | Aguardar ou resolver a inspeção anterior; evitar criar outra em paralelo. |
| `Content-Type` diferente de `image/jpeg` | HTTP `415` no upload | Corrigir o header e reenviar ao mesmo ID pendente. |
| JPEG incompleto ou inválido | HTTP `422` no upload | Capturar novamente e reenviar ao mesmo ID pendente. Inclui quadros com SOI/EOI íntegros cuja varredura terminou antes do fim (faixa inferior cinza uniforme). |
| JPEG acima do limite | HTTP `413` no upload | Reduzir resolução/qualidade e reenviar ao mesmo ID pendente. |
| Upload interrompido | HTTP `400` ou falha de rede | Consultar o ID; se ainda `pending`, reenviar a imagem. |
| Upload repetido após processamento | HTTP `409` | Consultar o ID para obter o resultado já salvo. |
| VisionProvider falhou | HTTP `502`; inspeção `error` | Mostrar erro; o estado foi salvo e uma nova inspeção pode ser iniciada. |
| Imagem anotada ausente ou expirada | HTTP `404` no GET | Continuar com o resultado textual. |
| MQTT indisponível | HTTP do upload pode retornar `200` | Usar a resposta HTTP ou consultar o ID; o resultado permanece salvo. |

Uma inspeção pode passar por `pending` → `processing` → `compliant`/`non_compliant` ou `error`. As mensagens de erro HTTP são JSON com o campo `detail`. Outros erros `5xx` também podem indicar indisponibilidade do backend ou banco; nesse caso, preserve o `inspection_id` conhecido e consulte o estado antes de decidir se pode repetir a etapa.

**Recuperação de inspeção ativa:** `GET /api/devices/{device_id}/active-inspection`,
com `X-Device-Key` ou JWT administrativo, retorna a inspeção completa em `pending`
ou `processing`; retorna JSON `null` quando não há nenhuma e `404` para dispositivo
inexistente. Consulte antes de repetir a criação quando sua resposta for perdida.
Confira `employee.nfc_id` antes de associar uma nova captura à inspeção recuperada.
A chave de dispositivo continua global, com o mesmo escopo das demais rotas do ESP.

A criação direta usa o índice de inspeção ativa por dispositivo e a consulta de
recuperação para retomar o ciclo. Após 120 segundos sem receber o JPEG, a próxima
consulta ou tentativa de inspeção registra a pendência como `error` e libera o
dispositivo. Ao reiniciar, o backend registra análises interrompidas como `error`.

Implementação Arduino: consulte [firmware/README.md](../firmware/README.md).

## Referência de implementação e teste

Sequência recomendada no firmware, independentemente de usar ESP-IDF ou Arduino:

1. Conectar ao Wi-Fi; usar o IP/porta do host para API e broker.
2. Conectar ao MQTT e assinar `safebox/{device_id}/inspection/result`; restabelecer a assinatura após reconexão.
3. Enviar heartbeat na inicialização e a cada 30 segundos, inclusive entre inspeções.
4. Ao ler um NFC, criar a inspeção e guardar `inspection_id`.
5. Capturar JPEG, enviar o buffer bruto com `Content-Type: image/jpeg` e aguardar a resposta. Configure um tempo limite de upload que comporte a transferência e a análise.
6. Aplicar o resultado recebido por HTTP ou MQTT uma vez por `inspection_id`; usar `GET /api/inspections/{id}` se a resposta se perder.
7. Baixar a imagem anotada somente se a URL existir e o display for exibi-la.

Para testar cada chamada manualmente em um terminal, assine primeiro `safebox/#` no MQTTX e ajuste host e chave:

```bash
export SAFEBOX_API=http://localhost:8000
export SAFEBOX_KEY=change-device-key

curl -i -X POST "$SAFEBOX_API/api/devices/safebox-01/heartbeat" \
  -H "X-Device-Key: $SAFEBOX_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"name":"SafeBox 01"}'

curl -i -X POST "$SAFEBOX_API/api/inspections" \
  -H "X-Device-Key: $SAFEBOX_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"device_id":"safebox-01","nfc_id":"ABC123"}'

# Substitua 123 pelo inspection_id retornado acima e use um JPEG existente.
curl -i -X POST "$SAFEBOX_API/api/inspections/123/image" \
  -H "X-Device-Key: $SAFEBOX_KEY" \
  -H 'Content-Type: image/jpeg' \
  --data-binary @foto.jpg

curl -i "$SAFEBOX_API/api/inspections/123" \
  -H "X-Device-Key: $SAFEBOX_KEY"

curl -f "$SAFEBOX_API/api/inspections/123/image/annotated" \
  -H "X-Device-Key: $SAFEBOX_KEY" \
  -o anotada.jpg
```

Se `annotated_image_url` vier `null`, pule o último comando. Para reproduzir o fluxo inteiro sem preparar `foto.jpg`, execute o simulador na raiz do repositório:

```bash
.venv/bin/python scripts/simulate_esp.py \
  --url http://localhost:8000 \
  --device safebox-01 \
  --nfc ABC123 \
  --key change-device-key \
  --mqtt
```

Adapte `--url`, `--key` e `--mqtt-host` ao ambiente. `--image foto.jpg` envia um JPEG real em vez da imagem de exemplo. O dashboard oferece `/dev` para verificar conexão, `/dev/images` para conferir o JPEG recebido e `/dev/mqtt` para inspecionar mensagens. A documentação interativa da API está em `/docs`.


## Prévia para a estação web

O heartbeat aceita `preview_supported: true`. Administradores iniciam com
`POST /api/devices/{id}/preview` (retorna `session_id`, `duration_seconds=30`) e
param com `DELETE /api/devices/{id}/preview/{session_id}`. O ESP consulta
`GET /api/devices/{id}/preview-command`, que retorna `null` ou a sessão e
`remaining_ms`, e posta JPEGs em `/api/devices/{id}/preview/{session_id}/frame`.
Upload exige chave de dispositivo; a leitura de frames exige JWT administrativo.
GET sem frame recente retorna 204, sessão expirada retorna 410. DELETE na rota
`preview-command` permite ao dispositivo encerrar sua prévia antes de inspecionar.
As imagens são temporárias em RAM, limitadas a 512 KiB/frame e quatro sessões
simultâneas; não são analisadas nem criam inspeções. Não há renovação automática.

## Estação web `/station`

O navegador autenticado cria `POST /api/station/sessions` com `device_id` e
`nfc_id`, recebe o colaborador, EPIs exigidos e uma prévia. Ao terminar a contagem,
envia `POST /api/station/sessions/{sid}/capture`. O ESP consulta a cada segundo
`POST /api/station/devices/{device_id}/claim` usando sua chave. Após uma falha de
rede na resposta, o firmware pode repetir com `?recover=true`. Ele
inclui `station_session_id` na criação da inspeção para vincular o resultado
à sessão, captura e envia o JPEG normalmente. Também pode informar `inspection_id`
em `POST /api/station/devices/{device_id}/sessions/{sid}/result`.
O navegador consulta `GET /api/station/sessions/{sid}` para exibir o resultado.

Se o `inspection_id` informado ainda estiver `pending` (a foto não chegou à API),
a sessão passa a `error` com a mensagem e o número da inspeção; a página mostra o erro
imediatamente. Iniciar de novo com o mesmo crachá retoma essa inspeção, sem criar outra.

Cancelar antes da captura encerra a prévia sem criar inspeção. Depois da captura
solicitada, sair da página não desfaz uma inspeção já iniciada. As sessões expiram
após 120 segundos e ficam somente em RAM (um worker). Perda de comando ou de
confirmação não dispara outra foto automaticamente: confira o histórico antes de
repetir. O protótipo usa a conta administrativa; uma tela pública definitiva precisa
de autenticação e permissões próprias da estação.
