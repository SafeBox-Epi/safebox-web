# SafeBox na ESP32-S3 CAM N16R8 / OV5640

Firmware Arduino em `SafeBoxS3/SafeBoxS3.ino`. Alvo validado por compilação:
ESP32 core 3.3.12, ArduinoJson 7.4.2 e PubSubClient 2.8. Hardware: 16 MB Flash,
8 MB OPI PSRAM, USB UART. Os pinos da câmera correspondem ao perfil ESP32S3_EYE
usado no teste inicial desta placa; isso não certifica as tensões da placa.

## Preparar

1. Inicie a API e o broker na raiz com `docker compose up -d --build`.
2. Instale **esp32 por Espressif Systems 3.3.12**, **ArduinoJson 7.4.2** e
   **PubSubClient 2.8** no Arduino IDE. `esp_camera` já vem no pacote ESP32.
3. Copie `SafeBoxS3/config.example.h` para `SafeBoxS3/config.h`.
4. Preencha Wi-Fi 2,4 GHz, IP do computador em `API_BASE_URL` e `MQTT_HOST`,
   e a mesma `DEVICE_KEY` do `.env`. O IP 192.168.100.26 é apenas o IP local
   observado durante a instalação; pode mudar. Não use o IP da própria câmera.
5. Abra `SafeBoxS3/SafeBoxS3.ino` e selecione:

| Opção | Valor |
| --- | --- |
| Board | ESP32S3 Dev Module |
| Flash Size | 16MB |
| PSRAM | OPI PSRAM |
| USB CDC On Boot | Disabled |
| Partition Scheme | 16M Flash (3MB APP/9.9MB FATFS) |
| Upload Speed | 115200 |
| Porta | USB UART, normalmente /dev/ttyACM0 |

Pelo terminal, com Arduino CLI instalado e as mesmas dependências:

```bash
arduino-cli lib install 'ArduinoJson@7.4.2' 'PubSubClient@2.8'
scripts/firmware.sh compile
scripts/firmware.sh upload /dev/ttyACM0
scripts/firmware.sh monitor /dev/ttyACM0
```

O script também encontra o CLI local em `.tools/arduino-cli`. Feche o Monitor
Serial do IDE antes de usar a porta pelo terminal. Upload substitui o programa
CameraWebServer: a prévia agora fica no painel SafeBox, sem página pública no IP do ESP.

## Testar sem NFC ou display

Monitor Serial: **115200**, final de linha **Nova linha**. O firmware envia
heartbeat a cada 30 s e se inscreve no MQTT. No painel `/devices`, o dispositivo
aparece online. Com `SEED_DEMO=true`, envie `ABC123` pelo Monitor Serial para
representar o crachá de Lucas. Isto é entrada manual, não uma leitura NFC real.

- `heartbeat`: verifica a API e registra o dispositivo.
- `status`: consulta a última inspeção, cujo ID fica salvo na NVS.
- `ABC123` (ou outro crachá cadastrado): captura e envia uma inspeção.

A câmera é inicializada ao receber um crachá ou uma solicitação de prévia,
sempre com `CAMERA_ENABLED=true`.
O template deixa `false` para permitir testar comunicação primeiro. VGA,
qualidade JPEG 20, um framebuffer em PSRAM, descarte da primeira exposição.
O JPEG é copiado para PSRAM e o driver é encerrado antes do HTTP. Não há vídeo
contínuo. O resultado aparece no Monitor Serial e no painel em `/inspections`;
o JPEG recebido pode ser visto em `/dev/images`.

**O mock não reconhece EPI:** o resultado depende de `MOCK_DETECTED_PPE`, não do
conteúdo da foto. O leitor NFC e o display precisam de seus modelos/pinos para
uma implementação posterior; não são simulados como hardware funcional.

## Aquecimento ainda não resolvido

A OV5640 deste conjunto apresentou calor desconfortável ao toque. Captura sob
demanda é redução de atividade, não correção comprovada. `esp_camera_deinit()`
libera o driver e o clock, mas não garante cortar a alimentação da câmera.
`CAMERA_ENABLED=false` também não desliga eletricamente um módulo conectado.
Para testes sem câmera, retire-a fisicamente **com o USB desconectado**.
Não mantenha o sensor ligado se o aquecimento intenso voltar. Validar temperatura
e alimentação exige medição; qualidade JPEG menor não certifica operação segura.

## Recuperação

Antes de cada captura, o ESP consulta
`GET /api/devices/{device_id}/active-inspection`. Se houver `pending`, só retoma
com o mesmo crachá. Se estiver `processing`, apenas consulta o resultado. Isso
recupera inclusive a perda da resposta de criação, sem abrir nova inspeção.
Falhas de captura não criam registros novos. Falha de upload mantém o ID; envie
`status` ou reenvie o mesmo crachá para consultar e, se pendente, capturar novamente.
Não há retry automático do POST nem repetição automática da câmera.

MQTT é opcional para concluir a operação: a resposta HTTP é suficiente. Resultados
MQTT de outro ID são ignorados e resultados finais repetidos são suprimidos.
As chamadas HTTP são síncronas, com timeout de 60 s; o intervalo de heartbeat pode
se estender durante uma operação. Inspeções presas em `processing` após falha do
servidor ainda requerem investigação administrativa; não são canceladas pelo ESP.

Credenciais locais: `.env` e `config.h` são ignorados pelo Git; o Docker também
exclui firmware e ferramentas do contexto. Use HTTP/MQTT apenas na rede local
controlada. Para identificar o IP atual do computador: `ip -4 route get 1.1.1.1`
(campo `src`).

## Prévia no painel

Em **Dispositivos**, clique em **Iniciar prévia** na estação com firmware atualizado.
O botão só aparece após um heartbeat anunciar `preview_supported=true`.
A sessão dura até 30 segundos, atualiza por JPEGs com alvo de até 10 quadros por segundo
(QVGA 320×240, taxa real depende do Wi-Fi/servidor) e pode ser parada pelo botão. Usa dois buffers e prioriza o quadro mais recente. As inspeções continuam em VGA.
A orientação foi girada em 180° em relação à primeira versão, na câmera, tanto
para prévia quanto para inspeção.
Sair da página/ocultar a aba solicita parada; se o navegador fechar abruptamente,
a sessão expira no servidor e o firmware também limita sua duração. Uma operação
HTTP em andamento pode atrasar a parada em alguns segundos.

A prévia usa o backend como intermediário e exige login administrativo. O ESP
consulta `/api/devices/{id}/preview-command` com a chave do dispositivo e envia
JPEGs somente durante a sessão solicitada. Nenhuma porta HTTP é aberta no ESP,
não se transmite DEVICE_KEY ao navegador e não se fazem requests a IPs arbitrários.
Apenas o último frame fica em RAM; não vira inspeção nem arquivo de debug. Frames
com mais de 3 segundos deixam de ser mostrados. O serviço usa um único worker;
para múltiplos workers, substituir o armazenamento em RAM por um compartilhado.

Ao ler um crachá, o firmware encerra a prévia antes de inspecionar. A API também
cancela a sessão quando uma inspeção é criada e impede abrir uma prévia enquanto
há inspeção pendente/processando. Continua necessária a avaliação do aquecimento.
