# pulso-conteudo

Casa única do **Pulso Brasil**, o vídeo diário que entra no app Pulso do Campo (aparece no app
como "Pulso News"), e do resumo semanal. Mapa, design e limites para agentes: `AGENTS.md`.

| Pasta | O que é |
|---|---|
| `videos/pulso-brasil/` | molde do vídeo diário (Remotion), pauta, gates e testes; visual em `DESIGN.md` |
| `.github/workflows/pulso-brasil-diario.yml` | gera, confere e publica o episódio do dia, 05:30 Cuiabá |
| `tools/pulso-semanal/` | resumo de domingo |
| `tools/pulso_news_app.py` | pacote aprovado → catálogo do app (abaixo) |
| `arquivo/` | tudo que não é o pipeline atual, só leitura (`arquivo/README.md`) |

- Saída de render não entra no Git (`.gitignore`).
- Caminhos de binário opcionais: `.env.example`.

## De onde veio

Importado da `main` do Pulso-Do-Campo em `bd08277` (19/10/2026), para o app ficar só com código.
Em 01/12/2026 os projetos HyperFrames, marketing e institucional foram para `arquivo/` e o diário
local do Mac foi desligado: o vídeo do app sai só do workflow acima.

## Distribuição do Pulso News

A skill Codex `.agents/skills/pulso-publicar/` reúne o procedimento assistido de
publicação no Instagram e catálogo do app. O helper `scripts/workflow.py` dessa
skill executa somente preflight e plano de retomada, sem rede ou escrita no episódio.
Não é um publicador autônomo nem uma agenda; os canais são operados pelo agente
com a autorização vigente e os gates do pipeline. Recibos existentes impedem
republicar por engano. Leia o `SKILL.md` antes de usar.

### Pacote aprovado → catálogo do app

`tools/pulso_news_app.py` integra o pacote do Studio ao catálogo existente, sem
criar outro gerador, agenda, chave ou SDK. `prepare` é offline; `publish` usa a
sessão já autenticada do Supabase CLI no projeto fixo do Pulso. Não altera código
do app, schema, RLS nem dispara push manual. O app já lê o catálogo remoto: não
precisa de novo binário para cada episódio.

```sh
python3 tools/pulso_news_app.py prepare /caminho/episodio \
  --snapshot qa/backup-app-completo.json --replace-id ID_ANTERIOR
python3 -m unittest discover -s tools -p 'test_pulso_news_app.py'
```

O snapshot completo é obtido por SELECT no projeto confirmado. O pacote exige
manifesto, capa, metadados, crítico no hash do vídeo e `out/pronto-app.json` com
G-PESQUISA/G0/G1/G2/G3/G4/G3-mix/visual/editorial e hashes das provas. Plano e SQL
ficam no episódio, fora deste repo. O SQL exige parecer independente no próprio
hash em `qa/revisao-sql.json` (`aprovado: true`, `sql_sha256`). Antes de publicar,
confira autorizações e ownership vigentes; arquivo de parecer não concede acesso.

```sh
python3 tools/pulso_news_app.py publish /caminho/episodio
```

O G6 canônico continua obrigatório. Exceção só com autorização **específica** do
dono no chat e recibo vinculado ao ID/hash desta edição, não reutilizável, passado
por `--g6-authorization qa/autorizacao-g6-app.json`. Falha não vira dispensa
automática. Não replique credenciais para fazer o G6 funcionar.

Dia ocupado não é substituído implicitamente. Troca autorizada preserva a edição
anterior como rascunho, sem apagar mídia; compara e trava o snapshot completo na
mesma transação do INSERT. A publicação grava backup, journal antes de enviar,
confere bytes/hashes públicos e leitura como `anon`, então combina os recibos dos
canais atomicamente. Falha deixa `uncertain`: reconciliar, nunca reenviar às cegas.
Não usar `retirar` para esta troca: esse comando apaga mídia.

Produtor único: o workflow `pulso-brasil-diario.yml`. Antes de gastar voz numa edição manual,
consulte o catálogo do dia. Uma rotina instalada não prova que a edição futura passou nos gates
ou foi publicada.
