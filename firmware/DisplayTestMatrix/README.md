# Matriz finita de diagnostico ST7796S

ESP32-S3, core Arduino 3.3.12 e GFX Library for Arduino 1.6.9.
Mantem o mapa B: SCK=14, MOSI=21, CS=47, DC=41, RESET=42.
MISO, touch e SD ausentes; camera nao inicializada. Alimentacao e fios
desconectados: ver ../DisplayPinDiagnostic/README.md.

Cada perfil reinicia o ESP por software para liberar o barramento anterior.
O indice fica em RAM RTC, sem gravacoes de progresso na flash. Reset externo,
power-on ou watchdog interrompem a sequencia e voltam ao estado de espera.
O firmware so inicia os sinais do display apos receber `a` pela serial.

| Teste | Configuracao |
| --- | --- |
| T01 | Arduino_ESP32SPI, 1 MHz, modo 3 |
| T02 | Arduino_ESP32SPI, 100 kHz, modo 3 |
| T03 | Arduino_ESP32SPI, 30614 Hz, modo 3 |
| T04 | Arduino_ESP32SPI, 10 kHz, modo 3 |
| T05 | Arduino_ESP32SPI, 30614 Hz, modo 0 |
| T06 | Arduino_ESP32SPI, 30614 Hz, modo 1 |
| T07 | Arduino_ESP32SPI, 30614 Hz, modo 2 |
| T08 | Arduino_HWSPI/SPIClass, 30614 Hz, modo 0 |
| T09 | Arduino_SWSPI, modo 0, frequencia nao medida |
| T10 | Igual ao T03, com inversao de cores |
| T11 | Igual ao T03, com pulso RESET de 500 ms |
| T12 | GPIO direto lento, inicializacao derivada da TFT_eSPI |
| T13 | GPIO direto lento, inicializacao LCDWIKI |
| T14 | Igual ao T03, com CS mantido baixo |
| T15 | Igual ao T03, RESET mantido alto e reset por comando |

As tabelas T12/T13 foram copiadas do DisplayWireTest existente, sem alterar
aquele sketch. Os pulsos GPIO usam espera minima de 16 us por semiciclo;
o overhead torna a frequencia efetiva menor e ela nao foi medida. As demais
frequencias sao solicitadas ao driver: o registro de clock e registrado,
mas isso nao substitui medir o sinal no conector do TFT.

Espera-se tres quadrados de 32x32 pixels, vermelho, verde e azul, proximo
ao canto da tela. Os perfis Arduino_GFX tambem escrevem seu numero Txx.
Cada perfil aguarda oito segundos depois do desenho e avanca. O ultimo
mantem seu padrao. Nao ha preenchimento da tela inteira, para limitar o
tempo de envio nos clocks mais baixos.

## Executar

Na raiz de safebox-web, com a porta serial livre:

```bash
scripts/display-matrix.sh compile
scripts/display-matrix.sh upload /dev/ttyACM0
/usr/bin/python3 -u scripts/display-matrix-capture.py
```

O upload recompila e substitui o programa do ESP. O capturador requer
pyserial, reinicia a placa, envia `a`, acompanha ate T15 e grava
`firmware/build/display-matrix/serial-matrix.log` e `summary.json`.
Ele detecta falha de begin, retorno inesperado ao estado de espera,
45 segundos sem serial e limite total de 360 segundos. A captura nao
classifica automaticamente a imagem do TFT.

Para observar manualmente: `scripts/display-matrix.sh monitor`. Serial
115200 baud: `a` inicia todos, `p` pausa apos o desenho em andamento,
`c` continua, `n` avanca, `r` repete o atual pausado e `s` mostra estado.
Durante a captura automatica, criar `firmware/build/display-matrix/pause.request`
envia `p` pelo mesmo processo. Nao abrir outro monitor simultaneamente.

## Interpretacao

`DRAW_DONE` prova que o codigo de envio retornou. Nao ha MISO nem leitura
de identificacao ou confirmacao do controlador. O teste nao mede tensao,
continuidade, qualidade de solda ou sinais no conector remoto. Os perfis
cobrem hipoteses de transporte e inicializacao, sem esgotar combinacoes.
Uma tela ainda branca requer verificar ligacao, alimentacao e sinais;
este resultado isolado nao comprova defeito do painel.

A frequencia 30614 Hz corresponde a 0x7796 decimal. Na implementacao
publicada da Adafruit_ST7796S_kbv, begin recebe frequencia, enquanto na
Adafruit_TFTLCD do video begin recebe identificador. Esta matriz mantem
ST7796 e varia o clock, sem tentar IDs de controladores diferentes.

Referencias:
- https://forum.arduino.cc/t/my-st7796s-display-is-only-showing-a-white-screen/1351605/2
- https://github.com/prenticedavid/Adafruit_ST7796S_kbv/blob/master/Adafruit_ST7796S_kbv.cpp
- https://github.com/adafruit/TFTLCD-Library/blob/master/Adafruit_TFTLCD.h
- https://github.com/moononournation/Arduino_GFX

## Observacoes da execucao em 25/10/2026

Compilacao: 374328 bytes de programa e 24136 bytes de variaveis globais.
A primeira tentativa parou antes de T01: RTC_DATA_ATTR era reinicializado
no reset por software. O firmware foi corrigido para RTC_NOINIT_ATTR, com
validacao de magic, motivo do reset e indice antes do uso. O registro dessa
tentativa foi preservado em serial-state-reset-failure.log e
summary-state-reset-failure.json, no diretorio local de build.

Os pedidos de 30614 Hz e 10000 Hz produziram o mesmo registro SPI2
0x003FF000, inclusive no transporte Arduino_HWSPI. Portanto, nao devem ser
contados como duas velocidades efetivas distintas. T01 registrou
0x003C4002 e T02 0x003F1019. Os testes por GPIO direto usam atrasos em
software e nao dependem desse divisor; frequencias fisicas nao medidas.

A execucao corrigida terminou com START e DRAW_DONE de T01 a T15,
MATRIX_DONE e error=null no summary.json. Upload verificado por hash.
Nao houve BEGIN FAILED nem reset inesperado nessa captura. Apos o fim,
o usuario confirmou: "Permaneceu totalmente branca em todos".
O summary.json registra essa observacao separada do sucesso de execucao.
Nenhum dos 15 perfis resolveu a imagem. A causa permanece indeterminada;
continuidade, alimentacao e sinais no conector do TFT nao foram medidos.
