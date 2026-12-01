# Leitura e desafio de registrador ST7796S

Diagnostico separado dos testes de imagem. O usuario confirmou em 25/10/2026
a ligacao adicional SDO/MISO -> GPIO1, com USB removida durante a montagem.
O GPIO1 e configurado somente como entrada, inclusive durante pulls fracos.

| TFT | ESP32-S3 |
| --- | --- |
| VCC | 5V, modulo correspondente com J1 aberto |
| GND | GND |
| CS | GPIO47 |
| RESET | GPIO42 |
| DC/RS | GPIO41 |
| SDI/MOSI | GPIO21 |
| SCK | GPIO14 |
| LED | 3V3 |
| SDO/MISO | GPIO1, novo fio de retorno |
| T_CLK, T_CS, T_DIN, T_DO, T_IRQ | Desconectados |

SD vazio, camera nao inicializada. Usa somente Arduino GPIO, sem biblioteca
grafica nem periferico SPI. Modo 0, 50 us de espera por semiciclo; frequencia
efetiva menor ou igual a 10 kHz, nao medida. Boot aguarda `r` na serial
115200 antes de ativar os sinais.

1. RESET fisico, com espera de 150 ms depois de libera-lo.
2. Leitura bruta de 40 bits de D3h (ID4) e 04h (RDDID), com visualizacao
   dos bytes nos deslocamentos 0, 1 e 8 para inspecao dos dummy cycles.
3. Leitura de 0Ah (power mode) e 0Ch (pixel format), sem dummy para esses
   comandos de um byte na interface serial indicada pelo datasheet.
4. Escreve MADCTL (36h) com 08, 48, 88 e C8 e le duas vezes RDDMADCTL
   (0Bh), esperando o valor escrito. Repete com pull-down e pull-up de MISO.
5. Leitura de controle com CS alto. O controlador deve liberar a saida,
   permitindo observar o efeito dos pulls; cargas externas podem altera-lo.
6. RESET final restaura os registradores. Nao escreve NVM/OTP.

O resultado forte e o controlador acompanhar valores diferentes nas duas
leituras, sob os dois pulls. Um valor constante 00 ou FF nao prova resposta,
ID de outro controlador nem defeito. Mesmo 0/8 nao separa alimentacao,
fio, CS/DC/RESET, interface e caminho de leitura. A tela pode continuar
branca por projeto: este sketch nao envia pixels nem inicializa o painel
para desenho. Uma resposta valida tambem nao garante painel visual saudavel.

Compilacao:

```bash
.tools/arduino-cli compile --fqbn 'esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=default,PartitionScheme=app3M_fat9M_16MB,UploadSpeed=115200' --jobs 2 --output-dir firmware/build/readback firmware/DisplayReadback
```

Gravacao (porta livre; substitui firmware), depois enviar `r` a 115200 baud:

```bash
.tools/arduino-cli upload --fqbn 'esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=default,PartitionScheme=app3M_fat9M_16MB,UploadSpeed=115200' --port /dev/ttyACM0 --input-dir firmware/build/readback firmware/DisplayReadback
```

Fontes primarias consultadas em 25/10/2026:

- Manual LCDWIKI MSP4020/MSP4021, p. 3-6: SDO e saida de leitura;
  DC baixo=comando, alto=dado. A tabela HTML da wiki inverte DC por erro;
  o PDF e o datasheet concordam com o codigo usado.
  https://www.lcdwiki.com/res/MSP4021/4.0inch_SPI_Module_MSP4020%26MSP4021_User_Manual_EN.pdf
- Datasheet Sitronix ST7796S, p. 90-91, 151-152 e 233: temporizacao serial,
  MADCTL/RDDMADCTL e ID4 (77h,96h). Copia hospedada pela Waveshare:
  https://files.waveshare.com/wiki/common/ST7796S_Datasheet.pdf
- Esquema LCDWIKI: SDO ligado ao painel; regulador de 3.3V e J1 de bypass.
  https://www.lcdwiki.com/res/MSP4021/4.0inch_SPI_Schematic.pdf

## Resultado em 25/10/2026

Compilacao: 309332 bytes; globais: 22624 bytes. Upload com hash verificado.
Com o fio adicional confirmado pelo usuario, todas as leituras ficaram 00
sob pull-down e FF sob pull-up, inclusive D3h, 04h, 0Ah, 0Ch e 0Bh.
Desafios MADCTL: 0/8. O controle com CS alto apresentou os mesmos valores.
Registro: firmware/build/readback/serial-readback.log.

Nao se observou o TFT conduzindo a linha de retorno nas condicoes testadas.
Isso e compativel com alta impedancia no ponto observado; nao prova fio
rompido, falta de energia ou defeito do painel individualmente. O usuario
informou nao ter multimetro; proximo passo e retorno fisico dos jumpers ao
GPIO1, com as linhas de sinal desconectadas do TFT.
