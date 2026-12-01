# Firmware SafeShot

`SafeShot/SafeShot.ino` é o firmware da estação SafeBox EPI. Ele mostra a câmera
na tela, lê o RC522 e envia o JPEG ao backend para avaliar os EPIs da regra
do colaborador. A mesma câmera também atende a prévia e a captura em
**Estação** no painel. O sketch `SafeBoxS3` contém o protótipo anterior.

## Demonstração de bancada

`SafeShotDemo/SafeShotDemo.ino` é a versão testada na caixa em 25/11. Funciona offline com os UIDs de demonstração do cartão e do chaveiro, prévia em retrato, indicador RGB e buzzer de 3,6 kHz. Para reproduzir o teste, abra esse sketch e use a mesma placa e configuração de PSRAM descritas abaixo.

## Montagem e compilação

| Componente | Ligação na ESP32-S3 CAM N16R8 |
| --- | --- |
| Câmera OV2640 | Conector da placa, JPEG de 320 × 480 em retrato |
| TFT ST7796S | SPI2, SCK 14, MOSI 2, CS 47, DC 41, RESET 42, VCC 5 V, LED 3,3 V, GND comum |
| Leitor RC522 | SPI3, SCK 39, MOSI 40, MISO 21, SDA/CS 1, VCC e RST 3,3 V, GND comum |
| Indicadores | Buzzer no GPIO 20 e LED RGB no GPIO 48 |
| Computador | Porta USB UART via CH343, monitor serial em 115200 |

Selecione a placa **ESP32S3 Dev Module**, **OPI PSRAM** e **USB CDC On Boot
Disabled**. O script usa a tabela de partições padrão de 4 MB da montagem
e mantém a PSRAM de 8 MB habilitada.

Na raiz do projeto:

```bash
arduino-cli core install esp32:esp32@3.3.12
arduino-cli lib install 'LovyanGFX@1.2.34' 'RFID_MFRC522v2@2.0.6' 'ArduinoJson@7.4.2' 'PubSubClient@2.8'
cp firmware/SafeShot/config.example.h firmware/SafeShot/config.h
```

Preencha `config.h` com o Wi-Fi de 2,4 GHz, o IP do computador na rede local,
as portas HTTP e MQTT do Compose e a mesma `DEVICE_KEY` do `.env`. Esse arquivo
é local e ignorado pelo Git. Inicie o Compose e passe ao script a porta
mostrada pelo `arduino-cli board list`.

```bash
docker compose up -d --build
scripts/firmware.sh compile
scripts/firmware.sh upload /dev/cu.usbmodem5C4C2040601
scripts/firmware.sh monitor /dev/cu.usbmodem5C4C2040601
```

No Linux, a porta padrão do script é `/dev/ttyACM0`. O script usa
`ARDUINO_CLI` quando definido e também encontra o CLI local preparado em
`~/.local/share/micro-project/esp32`.

## Validar a estação

1. Confira **Dispositivos** no painel. O primeiro heartbeat é enviado ao conectar
   o Wi-Fi e se repete a cada 30 segundos.
2. Aproxime o crachá e cadastre no painel o UID hexadecimal que aparece como
   `NFC: UID=...` no serial. Associe o colaborador ativo a uma regra de EPI.
3. Retire e reaproxime o crachá. Use a prévia em tela cheia e o checklist para
   se posicionar. O ESP captura após três segundos. Em seguida, o checklist
   marca os EPIs detectados e destaca os que faltaram na detecção. O resultado
   fica na tela por oito segundos e também aparece nos indicadores e em
   **Inspeções**. Uma tag mantida junto ao leitor gera uma única leitura.
4. Para testar a câmera pela web, abra **Estação**, escolha o dispositivo e
   informe o crachá de um colaborador ativo. Aguarde a prévia e acione a captura.

Com final de linha **Nova linha** no monitor serial, use `inspect ABC123` para
disparar com o crachá de demonstração, `heartbeat` para verificar a API e
`status` para consultar a última inspeção. Os atalhos locais `r`, `+`, `-`,
`b` e `0` a `3` ajustam a rotação, o brilho e testam buzzer e LED.

Uma falha de captura ou envio pode deixar a inspeção pendente. Ao reaproximar
o mesmo crachá, o firmware consulta a inspeção aberta e reaproveita seu ID.
O resultado retorna por HTTP e MQTT. O firmware consulta a API quando precisa
recuperá-lo. O [guia de integração](../docs/esp32-integration.md) detalha as rotas.
