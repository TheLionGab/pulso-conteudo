# AGENTS.md — pulso-conteudo

Responder ao dono em português. Regras globais: `/Users/mac/AGENTS.md`.

## O que é este repo

Um produto só: o **Pulso Brasil**, vídeo diário que entra no app Pulso do Campo (catálogo
`pulso_news_episodios`, mostrado no app como "Pulso News"), e o resumo semanal.

| Peça | Onde | Quem dispara |
|---|---|---|
| Molde do vídeo diário | `videos/pulso-brasil/` | `.github/workflows/pulso-brasil-diario.yml`, crons `40 8` e `20 9` (04:40 e 05:20 Cuiabá) |
| Roteiro | `videos/pulso-brasil/diario/escrever_giro.py` (giro de 3 ou 4 notícias; Gemini, com reserva por regra) | o workflow |
| Disparo pelo Supabase | crons `pulso-brasil-disparo` e `pulso-brasil-disparo-reserva` no Supabase do app | 04:40 e 05:15 |
| Alerta de ausência | `videos/pulso-brasil/supabase/alerta-ausencia-cron.sql` (push aos admins do app) | 05:45 |
| Disparo de reserva no Mac | `~/bin/lion-pulso-manha-diario` (launchd `com.lion.pulso-manha-diario`) | 05:10 e 05:40 |
| Publicar no app | `scripts/pulso-news/publicar.mjs` do Pulso-Do-Campo; na nuvem, a versão fixada em `videos/pulso-brasil/assets/publicador.json` | o workflow, com gates verdes |
| Push do episódio | cron `push-pulso-news-diario` no Supabase do app | cron de hora em hora, das 06:00 às 15:00 |
| Semanal | `tools/pulso-semanal/` (launchd `com.lion.pulso-news-semanal`) | domingo |

Não existe outro vídeo nem outro molde. Os projetos HyperFrames de 10/2026, marketing, institucional
e o diário local do Mac (`agendado.sh`) foram excluídos em 01/12/2026 por pedido do dono ("vídeos
horríveis"); estão só no histórico do Git (último commit com eles: `f70ee6a`). Não
ressuscitar, copiar nem usar de referência. O gerador antigo `scripts/pulso-news/diario` e o workflow
`pulso-news-diario.yml` do repo do app estão desligados desde 25/11/2026.

## Design

- O visual do vídeo é o de `videos/pulso-brasil/DESIGN.md`. Implemente o que está lá; não invente
  estilo, paleta, fonte ou layout.
- **Sempre, antes de mexer no visual** (dono, 16/12/2026): abra `videos/pulso-brasil/referencia/aprovados.jpg` e leia
  "Referência visual obrigatória" no `DESIGN.md`. São os vídeos aprovados pelo dono; todo vídeo novo segue esse estilo.
- Codex e Cursor implementam mudança já especificada em `DESIGN.md`; decisão de design nova é do
  dono e entra no `DESIGN.md` antes do código.
- Mudança visual só mescla com a folha de quadros conferida contra o `DESIGN.md` (seção "Como
  provar").
- Não é anúncio: peça para Meta Ads não mora neste repo.

## Verificação

- `cd videos/pulso-brasil && python3 -m unittest discover -s testes -v`
- `cd videos/pulso-brasil/video && npx tsc --noEmit` (com `npm ci` feito)
- `cd videos/pulso-brasil && python3 testes/visual.py` (mudança visual; precisa de numpy, ffmpeg e `npm ci` feito)
- Render e gates: `videos/pulso-brasil/README.md`.

## Limites

- Não disparar o workflow nem publicar episódio sem pedido do dono; não gerar voz nova fora do
  teto (`PULSO_ELEVEN_TETO`).
- Sem segredo, `.env` ou chave em arquivo; o `.env.example` só lista nomes.
