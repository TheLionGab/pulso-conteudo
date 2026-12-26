# Pulso Brasil

Da pasta deste molde: `./pulso-brasil.sh caminho/episodio.json`. No sucesso, o
comando imprime o MP4 em `$TMPDIR/pulso-brasil.*/out/`, junto com capa, manifesto,
`ep.json` e `legenda-instagram.txt`. Não publica nem agenda.

- Use os JSONs de `exemplos/` para montar a pauta. O roteiro é uma lista de
  `[id_da_cena, texto, pausa_em_segundos]`; `[cue]` marca o tempo e
  `*{42%|quarenta e dois por cento}*` separa a tela da fala. A última cena é
  `fecho_app`. Os exemplos reproduzem dados e texto do molde de soja (04/11) e
  reconstituem a pauta de chuva/soja (02/11) a partir do vídeo arquivado.
- Ao lado do JSON, deixe `dossie.json` e `fontes/` com as cópias que o G1
  exige (ou aponte `PULSO_DOSSIE` e `PULSO_FONTES`). O G5 também aplica o
  contrato de frescor da versão local do app ao dossiê. Os exemplos são fixtures
  editoriais; os snapshots e o cache de voz históricos não estão no Git.
- Mantenha `PULSO_HISTORICO` apontando para o JSONL de publicados, com data,
  pauta_id, tema, título e números-chave (mesmo formato do episódio). O
  `historico.jsonl` incluído é uma lista parcial de casos conhecidos, não uma
  sincronização do feed. O render não acrescenta registros: só entra o
  que tiver sido publicado.
- Instale FFmpeg, Node e as dependências em `video/` (`npm install` para gerar
  o lock se ausente; depois `npm ci`). Use Python ≥3.11 com `numpy`,
  `soundfile`; `PULSO_PYTHON` pode apontar ao ambiente virtual. O G3 usa
  `sherpa-onnx` com `PULSO_MODELOS` (pasta com `sherpa-onnx-whisper-small/`, preferido, ou `sherpa-onnx-whisper-base/`)
  ou, sem ele, `whisper-cli` com `PULSO_WHISPER_MODELO` (um `ggml-*.bin`).
  `PULSO_CHROME` aponta um chrome-headless-shell já baixado. O G5 usa a
  `origin/main` **local** do checkout `PULSO_APP_REPO` (padrão:
  `~/Developer/Pulso-Do-Campo`), em dry-run.
- Trave as fontes do dossiê uma vez, na pasta do episódio:
  `python3 -I gates/g1_dossie.py <pasta> --travar`. O pipeline reprova
  cópia sem trava, e `numeros_chave` fora do dossiê provado.
- `PULSO_ACERVO` altera a raiz do iCloud `Pulso-Videos-Arquivo`.
- Take novo: copie para `fundos-omni/` do acervo do iCloud, envie o mesmo arquivo ao bucket privado `pulso-acervo` no
  mesmo caminho (`supabase storage cp … ss:///pulso-acervo/fundos-omni/<nome>.mp4 --linked --experimental`) e só
  então inclua em `assets/manifest.json`, `config/clipes.json` (se mostra cultura) e `CLIPES`. Sem o arquivo no
  bucket, o workflow para no passo do acervo.
- Publicador do app na nuvem: o workflow lê `publicar.mjs` e `frescor.mjs` do bucket `pulso-acervo`, pasta
  `publicador/`, com o sha256 de `assets/publicador.json` (`diario/obter_publicador.py`), sem chave do GitHub. Mudou um
  deles na `main` do Pulso-Do-Campo: envie a versão nova como `publicador/<nome>-<12 primeiros do sha256>.mjs`
  (`supabase storage cp`, como no take novo) e troque o item do JSON na mesma PR. No Mac, vale a `origin/main` local.
  `assets/obter.sh <public>` recupera a trilha e os clipes do manifesto.
  A síntese usa o cache em `PULSO_CACHE_VOZ` (padrão
  `~/Library/Caches/Pulso-Brasil/voz`). Voz oficial: ElevenLabs
  (`config/voz.json`, a mesma do app). Sem cache completo, só sintetiza com
  `ELEVENLABS_API_KEY` já no ambiente, até `PULSO_ELEVEN_TETO` caracteres
  novos (padrão 2500). Nunca troca de voz.

Diário na nuvem: `.github/workflows/pulso-brasil-diario.yml` roda o mesmo
`pulso-brasil.sh` no GitHub Actions (dados por `diario/coletar_dados.py`, acervo do bucket privado
`pulso-acervo` por `assets/baixar_acervo.py`, modelo sherpa-onnx do release do
k2-fsa). Agenda: **04:40 e, de reserva, 05:20 Cuiabá** (publicar automático com `PULSO_PUBLICAR_AGENDADO=true`).
O Supabase do app também dispara o workflow às 04:40 e 05:15 (`pulso-brasil-disparo` e `pulso-brasil-disparo-reserva`, em
`supabase/manual/pulso-brasil-disparo-cron.sql` do Pulso-Do-Campo), porque o schedule do GitHub atrasa.
Alerta às **05:45**: sem episódio publicado no dia, ou sem pedido de disparo, os admins do app recebem push às 05:50
(`supabase/alerta-ausencia-cron.sql`, nesta pasta).
Push no app: cron de hora em hora, das 06:00 às 15:00 (`push-pulso-news-diario`, Pulso-Do-Campo). Reserva no Mac:
`~/bin/lion-pulso-manha-diario` + `com.lion.pulso-manha-diario.plist` (05:10 e 05:40).

Roteiro diário: `diario/escrever_giro.py <pasta> <AAAA-MM-DD> [historico.jsonl]`, o giro do dia (`DESIGN.md`, "Giro
do dia"). `diario/coletar_dados.py` lê os feeds dos portais (`FEEDS_PORTAIS`) e, quando o resumo do feed é curto, o começo
da própria matéria. `diario/noticias.py` escolhe as notícias de `fontes/portais-agro.json` por regra (relevância para MT,
até 4 por portal, sem repetir em 7 dias); o Gemini redige (`GEMINI_API_KEY`) e os gates do render conferem, com até 9 tentativas; sem
Gemini, a reserva monta com as frases dos portais, citados; sem 3 temas bons no dia sai 4 e o workflow usa
`diario/escrever_episodio.py` (episódio de preço). IMEA velho ou ausente não derruba o dia: o giro sai sem preço, e só
sem giro o dia fica sem episódio, com o motivo em `sem-episodio.txt`. `roteiro-origem.txt` diz quem escreveu, e o workflow abre issue
quando não foi o Gemini. As instruções de redação são o `PROMPT` do script.
O diário local do Mac (`agendado.sh`, 13:30) foi excluído em 01/12/2026; o diário roda só no workflow.
Visual: `DESIGN.md` nesta pasta, com os vídeos aprovados em `referencia/aprovados.jpg`.
`exemplos/2026-11-24-dolar-soja/` é o episódio-exemplo (forma e prova do workflow).

Verificação offline: `python3 -m unittest discover -s testes -v`.
Com as dependências Node instaladas: `cd video && npx tsc --noEmit`.
Teste visual: `python3 testes/visual.py` renderiza cenas reais sobre filmagem branca e mede contraste, tamanho do número,
faixa da legenda e entrada do preço com a voz. `--props <props.json> --public <video/public>` mede um render já feito.
