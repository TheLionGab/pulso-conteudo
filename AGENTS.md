# AGENTS.md — pulso-conteudo

Responder ao dono em português. Regras globais: `/Users/mac/AGENTS.md`.

## O que é este repo

Um produto só: o **Pulso Brasil**, vídeo diário que entra no app Pulso do Campo (catálogo
`pulso_news_episodios`, mostrado no app como "Pulso News"), e o resumo semanal.

| Peça | Onde | Quem dispara |
|---|---|---|
| Molde do vídeo diário | `videos/pulso-brasil/` | `.github/workflows/pulso-brasil-diario.yml`, cron `45 9 * * *` (05:45 Cuiabá) |
| Disparo de reserva no Mac | `~/bin/lion-pulso-manha-diario` (launchd `com.lion.pulso-manha-diario`) | 05:30 e 06:00 |
| Publicar no app | `scripts/pulso-news/publicar.mjs` da `main` do Pulso-Do-Campo | o workflow, com gates verdes |
| Push do episódio | cron `push-pulso-news-diario` no Supabase do app | 06:00 Cuiabá |
| Semanal | `tools/pulso-semanal/` (launchd `com.lion.pulso-news-semanal`) | domingo |

Não existe outro vídeo nem outro molde. Os projetos HyperFrames de 10/2026, marketing, institucional
e o diário local do Mac (`agendado.sh`) foram excluídos em 01/12/2026 por pedido do dono ("vídeos
horríveis"); estão só no histórico do Git (último commit com eles: `f70ee6a`). Não
ressuscitar, copiar nem usar de referência. O gerador antigo `scripts/pulso-news/diario` e o workflow
`pulso-news-diario.yml` do repo do app estão desligados desde 25/11/2026.

## Design

- O visual do vídeo é o de `videos/pulso-brasil/DESIGN.md`. Implemente o que está lá; não invente
  estilo, paleta, fonte ou layout.
- Codex e Cursor implementam mudança já especificada em `DESIGN.md`; decisão de design nova é do
  dono e entra no `DESIGN.md` antes do código.
- Mudança visual só mescla com a folha de quadros conferida contra o `DESIGN.md` (seção "Como
  provar").
- Não é anúncio: peça para Meta Ads não mora neste repo.

## Verificação

- `cd videos/pulso-brasil && python3 -m unittest discover -s testes -v`
- `cd videos/pulso-brasil/video && npx tsc --noEmit` (com `npm ci` feito)
- Render e gates: `videos/pulso-brasil/README.md`.

## Limites

- Não disparar o workflow nem publicar episódio sem pedido do dono; não gerar voz nova fora do
  teto (`PULSO_ELEVEN_TETO`).
- Sem segredo, `.env` ou chave em arquivo; o `.env.example` só lista nomes.
