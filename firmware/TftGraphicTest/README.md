# Exemplo grafico da TFT_eSPI

Copia do exemplo `examples/480 x 320/TFT_graphicstest_one_lib` da
TFT_eSPI 2.5.43 instalada. Preserva o teste de cores, textos e formas.
Foi removida a espera por conexao serial e acrescentada a verificacao
do controlador SPI do ESP32-S3 usada no teste anterior.

Este exemplo usa a configuracao global em
`/home/enderson/Arduino/libraries/TFT_eSPI/User_Setup.h`:
ST7796_DRIVER, USE_FSPI_PORT, SPI a 1 MHz, SCK=14, MOSI=21,
CS=47, DC=41, RESET=42 e MISO=-1. Touch e SD nao sao inicializados.
A configuracao anterior foi preservada em um arquivo
`User_Setup.h.before-graphicstest-*` ao lado do original.

No Arduino IDE, abra TftGraphicTest.ino, selecione ESP32S3 Dev Module,
flash de 16 MB, PSRAM OPI e a porta do dispositivo. O serial deste
exemplo usa 115200 baud. A gravacao substitui o programa atual do ESP.

Ao iniciar, o exemplo envia cores, textos e figuras. Depois, repete
texto nas quatro rotacoes. Em 1 MHz, o teste inicial demora.
A mensagem `Done!` indica que o ESP concluiu o envio do teste;
somente a observacao fisica confirma imagem no LCD.

O primeiro teste parou no primeiro comando de `tft.init()`. A instrumentacao
mostrou que TFT_eSPI 2.5.43 redefine MISO=-1 para o mesmo GPIO do MOSI no
ESP32-S3. O exemplo agora inicia explicitamente o SPI com MISO=-1 antes de
`tft.init()`, evitando essa configuracao compartilhada no core 3.3.12.
Com essa mudanca, a inicializacao e o primeiro preenchimento terminaram
no dispositivo. A fonte da biblioteca foi restaurada apos a instrumentacao;
a adaptacao fica somente no sketch. Os testes anteriores DisplayTouchTest
e DisplayWireTest nao foram alterados nesta etapa.

Validacao em 25/10/2026: a versao instrumentada foi gravada com verificacao
de hash e o serial confirmou inicializacao, preenchimento, teste de cores
(12329320 us), texto (264045 us) e inicio do teste de linhas. A porta USB
desapareceu durante a captura. A versao final, sem os marcadores temporarios,
compilou com 355752 bytes; sua gravacao ficou pendente da reconexao do ESP.
O usuario relatou tela branca antes da correcao do SPI; a resposta visual
apos a correcao ainda precisa ser confirmada.
