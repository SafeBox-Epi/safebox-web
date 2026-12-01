# Teste isolado do display ST7796S e do touch XPT2046

## Modo atual: somente LCD, mapa B para remontagem

A pedido do usuario, os fontes usam agora os dois lados da placa: SCK=14,
MOSI=21, CS=47, DC=41 e RESET=42. Este mapa ainda precisa de remontagem e
validacao fisica. O ESP continua com o firmware gravado para o mapa antigo
ate que seja feito um novo upload apos a remontagem.

Compilacao do mapa B concluida em 24/10/2026: 323280 bytes, sem upload.

GPIO14 fica ao lado do 5V na foto da placa. Os outros quatro GPIOs ficam
na fileira oposta. Nenhum deles aparece no mapa de camera do SafeBox.
A selecao evita os pinos reservados a flash/PSRAM, USB, UART e boot, mas
nao substitui a verificacao da revisao fisica da placa.

`SAFEBOX_LCD_ONLY=1` em `TftSetup.h` desabilita o MISO e remove todas as
transacoes do touch e leituras de registradores. A escrita continua a 1 MHz.
O teste nao depende de receber bytes do display para desenhar as faixas RGB.

Com o USB desconectado, retire no conector do display os fios SDO(MISO),
T_CLK, T_CS, T_DIN e T_DO. T_IRQ continua desconectado. Deixe somente:

| Pino do display | ESP32-S3 |
| --- | --- |
| VCC | 5V, com J1 aberto |
| GND | GND |
| CS | GPIO47 |
| RESET | GPIO42 |
| DC/RS | GPIO41 |
| SDI/MOSI | GPIO21 |
| SCK | GPIO14 |
| LED | 3V3 |

Apos remontar, grave a versao compilada para o mapa B antes de avaliar
o resultado. Observe texto e tres faixas RGB. `r` pelo serial reinicializa
o LCD e redesenha. `c` e `d` nao executam operacoes neste modo. A confirmacao
visual continua necessaria; compilacao e upload nao provam comunicacao.

Historico do mapa A (SCK=41, MOSI=42, CS=21, DC=1, RESET=40):
em 24/10/2026 este modo compilou (323000 bytes), foi gravado em
`/dev/ttyACM0` e teve o hash verificado pelo esptool. A leitura serial mostrou
o inicio do teste LCD isolado e nenhum panic nos oito segundos observados,
com algumas mensagens truncadas. O ELF nao inclui as rotinas de touch nem
o diagnostico de leitura. O usuario confirmou depois a retirada dos fios e tela totalmente branca.

Motivo da isolacao: o mantenedor da TFT_eSPI documenta que alguns modulos
ST7796 possuem um diodo no CS que prejudica o compartilhamento do SPI:
https://github.com/Bodmer/TFT_eSPI/discussions/898
Isso e uma hipotese para esta montagem, nao uma identificacao de defeito.
Nao foi feita alteracao no diodo D1 ou no jumper J1.

Se este teste produzir imagem, investigue o compartilhamento antes de
reconectar o touch. Para voltar ao teste combinado abaixo, reconecte os fios
com o USB desligado, ajuste `SAFEBOX_LCD_ONLY=0`, compile e envie novamente.
Se continuar branco, a isolacao nao resolveu: ainda e preciso distinguir
alimentacao, RESET/CS/DC, contato dos jumpers e inicializacao do controlador.

## Teste combinado (futuro, desabilitado durante a remontagem)

Este sketch testa imagem e toque antes de integrar o display ao SafeBox. Nao
inicializa camera, Wi-Fi, MQTT, NFC ou microSD. A pinagem abaixo acompanha o mapa B,
com MISO=1 e T_CS=39 reservados para um teste posterior; compilacao nao
valida a montagem nem confirma a revisao do circuito fisico.

| Pino do display | ESP32-S3 |
| --- | --- |
| SCK e T_CLK | GPIO14 |
| SDI/MOSI e T_DIN | GPIO21 |
| SDO/MISO e T_DO | GPIO1 |
| CS | GPIO47 |
| DC/RS | GPIO41 |
| RESET | GPIO42 |
| T_CS | GPIO39 |
| T_IRQ | Nao conectado |
| VCC | 5V, somente com J1 aberto no modulo correspondente |
| GND | GND comum |
| LED | 3V3 |

GPIO39 pode estar ligado ao slot microSD. Ele so e configurado no modo com
touch, nao no teste LCD isolado. Deixe o
slot vazio e nao habilite SD durante o teste. Monte/desmonte com a alimentacao
desconectada. O usuario confirmou J1 aberto; as demais conexoes fisicas ainda
precisam de verificacao. Camera sem inicializacao nao significa camera sem
alimentacao: continua valendo a investigacao de aquecimento documentada em
`../README.md`.

## Compilar

Requisitos: Arduino CLI, esp32 core 3.3.12 e TFT_eSPI 2.5.43. O CLI local fica
em `.tools/arduino-cli`; o script tambem aceita `ARDUINO_CLI`.

Na raiz do repositorio:

```bash
.tools/arduino-cli lib install 'TFT_eSPI@2.5.43'
scripts/display-test.sh compile
```

Use este script para compilar: ele injeta `TftSetup.h` em todos os arquivos C++
da biblioteca, sem editar a configuracao global do TFT_eSPI. Abrir apenas o
sketch e compilar no IDE nao aplica essa configuracao e gera um erro explicativo.

`USE_FSPI_PORT` e obrigatorio nesta combinacao de TFT_eSPI 2.5.43 e ESP32 core
3.3.12: o caminho padrao confunde o indice Arduino FSPI=0 com o indice de
registradores SPI2=2. Isso causava `StoreProhibited` em `tft.init()`, com escrita
no endereco 0x10. O caminho FSPI explicito usa o controlador correto mantendo
todos os GPIOs da tabela. Uma verificacao de compilacao impede gerar novamente
um programa com a base de registradores errada.

Validacao historica com o mapa A em 24/10/2026: a falha original foi reproduzida no ESP conectado
(sete panics em seis segundos). A verificacao de compilacao falhou com a
configuracao antiga e passou apos a correcao. O teste corrigido foi gravado
com verificacao de hash, completou a inicializacao e permaneceu 12 segundos
sem panic no serial. Imagem, cores e resposta fisica do touch ainda precisam
de confirmacao visual do usuario.

Na continuacao, o usuario relatou tela branca e confirmou DC/RS=1, RESET=40
e T_CS=39. O diagnostico foi gravado e executado: 0xD3, 0x04 e 0x0A retornaram
somente 00 a 1 MHz, sem panic. Esses retornos nao confirmam identificacao do
LCD; falta conferir o restante das ligacoes e a alimentacao fisica. Z=0 sem
um toque confirmado nao permite concluir que o touch esta com defeito.

## Enviar e observar

O envio substitui temporariamente o programa executado pelo ESP. Confira a
montagem e use a porta USB UART; feche outros monitores seriais antes do envio.
Os comandos abaixo sao manuais; criar/compilar os arquivos nao faz upload.

```bash
scripts/display-test.sh upload /dev/ttyACM0
scripts/display-test.sh monitor /dev/ttyACM0
```

Esperado: texto e tres faixas com nomes correspondentes as cores vermelho,
verde e azul. Ao pressionar o touch com a caneta resistiva, X/Y/Z aparecem na
tela e no Monitor Serial. Antes de calibrar, X/Y sao valores brutos e nao
coordenadas de pixels. O envio dos comandos SPI nao comprova resposta do LCD;
confirme imagem e comportamento fisicamente.

Comandos no Monitor Serial a 115200:

- `r`: redesenha a tela de teste.
- `d`: diagnostico temporario da tela branca: le os registradores 0xD3, 0x04
  e 0x0A por SPI direto a 1 MHz e imprime quatro bytes brutos por comando,
  sem alterar a frequencia de escrita configurada. O diagnostico tambem roda
  uma vez ao iniciar. No ST7796S, 0xD3 inclui os bytes de identificacao 77/96;
  retornos repetidos 00/FF nao comprovam comunicacao nem identificam sozinhos
  a causa da falha. A inicializacao sem panic tambem nao comprova imagem.
- `c`: inicia a calibracao opcional; toque e segure os quatro cantos indicados.
  Esta etapa aguarda os toques e pode ser interrompida com RESET. Os parametros
  ficam apenas na RAM e sao impressos no serial; reiniciar pede nova calibracao.

Se houver apenas iluminacao branca, ainda nao ha evidencia de comunicacao com
o LCD. Se a imagem aparecer e o toque nao responder, confira T_CS, T_CLK,
T_DIN, T_DO e GND compartilhado. Nao mude pinos com a placa alimentada.

Para voltar ao SafeBox, use o procedimento existente em `../README.md` e
`scripts/firmware.sh upload /dev/ttyACM0` na raiz do repositorio.
