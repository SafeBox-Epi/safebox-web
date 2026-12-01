# Diagnostico ST7796S por GPIO direto

Teste temporario para comparar o transporte do LCD com a TFT_eSPI. O usuario
confirmou que a tela continua branca e iluminada mesmo com somente oito fios,
touch e SDO/MISO fisicamente desconectados. Isso enfraquece o conflito com o
touch como explicacao do sintoma, sem identificar ainda a causa.

Hipoteses restantes e previsoes:

1. Transporte/configuracao da TFT_eSPI no ESP32-S3: se o mesmo LCD desenhar
   com este teste independente, o transporte anterior precisa de revisao.
2. Contato/pinagem/RESET/CS/DC ou alimentacao do controlador: ambos os testes
   podem ficar brancos; a luz de fundo sozinha nao comprova VCC/GND do LCD.
3. Controlador ou sequencia de inicializacao diferente da documentada:
   pode continuar branco nos dois testes. Conferir PCB e flex antes de trocar
   driver; uma aparencia semelhante nao identifica o chip.
4. Modulo com defeito: tambem pode ficar branco, mas sem medir/verificar os
   itens anteriores nao ha evidencia suficiente para declarar defeito.

Este programa usa apenas Arduino.h e digitalWrite, SPI modo 0 e RGB565. Nao
inicializa SPI de hardware, TFT_eSPI, camera, Wi-Fi, SD ou touch. Os valores de
registradores seguem ST7796_Init.h do TFT_eSPI 2.5.43 ja instalado; portanto,
uma falha aqui nao exclui uma sequencia inadequada ao painel real.
Referencia: https://github.com/Bodmer/TFT_eSPI/blob/master/TFT_Drivers/ST7796_Init.h
Pacote original do modulo: https://www.lcdwiki.com/4.0inch_SPI_Module_ST7796

## Remontagem atual: mapa B

O usuario solicitou outro conjunto de GPIOs e passara a usar os dois lados.
Os fontes agora usam o mapa B abaixo. Os resultados historicos descritos
mais adiante pertencem ao mapa A (41/42/21/1/40). A nova pinagem precisa
de remontagem e novo upload; compilacao nao atualiza o ESP conectado.

Compilacao do mapa B concluida em 24/10/2026: 309144 bytes, sem upload.

GPIO14 fica na fileira do 5V; 21, 47, 41 e 42 ficam na outra fileira.
Estes GPIOs nao estao no mapa da camera do SafeBox. GPIO39 nao e mais
configurado por este teste, pois o touch fica fisicamente desconectado.

| Display | ESP32-S3 |
| --- | --- |
| SCK | GPIO14 |
| SDI/MOSI | GPIO21 |
| CS | GPIO47 |
| DC/RS | GPIO41 |
| RESET | GPIO42 |
| VCC | 5V, com J1 aberto ja confirmado pelo usuario |
| LED | 3V3 |
| GND | GND comum |

SDO/MISO e todos os sinais do touch ficam desconectados. MicroSD vazio.
Qualquer alteracao fisica deve ser feita com USB/alimentacao desconectados.

Na raiz do repositorio:

```bash
scripts/display-wire-test.sh compile
scripts/display-wire-test.sh upload /dev/ttyACM0
scripts/display-wire-test.sh monitor /dev/ttyACM0
```

O envio substitui o programa atual. O teste pulsa RESET baixo por 200 ms,
inicializa o controlador e envia tres faixas de cores na orientacao retrato.
O desenho e deliberadamente lento: aguarde ate 30 segundos apos o reset.
No serial, `r` repete o teste. Mensagens WIRE indicam progresso do ESP,
nao reconhecimento ou resposta do display. Sem MISO nao ha leitura de ID.

`v` testa a tabela ST7796S original do LCDWIKI_SPI.cpp do pacote MSP4020/4021,
no mesmo transporte por GPIO e com os mesmos oito fios. Foi preservada a
tabela literal do fabricante, inclusive a separacao C2/A7 em dois comandos;
nao se deve tratar o exemplo como evidencia de que todos os registros estao
corretos para qualquer revisao. Foi acrescentada espera de 150 ms apos Sleep
Out e Display On. O estado final de inversao segue Invert_Display(false).
Fonte: pacote de programas na pagina oficial acima. O perfil `r` continua
usando os valores da TFT_eSPI, permitindo comparar somente a inicializacao.

Validacao historica do mapa A em 24/10/2026: o perfil inicial compilou e foi gravado com hash
verificado. A leitura serial apos reset completou todas as fases, inclusive
`fim do envio`, sem panic nos 25 segundos observados. A confirmacao visual do
usuario foi tela totalmente branca. Isso nao valida eletricamente os GPIOs
no conector do LCD nem identifica o controlador real.

A tabela do perfil LCDWIKI foi comparada byte a byte com ST7796S_regValues
do LCDWIKI_SPI.cpp extraido do pacote original: 23 comandos e 102 bytes
identicos. A versao com esse perfil compilou (308888 bytes) e foi gravada com
hash verificado. O envio de comandos ainda depende de confirmacao visual.

O perfil LCDWIKI foi executado por `v`: o serial registrou inicializacao e
envio das faixas completos, sem panic na janela de 25 segundos. O usuario
confirmou novamente tela totalmente branca. Proximo passo: inspecao fisica
por fotos nitidas do ESP/protoboard e do verso/conector do display, seguida
de verificacao de contatos/alimentacao e identificacao da revisao do painel.
O usuario nao tem multimetro. Nenhum defeito do modulo foi confirmado.

Se permanecer branco, conferir fotos nitidas das duas pontas dos oito fios,
contatos da protoboard e identificacao do modulo; testar conexao direta com
jumpers curtos pode ajudar a isolar contatos. Nao alterar J1 nem soldar D1
com base apenas na tela branca.
