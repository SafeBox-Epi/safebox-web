# Retorno dos jumpers pelo GPIO1

Teste eletrico digital sem multimetro, separado do LCD. Usa GPIO1 como
entrada com pull-down. A cada etapa, somente um dos GPIOs 14, 21, 47, 41
e 42 vira saida; os outros ficam em entrada com pull-down. Envia 16 niveis
alternados e coleta dez amostras por nivel no receptor, depois de 10 ms.

## Montagem

Desligar USB antes de mover os fios. Remover SDO/MISO das duas placas.
Soltar SCK, SDI/MOSI, CS, DC/RS e RESET do TFT, preservando as pontas no
ESP. Deixar pontas soltas separadas. Somente uma ponta que estava no TFT
vai ao GPIO1 do ESP. O LCD nao participa desse circuito. Manter os fios
de alimentacao na montagem anterior; nao usar VCC/LED neste teste.

| Jumper a testar | Ponta fixa no ESP | Ponta que saiu do TFT |
| --- | --- | --- |
| SCK | GPIO14 | GPIO1 |
| SDI/MOSI | GPIO21 | GPIO1 |
| CS | GPIO47 | GPIO1 |
| DC/RS | GPIO41 | GPIO1 |
| RESET | GPIO42 | GPIO1 |

Testar uma linha por vez, desligando USB antes de cada mudanca. O firmware
nao inicia as saidas no boot; aguarda `g` na serial 115200. Para o primeiro
teste, espera-se PATH_MATCH apenas em GPIO14/SCK. Para outro fio, apenas
seu GPIO deve acompanhar todos os 16 valores.

PATH_MATCH confirma que o sinal percorreu o trecho fisico ate GPIO1 nas
condicoes testadas. Nao mede resistencia do contato, alimentacao do TFT,
comportamento em alta frequencia nem solda/conector interno do modulo.
Zero caminhos correspondentes deixa em aberto o fio, pino de origem,
receptor GPIO1 e contato do retorno. Mais de um caminho correspondente
requer investigar interligacao indevida. Nao interpretar ausencia de
imagem: este firmware nao aciona o TFT.

## Compilar e gravar

Na raiz do repositorio, com a porta livre e a montagem acima concluida:

```bash
.tools/arduino-cli compile --fqbn 'esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=default,PartitionScheme=app3M_fat9M_16MB,UploadSpeed=115200' --jobs 2 --output-dir firmware/build/jumper-loopback firmware/DisplayJumperLoopback
.tools/arduino-cli upload --fqbn 'esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=default,PartitionScheme=app3M_fat9M_16MB,UploadSpeed=115200' --port /dev/ttyACM0 --input-dir firmware/build/jumper-loopback firmware/DisplayJumperLoopback
```

Upload substitui o programa do ESP. Depois abrir serial 115200 e enviar `g`.
Ao concluir, os cinco GPIOs ficam como entradas com pull-down.
Para voltar ao TFT, desligar USB, restaurar a pinagem do DisplayReadback
e gravar novamente o firmware escolhido para o teste de LCD.
