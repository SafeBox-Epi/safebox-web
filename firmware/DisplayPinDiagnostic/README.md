# Diagnostico dos GPIOs e do TFT ST7796S

Teste isolado solicitado apos soldagem dos pinos do ESP32-S3. Usa TFT_eSPI
2.5.43 e core ESP32 3.3.12, sem camera, Wi-Fi, SD, touch ou leitura do LCD.

## Ligacoes

Com alimentacao desligada, conferir o mapa B:

| TFT | ESP32-S3 |
| --- | --- |
| SCK | GPIO14 |
| SDI/MOSI | GPIO21 |
| CS | GPIO47 |
| DC/RS | GPIO41 |
| RESET | GPIO42 |
| GND | GND |
| LED | 3V3 |
| VCC | 5V, apenas na montagem correspondente com J1 aberto |

SDO/MISO e T_CLK/T_CS/T_DIN/T_DO/T_IRQ ficam desconectados. O programa
nao testa pinos da camera, flash, PSRAM, USB ou alimentacao. Nao mover
fios nem ressoldar com alimentacao conectada.

## O que verifica

1. Registra modelo do chip, memoria, motivo do reset, driver e pinagem.
2. Configura os cinco GPIOs como entradas. Alterna somente resistores
   internos fracos de pull-up/pull-down, nunca saidas push-pull nessa fase.
3. Le todos os cinco pinos 20 vezes por padrao, em duas rodadas: todos baixos,
   um alto por vez, todos altos e um baixo por vez. O sufixo `!` indica
   leitura diferente do esperado para um pino isolado e sem carga externa.
4. Uma anomalia bloqueia a ativacao do SPI. Pode indicar carga externa,
   ponte de solda, ligacao incorreta ou problema no pino; nao identifica
   sozinha a causa. Resistores do modulo tambem podem alterar as leituras.
5. Se as entradas acompanharem todos os padroes, inicia SPI explicitamente
   sem MISO, inicializa o ST7796S e envia cores, faixas e texto a 1 MHz.
   A inicializacao explicita evita o remapeamento MISO=MOSI feito pela
   TFT_eSPI 2.5.43 no S3, que travou o teste grafico anterior neste core.
6. Registra niveis locais em repouso com os buffers de entrada habilitados
   e imprime um heartbeat a cada cinco segundos.

**LOCAL_MATCH nao significa fio ou solda aprovados.** Pinos sem nenhum fio
tambem podem passar. Essas leituras acontecem no ESP, nao no conector do
TFT. Nao medem continuidade, resistencia da solda, VCC, backlight, forma
dos pulsos ou resposta do painel. Sem MISO nao ha leitura de ID nem ACK.
O resultado visual depende da observacao do usuario. Nenhuma falha de
modulo pode ser afirmada somente com esse teste.

## Executar

Na raiz do safebox-web:

```bash
scripts/display-pin-diagnostic.sh compile
scripts/display-pin-diagnostic.sh upload /dev/ttyACM0
scripts/display-pin-diagnostic.sh monitor /dev/ttyACM0
```

O upload recompila e substitui o programa executado no ESP. O script injeta
TftSetup.h em todas as unidades C++, sem editar a configuracao global da
biblioteca. Abrir apenas o sketch no Arduino IDE nao aplica essa configuracao.
Serial: 115200 baud. Comandos minusculos:

- `r`: reinicia o ESP e repete o diagnostico completo.
- `d`: repete o desenho, somente se os testes iniciais passaram.
- `s`: mostra a fase atual e os niveis locais em repouso, se inicializado.

A ultima mensagem `phase=...` localiza uma eventual parada. O envio de
cores leva alguns segundos em 1 MHz. `draw-complete-await-visual-check`
significa que as chamadas de desenho retornaram, nao que o LCD respondeu.

Os registros `[TFT-DIAG]` sao a funcionalidade deste firmware de diagnostico.
Nenhuma instrumentacao foi adicionada a fonte da biblioteca ou ao SafeBox.

Referencia das APIs GPIO:
https://docs.espressif.com/projects/esp-idf/en/v5.5.4/esp32s3/api-reference/peripherals/gpio.html

## Resultado de bancada em 25/10/2026

Compilacao: 326688 bytes. Upload em /dev/ttyACM0 com hash verificado.
Os 24 padroes de leitura das duas rodadas foram LOCAL_MATCH nos cinco GPIOs.
A inicializacao retornou; cada preenchimento levou 2466 ms. O desenho
terminou em aproximadamente 14,9 s apos o boot. Niveis locais finais:
SCK=0, MOSI=0, CS=1, DC=1, RESET=1. O usuario confirmou tela totalmente branca.
Isso nao valida a continuidade dos jumpers nem identifica defeito no LCD.
A captura registrou heartbeats ate 34,9 s e depois um novo boot POWERON;
a origem desse reinicio adicional nao foi determinada. Registro bruto:
firmware/build/pin-diagnostic/serial-validation.log (artefato local ignorado).
