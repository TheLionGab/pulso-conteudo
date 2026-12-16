# Design do Pulso Brasil

Fonte única do visual do vídeo diário que entra no app (catálogo `pulso_news_episodios`).
Vale para qualquer agente (Claude, Codex, Cursor): **implemente o que está aqui; não invente
estilo**. Mudança visual que não esteja nesta página precisa de pedido do dono e entra aqui antes
do código.

## Referência visual obrigatória

Pedido do dono, 16/12/2026: usar esta referência de design **sempre**. Antes de criar ou mudar qualquer visual, abra
[`referencia/aprovados.jpg`](referencia/aprovados.jpg): uma linha por vídeo aprovado, cinco quadros de cada. No Mac do
dono, os vídeos estão em `~/Movies/Pulso News - Mesmo Estilo/` (★ no nome = aprovado pelo dono; só o dono dá a estrela).

| Linha | Vídeo | O que aproveitar |
|---|---|---|
| 1 | 30/11 · Rondonópolis x Sorriso | dois preços, depois a curva e as barras; cada tela responde uma pergunta |
| 2 | 30/10 · Boi e milho | CAIU e SUBIU com seta: entende-se sem som |
| 3 | 29/10 · Dólar sobe, milho cai | a linha se desenha e termina no valor de hoje |
| 4 | 28/10 · El Niño e chuvas | a comparação com o recorde dá tamanho ao número |

- **O estilo em comum:** fundo escuro com filmagem do campo; título branco curto em negrito, à esquerda; um dado em
  destaque por tela; card escuro com borda fina e cantos arredondados; legenda falada com a palavra do momento em âmbar;
  fonte do dado na tela; barra de progresso segmentada.
- **Mostrar antes de escrever:** com série ou comparação com fonte, prefira linha, barras, mapa ou seta a mais um card de
  texto. Use as cenas que já existem (`serie_linha`, `barras`, `mapa_regioes`, `cards`); sem dado com fonte, não há gráfico.
- **A referência mostra o estilo, não o texto.** Nome antigo ("Pulso Brasil"), "baixe grátis" no fecho, duração e
  números daqueles vídeos não voltam. Se a referência e as regras abaixo discordarem, valem as regras abaixo.
- **Fora do estilo:** fundo claro, letra com serifa, peça de anúncio e edição reprovada.

## O que não muda

- 1080×1920, 30 fps, 60–90 s (alvo ~75 s; dono, 03/12/2026; `gates/g_forma.py` e `episodio.py`), voz oficial (`config/voz.json`), trilha do acervo.
- Paleta e fonte de `video/src/lib.tsx` (`C`, `FONT` Inter): fundo `#05070A`, cards `#0F1419`,
  texto branco, âmbar `#F59E0B` na palavra dita. Dos vídeos aprovados (dono, 16/12/2026): ouro `#FBBF24` (chamada e
  destaque), azul `#60A5FA` (gráfico e mapa) e laranja `#F97316` (clima e risco).
- **Cor de número diz direção:** verde `#34D399` só para alta, vermelho `#EF4444` só para queda, cinza `#94A3B8` para preço
  igual ou de comparação, e neutro `#E2E8F0` (`C.neutro`) para número sem direção, que é o padrão. Fora de número, verde só
  na marca (logo, "NEWS", botão do fecho e barra de progresso). Nenhuma cor fora de `C`, menos o desenho do logo.
- Cabeçalho "PULSO NEWS" com data e tema (`chrome.tsx`), barra de progresso, fecho `fecho_app`.
- Filmagem ao fundo: real de MT ou take gerado por IA, desde que pareça filmagem real (dono, 16/12/2026): lavoura, bicho,
  máquina e luz como os daqui, sem deformação, letreiro inventado ou cara de desenho. Escurecida só onde há texto; o resto
  do quadro deixa a imagem aparecer. Nunca ilustração genérica nem banco de imagem óbvio.
- **Fundo dinâmico** (dono, 16/12/2026): cena longa troca de take no meio, com fusão de 0,5 s, e cada take fica ao menos
  3,5 s (`clipes_extra`, até 2). Os takes são do tema da notícia e nenhum se repete no episódio. O texto não se move na troca.
- **Contraste de 4,5:1 ou mais em todo texto** (dono, 16/12/2026), medido sem contar a sombra e com a filmagem mais clara
  possível atrás. Texto fora de card (chamada, título) fica sobre a placa escura de borda suave (`PLACA`).
- Conteúdo da cena centrado na altura útil, número grande de até 240 px conforme o tamanho (dono, 16/12/2026).
- Cena com 2 preços: cada um entra quando a voz diz o valor (dono, 16/12/2026). Queda em vermelho, alta em verde,
  sem mudança em cinza.

## Regras de cada episódio

1. **Um assunto por episódio** (menos no giro do dia, abaixo). Mercado (soja, PTAX) só entra quando é o assunto do dia.
2. **Um número manda.** O número do gancho é o mesmo que aparece nas cenas e na fala; números
   derivados (hoje/amanhã, parte do total) aparecem como parte dele, nunca como outro total.
3. **Consequência primeiro.** O gancho fala do que muda para o produtor ("vai pulverizar
   quarta?"), não do órgão ("o INMET emitiu").
4. **O que muda no bolso até 12 s.** Em episódio de preço (dólar, soja, milho, algodão, boi, praça),
   uma das 3 primeiras cenas mostra o valor em R$ na unidade do produtor ou num lote ("R$ 9.250 em
   1.000 sacas"), e não há cena de dica genérica ("confira o câmbio do dia"): o produtor já sabe
   conferir; o que ele não sabe é quanto mexe. Fora de preço (clima, aviso), a cena de ação
   (conferir a previsão do município) vem até a 3ª cena. Pedido do dono, 02/12/2026.
5. **Um número por tela.** Número principal grande (≥ 150 px), no máximo 2 cards por cena. Vale também no detalhe do giro:
   número dito na fala do detalhe aparece grande no card, com a escala no rótulo (dono, 16/12/2026).
6. **Legenda não cobre card.** A legenda falada fica na faixa própria (`REELS.baseLegenda`);
   card nenhum invade essa faixa.
7. **Troca de cena sem mistura.** Corte seco, ou o texto da cena anterior sai antes do da próxima
   entrar: nunca dois conjuntos de números visíveis ao mesmo tempo.
8. **Fonte e data numa linha, dentro do card**, no rodapé, em `C.muted`; nunca solta sobre a filmagem (dono, 16/12/2026).
   Com 2 preços, cada card leva a sua. Aviso legal só o necessário.
9. **Fecho curto, para quem já assina:** "A cotação da sua praça está na aba Cotações. Amanhã cedo tem mais." e a marca.
   Sem anúncio do Pro em lugar nenhum do vídeo: a prévia grátis para em 20 s, então só assinante chega ao fim (dono,
   15/12/2026). Os textos são as constantes `FECHO*` e `SELO` de `diario/escrever_episodio.py`.
10. **Abre rápido, fala pouco número.** Em episódio de preço, a fala da 1ª cena tem até 16 palavras
    (~5 s; a capa não fica parada) e cada cena fala no máximo 2 números. Num gráfico, diga o começo e
    o fim; os pontos do meio ficam só na tela.

## Giro do dia

Formato diário desde 15/12/2026 (dono: "passar informações com as notícias mais relevantes do dia e não falar a mesma
coisa todos os dias"). `formato: "giro"` no episódio; `validar_giro` e `conferir_giro` em `episodio.py`. Só usa as cenas
que já existem; as regras 3 e 5 a 10 continuam valendo, e a 1, a 2 e a 4 dão lugar a estas (cada notícia tem o seu número):

- **3 ou 4 notícias, uma por tema** (soja, milho, boi, algodão, insumo, frete, crédito, clima, câmbio, safra, mercado),
  de até 2 dias, escolhidas pelo que mexe no bolso do produtor de MT. São 4 quando o dia tem 4 temas. A mesma notícia
  não volta em 7 dias.
- **Portais diferentes:** cada notícia de um portal, com no máximo um repetido quando o dia deixa (dono, 15/12/2026:
  "mais informações com mais fontes"). A lista fixa de feeds é `FEEDS_PORTAIS`, em `diario/coletar_dados.py`.
- **Takes do acervo por tema:** `CLIPES` em `diario/escrever_giro.py`; a cultura de cada take é a de
  `config/clipes.json`. Boi tem 3 takes próprios desde 15/12/2026; algodão não tem e usa campo, céu e estrada. Notícia de
  clima que fala de seca no título usa os takes de seca, não os de chuva.
- **Abertura** (`gancho_numero`): o número da notícia mais forte, fala de até 16 palavras, chamada "GIRO DO DIA".
  **A abertura é o fato da 1ª notícia** (dono, 16/12/2026, "evitar repetição"): depois dela vem direto o detalhe, que diz
  o portal e não repete o número nem o fato. Só a reserva por regra, cuja abertura não conta o fato, mantém as duas cenas.
- **Duas cenas por notícia** (2ª em diante): o fato, com o portal dito na fala, e o detalhe. Chamada "TEMA · 1 DE 3".
  Número grande na tela, no fato e no detalhe, quando a fala traz um com até 9 caracteres; senão, um card de texto.
- **Tela e fala juntas** (dono, 16/12/2026): título e card resumem o que a fala daquela cena diz. Card com alvo de
  6 palavras e teto de 8. Milhão e bilhão sempre com a unidade ("de toneladas", "de hectares") ou em R$/US$.
- **O mesmo grau de certeza na tela e na fala** (dono, 16/12/2026): se a fala diz "deve receber", o título e o card não
  dizem "recebe", e o contrário também não. Vale para título, card e rótulo do número.
- **Preço entra com a voz** (dono, 16/12/2026): o card do 1º preço abre a cena com rótulo e fonte; o valor, a variação e a
  cor aparecem quando a fala diz o preço. O 2º card entra inteiro quando é dito.
- **Preço em MT** (`cards`): dois preços do IMEA com a variação do dia, só de pregão que ainda não foi ao ar.
- **Nada além da notícia:** número, nome e portal da fala e da tela têm de estar no texto do portal. Sem checklist,
  previsão própria ou conselho de venda. Fonte e dia da notícia no rodapé.
- **Fecho** de uma frase e a marca, como nos outros episódios.

## Como provar uma mudança visual

- Render do exemplo (`exemplos/2026-11-24-dolar-soja`) ou do dia, gates G1–G4 verdes.
- Folha de quadros do vídeo inteiro, 1 a cada 3 s (`ffmpeg -i out.mp4 -vf "fps=1/3,scale=-1:480,tile=6x5"
  -frames:v 1 folha.png`; 30 quadros cobrem os 90 s do teto), conferida contra as 10 regras acima e lado a lado com
  `referencia/aprovados.jpg`, anexada na PR.
- Sem folha conferida, a mudança visual não é mesclada.
