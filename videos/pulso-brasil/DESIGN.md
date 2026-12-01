# Design do Pulso Brasil

Fonte única do visual do vídeo diário que entra no app (catálogo `pulso_news_episodios`).
Vale para qualquer agente (Claude, Codex, Cursor): **implemente o que está aqui; não invente
estilo**. Mudança visual que não esteja nesta página precisa de pedido do dono e entra aqui antes
do código.

## O que não muda

- 1080×1920, 30 fps, 40–50 s, voz oficial (`config/voz.json`), trilha do acervo.
- Paleta e fonte de `video/src/lib.tsx` (`C`, `FONT` Inter): fundo `#05070A`, cards `#0F1419`,
  texto branco, âmbar `#F59E0B` para destaque, verde `#10B981`/`#34D399` para alta, vermelho
  `#EF4444` para queda. Nenhuma cor fora de `C`.
- Cabeçalho "PULSO NEWS" com data e tema (`chrome.tsx`), barra de progresso, fecho `fecho_app`.
- Filmagem real de MT ao fundo, escurecida; nunca ilustração genérica nem banco de imagem óbvio.

## Regras de cada episódio

1. **Um assunto por episódio.** Mercado (soja, PTAX) só entra quando é o assunto do dia.
2. **Um número manda.** O número do gancho é o mesmo que aparece nas cenas e na fala; números
   derivados (hoje/amanhã, parte do total) aparecem como parte dele, nunca como outro total.
3. **Consequência primeiro.** O gancho fala do que muda para o produtor ("vai pulverizar
   quarta?"), não do órgão ("o INMET emitiu").
4. **O que fazer até 12 s.** A cena de ação (conferir a previsão, a praça, o frete) vem até a 3ª cena.
5. **Um número por tela.** Número principal grande (≥ 150 px), no máximo 2 cards por cena.
6. **Legenda não cobre card.** A legenda falada fica na faixa própria (`REELS.baseLegenda`);
   card nenhum invade essa faixa.
7. **Troca de cena sem mistura.** Corte seco, ou o texto da cena anterior sai antes do da próxima
   entrar: nunca dois conjuntos de números visíveis ao mesmo tempo.
8. **Fonte e data numa linha**, no rodapé do card, em `C.muted`. Aviso legal só o necessário.
9. **Fecho curto:** "Veja a sua cidade no Pulso" e a marca. Sem anúncio do Pro no meio do episódio.

## Como provar uma mudança visual

- Render do exemplo (`exemplos/2026-11-24-dolar-soja`) ou do dia, gates G1–G4 verdes.
- Folha de quadros, 1 a cada 3 s (`ffmpeg -i out.mp4 -vf "fps=1/3,scale=-1:480,tile=6x3"
  -frames:v 1 folha.png`), conferida contra as 9 regras acima, anexada na PR.
- Sem folha conferida, a mudança visual não é mesclada.
