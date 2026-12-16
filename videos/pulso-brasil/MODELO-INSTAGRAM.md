# Modelo do Instagram do Pulso (02/12/2026)

> **HISTÓRICO (16/12/2026).** Não siga este arquivo para criar ou mudar vídeo: o visual e as regras que valem estão no
> `DESIGN.md`, com os vídeos aprovados em `referencia/aprovados.jpg`. Fica só como registro dos números de 02/12.

Fonte: aba Reels de @pulsodocampo, lida em 02/12/2026 (visualizações públicas da grade; curtidas e
comentários da página de cada Reel). 19 Reels, de 17/08 (app) e 09/10 a 24/11. Conta com 113 seguidores:
quase toda visualização vem de quem não segue, então a capa e o 1º segundo decidem.

Amostra pequena: diferença de dezenas de visualizações é ruído. Só os extremos (5 vezes ou mais) orientam.

## Números

| Data | Capa (título da 1ª cena) | Assunto | Views |
|---|---|---|---|
| 17/08 | Seu campo. Uma visão completa. | tela do app | 2.898 |
| 01/11 | O milho caiu. O boi subiu. | 2 preços opostos | 816 |
| 08/11 | O mesmo boi. Duas moedas. | boi em reais × dólar | 601 |
| 06/11 | O destino muda a conta. (R$ 500/t) | frete em reais | 543 |
| 02/11 | −42,71% (crédito rural) | dinheiro que sumiu | 496 |
| 16/10 | 14 OUT · safra 26/27 | data de relatório | 353 |
| 07/11 | 96,07% semeada | plantio | 342 |
| 16/11 | 6 dias seguidos de alta | sequência de preço | 337 |
| 09/10 | O que derrubou o milho? | queda de preço | 322 |
| 28/10 | +2,08 °C acima do normal | El Niño com número | 266 |
| 12/11 | Recorde para outubro (190,9 mil t) | exportação | 181 |
| 24/11 | O dólar subiu mais que a soja | dólar × soja | 146 |
| 17/11 | Mesma semana. Resultados opostos. | boletim de 5 blocos | 78 |
| 14/11 | O extra acabou. (diesel) | regra encerrada | 69 |
| 15/11 | El Niño no pico | clima sem número | 60 |
| 03/11 | O adubo pesou mais no bolso | insumo | 58 |
| 11/11 | Diferença não é perda (R$ 18,43) | especial explicativo | 57 |
| 05/11 | Sem atualizar o rebanho? | regra do INDEA | 45 |
| 20/11 | Chuva desigual em Mato Grosso | clima sem número | 38 |

Curtidas: 0 a 3 por Reel (15 no do app). Nenhum comentário.

## O que o perfil ensina

1. **Dinheiro que se move vence.** Os 4 primeiros de dados são preço ou reais em jogo: boi, milho,
   dólar, frete, crédito. Clima sem número, regra de órgão e boletim ficaram entre 38 e 78.
2. **Contraste na capa.** "X caiu. Y subiu." e "O mesmo boi. Duas moedas." são os dois melhores de
   dados. Duas palavras opostas, grandes, com seta.
3. **Capa curta.** Os melhores têm de 4 a 6 palavras e um número ou verbo de movimento. Pergunta sem
   número ("Sem atualizar o rebanho?") e nome de órgão não funcionaram.
4. **Boi e câmbio puxam.** Pecuária apareceu em 2 dos 3 melhores de dados. O câmbio entra quando mexe
   ("O dólar subiu 4,2%"): é o que o produtor quer saber.
5. **Mostrar o app rende.** O Reel com a tela do app teve 3,5 vezes o melhor de dados. Não dá para saber
   se teve impulsionamento; trate como hipótese a testar, não como regra.
6. **Queda depois de 16/11.** Os boletins de 60 a 68 s e os temas de clima vieram na pior fase do perfil.
   O formato de um assunto só (DESIGN.md regra 1) já corrige o boletim.

## Onde virou regra

- `diario/escrever_giro.py`: capa curta com número e verbo, preço em reais na unidade do produtor (desde 15/12/2026;
  antes era a roda de grupos de `diario/pauta.md`, que está no histórico do Git).
- `episodio.py` `validar_capa` (episódios a partir de 03/12): título da 1ª cena com até 8 palavras (número com vírgula conta 1; "R$" não conta), sem
  nome de órgão nem "boletim".

## Lacuna

- Desde 24/11 nenhum Reel novo no perfil: o workflow diário publica no app e gera
  `legenda-instagram.txt`, mas não posta no Instagram. Os episódios de 25/11 a 02/12 estão só no app.
- Sem acesso aos Insights do perfil (retenção, alcance por origem). Com eles, troque as
  visualizações por retenção aos 3 s e compartilhamentos.
