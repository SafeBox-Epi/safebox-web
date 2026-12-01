# Comparacao com Arduino_GFX

Teste baseado na biblioteca indicada pelo usuario:
https://www.instructables.com/ArduinoGFX/

Biblioteca instalada pelo catalogo Arduino: `GFX Library for Arduino@1.6.9`.
Fonte: https://github.com/moononournation/Arduino_GFX

Usa Arduino_ESP32SPI e Arduino_ST7796. Mantem o mapa B do teste TFT_eSPI:
SCK=14, MOSI=21, CS=47, DC=41, RESET=42. MISO ausente; SPI a 1 MHz;
camera, touch e SD nao sao inicializados. A configuracao fica no sketch,
sem depender de User_Setup.h da TFT_eSPI. As ligacoes de alimentacao e
os fios desconectados continuam os descritos em ../DisplayPinDiagnostic/README.md.

Antes desta comparacao, DisplayPinDiagnostic confirmou que os cinco GPIOs
acompanharam os pulls internos nas duas rodadas, e que a TFT_eSPI concluiu
o envio. O usuario confirmou que a tela continuava totalmente branca.

Na raiz do safebox-web:

```bash
scripts/display-arduino-gfx.sh compile
scripts/display-arduino-gfx.sh upload /dev/ttyACM0
scripts/display-arduino-gfx.sh monitor /dev/ttyACM0
```

O upload recompila e substitui o programa do ESP. Serial a 115200 baud.
`d` repete cores e faixas; `r` reinicia. Ao final deve haver tres faixas RGB
com texto Arduino_GFX. `begin returned true` e `DRAW COMPLETE` confirmam
execucao local, nao resposta do painel. O usuario precisa confirmar a imagem.

Trocar a biblioteca muda tambem a sequencia de inicializacao; se a imagem
aparecer, isso localiza a diferenca na implementacao/configuracao, mas nao
prova qual comando especifico a resolveu. Se continuar branca, nao confirma
defeito do modulo nem elimina contato, alimentacao ou controlador diferente.

## Resultado de bancada em 25/10/2026

Compilacao com core 3.3.12: 365012 bytes. Upload em /dev/ttyACM0 com hash
verificado. O serial mostrou begin=true, retorno dos tres preenchimentos,
DRAW COMPLETE e heartbeats ate 28,2 s, sem panic no trecho observado.
O usuario confirmou tela totalmente branca tambem com Arduino_GFX.
A troca de biblioteca nao resolveu a imagem. Registro bruto local:
firmware/build/arduino-gfx/serial-validation.log.
