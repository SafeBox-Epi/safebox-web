# Plano de arquitetura do firmware SafeBoxS3

Este documento descreve a arquitetura planejada para o firmware da estação
(ESP32-S3 CAM N16R8 / OV5640). É um plano: o código atual ainda é o arquivo único
`firmware/SafeBoxS3/SafeBoxS3.ino`. O contrato com a web está em
[esp32-integration.md](esp32-integration.md).

## Contexto e objetivo

O firmware precisa ficar pronto antes de todos os componentes e do circuito
existirem. Hoje só a placa, a câmera e o Wi-Fi são reais; o crachá é digitado no
Monitor Serial e o resultado sai por `Serial.printf`. Leitor NFC, display, LED e
buzzer ainda não têm modelo nem pinos definidos.

Objetivos:

- Código completo e modular: trocar um componente não exige mexer na lógica.
- Parametrizado: pinos, drivers, tempos e rede ficam em arquivos de configuração.
- Roda hoje na placa atual, com os componentes ausentes simulados.
- Lógica testável no PC, sem placa.
- Simples: um `loop()` único, poucas interfaces, sem camadas além do necessário.

## Princípios

1. **A lógica não conhece hardware.** A máquina de estados fala com interfaces
   pequenas; cada componente tem um driver real e um simulado.
2. **Troca por configuração, em tempo de compilação.** Um `#define` em `board.h`
   escolhe o driver; só o escolhido entra no binário. Sem fábrica dinâmica.
3. **Saídas como estados, não como comandos.** A lógica diz "mostre não conforme";
   cada driver de saída (display, LED, buzzer, Serial) decide como representar.
4. **O padrão é o que funciona hoje.** A configuração inicial usa os drivers
   simulados, e o comportamento é o do firmware atual.

## Organização dos arquivos

```text
firmware/SafeBoxS3/
  SafeBoxS3.ino          só setup() e loop(): monta as peças e roda
  config.h               segredos e rede; fora do Git (modelo em config.example.h)
  board.h                hardware: driver de cada componente e seus pinos
  settings.h             comportamento: tempos, debounce, timeouts, câmera
  src/
    core/                C++ puro, sem dependência do Arduino
      Station.{h,cpp}    máquina de estados do ciclo de inspeção
      BadgeFilter.h      debounce e espera pela retirada do cartão
      Uid.h              formatação do UID (hexadecimal maiúsculo, sem separadores)
    hal/                 interfaces
      BadgeReader.h      há crachá? qual UID?
      Camera.h           capturar JPEG; prévia
      Feedback.h         mostrar um estado ao usuário
      Backend.h          chamadas da API e resultado por MQTT
    drivers/
      nfc_serial         crachá digitado no Monitor Serial (comportamento atual)
      nfc_pn532          PN532 por I2C
      nfc_rc522          RC522 por SPI
      feedback_serial    Serial.printf (comportamento atual)
      feedback_oled      display SSD1306
      feedback_led_buzzer
      camera_ov5640      código atual da câmera
    net/
      ApiClient          HTTP (o request() atual, isolado)
      ResultListener     MQTT
  test/                  testes da lógica no PC, com drivers simulados
```

O Arduino compila recursivamente tudo que está em `src/`, então a estrutura
funciona com o `arduino-cli` e o `scripts/firmware.sh` atuais.

## Configuração

Três arquivos, separados pelo motivo da mudança:

| Arquivo | Conteúdo | Muda quando | Git |
| --- | --- | --- | --- |
| `config.h` | Wi-Fi, `API_BASE_URL`, `DEVICE_KEY`, `DEVICE_ID`, host/porta/credenciais MQTT | muda a instalação | ignorado |
| `board.h` | driver de cada componente, pinos, barramentos | muda o circuito | versionado |
| `settings.h` | intervalo do heartbeat, debounce do NFC, timeouts HTTP, resolução e qualidade da câmera, duração da prévia | muda o comportamento | versionado |

Exemplo do `board.h` (valores ilustrativos; os pinos reais dependem do circuito):

```cpp
// Leitor de crachá: NFC_SERIAL | NFC_PN532_I2C | NFC_RC522_SPI
#define NFC_DRIVER NFC_SERIAL
#define PIN_NFC_SDA 41
#define PIN_NFC_SCL 42

// Saídas (podem ser combinadas): Serial, OLED, LED + buzzer
#define FEEDBACK_SERIAL 1
#define FEEDBACK_OLED 0
#define FEEDBACK_LED_BUZZER 0
#define PIN_LED_R 1
#define PIN_LED_G 2
#define PIN_BUZZER 14

// Câmera: pinos do perfil ESP32S3_EYE usados hoje
#define PIN_CAM_XCLK 15
// ...
```

Pinos já ocupados, que novos componentes não podem usar: câmera (4–13, 15–18),
PSRAM OPI (35–37), boot (0, 3, 45, 46), USB (19, 20) e serial (43, 44).
O display e o NFC devem usar um barramento I2C próprio, separado do SCCB da
câmera: a OV5640 responde em `0x3C`, o mesmo endereço do SSD1306.

## Interfaces

Quatro interfaces, cada uma com o mínimo que a lógica precisa:

- **BadgeReader**: `poll()` devolve o UID quando há um crachá no campo.
- **Camera**: `capture()` devolve um JPEG; `startPreview()`, `nextFrame()`, `stop()`.
- **Feedback**: `show(estado, detalhes)`. Vários drivers podem estar ativos ao
  mesmo tempo; um agregador repassa o estado a todos.
- **Backend**: heartbeat, consulta de crachá, criação de inspeção, upload,
  consulta de resultado, inspeção ativa, comandos de prévia e da estação.

Estados de `Feedback`:

| Estado | Quando |
| --- | --- |
| Ocioso | aguardando crachá |
| Crachá lido | UID recebido, validando na API |
| Posicione-se | prévia ativa antes da captura |
| Capturando / Enviando | foto e upload |
| Conforme / Não conforme (com EPIs ausentes) | resultado final |
| Erro de análise | inspeção terminou em `error` |
| Crachá não cadastrado / inativo / sem regra | 404 ou 409 na validação |
| Estação ocupada | inspeção pendente de outro crachá |
| Sem rede / servidor indisponível | falha de Wi-Fi ou HTTP |
| Chave inválida | 401 da API |
| Retire o cartão | ciclo concluído, cartão ainda no leitor |

## Máquina de estados (`core/Station`)

```text
Ocioso → Crachá lido → Validando → Capturando → Enviando → Resultado → Aguardando retirada → Ocioso
                           └──────────── Erro ────────────┘
```

Regras incorporadas ao fluxo, vindas da simulação contra a web:

- **Debounce do NFC**: o mesmo UID não inicia outro ciclo enquanto o cartão não
  for retirado, com um intervalo mínimo configurável em `settings.h`.
- **Validar antes de capturar**: `GET /api/employees/nfc/{id}` antes de ligar a
  câmera; crachá desconhecido ou inativo não aquece o sensor.
- **UID canônico**: hexadecimal maiúsculo, sem separadores.
- **Recuperação**: mantém a consulta a `active-inspection` e a retomada com o
  mesmo crachá; o último `inspection_id` continua salvo em NVS.
- **Estação `/station`**: quando o upload falha, informa `inspection_id = 0`.
- **Chave inválida**: após 401, para de consultar a API e sinaliza o erro.
- **Resultado único**: resposta HTTP e MQTT do mesmo `inspection_id` aparecem
  uma só vez.

## Execução

Um `loop()` único, sem tarefas do FreeRTOS. As chamadas HTTP continuam
bloqueantes, como hoje; o `Feedback` é atualizado antes de cada chamada demorada
para o usuário ver o que está acontecendo. O `loop()` chama, em ordem: rede
(Wi-Fi, MQTT, heartbeat), `Station` (crachá e ciclo de inspeção), comandos da
estação e prévia.

## Testes

| Camada | O que cobre | Como |
| --- | --- | --- |
| Lógica no PC | `core/` com drivers simulados | compilar com g++ e rodar os testes em `test/` |
| Contrato | firmware contra o backend real | simulador de cenários (heartbeat, inspeção, prévia, estação, falhas) |
| Placa | build e execução reais | `scripts/firmware.sh compile/upload/monitor`, drivers simulados para o que faltar |

## Fora do escopo

- Detecção automática de componentes e pinos (`probe`) e autoteste no boot:
  adiados por enquanto.
- Tarefas do FreeRTOS e HTTP assíncrono.
- Configuração em tempo de execução (portal Wi-Fi, ajustes pela web).
- Migração para PlatformIO; a estrutura é compatível, se for desejada depois.
- Suporte a várias placas: há um único `board.h`. Com uma segunda placa, passa
  a ser `boards/<nome>.h`.

## Decisões em aberto

| Decisão | Opções | Impacto |
| --- | --- | --- |
| Leitor NFC | PN532 (I2C) ou RC522 (SPI) | driver e pinos em `board.h` |
| Display | OLED SSD1306 ou TFT ILI9341 | driver de `Feedback` |
| LED e buzzer | externos ou LEDs da própria placa | pinos em `board.h` |
| Modelo exato da placa | confirmar por foto ou esquemático | pinos livres |
| Aviso de offline por MQTT (LWT) | dar usuário e senha MQTT ao firmware, ou liberar publicação anônima só em `safebox/{id}/status` | ACL do Mosquitto e `config.h` |

## Limites

- Os drivers de PN532, RC522 e OLED serão escritos sem hardware para testar;
  ficam marcados como não validados até o componente chegar.
- A simulação não cobre a parte elétrica: aquecimento e alimentação da OV5640,
  níveis de tensão, alcance do NFC, conflitos de barramento e desempenho do
  Wi-Fi sob carga. Isso só se valida com o circuito montado.

## Ordem de implementação sugerida

1. Extrair `net/` e `camera_ov5640` do `.ino` atual, sem mudar comportamento.
2. Criar as interfaces e os drivers `nfc_serial` e `feedback_serial`.
3. Escrever `core/Station` com as regras acima e os testes no PC.
4. Criar `board.h` e `settings.h`; reduzir o `.ino` a `setup()` e `loop()`.
5. Conferir o contrato com o simulador de cenários e na placa real.
6. Escrever os drivers reais (NFC, display, LED e buzzer) quando os modelos
   estiverem definidos.
