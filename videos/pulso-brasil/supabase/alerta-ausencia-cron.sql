-- alerta-ausencia-cron.sql — alerta do Pulso Brasil no Supabase do app (projeto jgsmgvplwhisapvuqcji).
-- Aplicado à mão em 16/12/2026, por pedido do dono. Não é migration; rodar de novo só recria o job.
--
-- Às 09:45 UTC (05:45 em Cuiabá, UTC-4, sem horário de verão) grava até dois alertas em
-- app_private.ops_alerts:
--   1. sem episódio: nenhum episódio do dia com status publicado em public.pulso_news_episodios;
--   2. disparo não rodou: nenhum pedido dos jobs pulso-brasil-disparo e pulso-brasil-disparo-reserva
--      no dia (job desligado, ou segredo fora do Vault: nesse caso o job "passa" sem chamar nada).
--      Pedido recusado pelo GitHub (401, 404, 422) já vira alerta pelo próprio ops-cron-health.
-- Canal: o ops-cron-health das 05:50 manda o push aos celulares dos admins do app, antes do push do
-- episódio das 06:00. Se o push falhar, ele avisa pelo ping externo (OPS_ALERT_PING_URL), que também
-- acusa quando o pg_cron inteiro para.
--
-- O kind é cron_failed porque o coletor só devolve os kinds que conhece. O push mostra o ref até o
-- último ":"; por isso o ref é a frase, e o dia no fim vai sem hífen (com hífen, o resumo do app
-- trataria como cotação atrasada).

select cron.unschedule('pulso-brasil-alerta-ausencia')
  where exists (select 1 from cron.job where jobname = 'pulso-brasil-alerta-ausencia');

select cron.schedule('pulso-brasil-alerta-ausencia', '45 9 * * *', $$
  WITH h AS (SELECT (now() AT TIME ZONE 'America/Cuiaba')::date AS dia)
  INSERT INTO app_private.ops_alerts (kind, ref, detail)
  SELECT 'cron_failed',
         'Pulso Brasil sem episódio publicado em ' || to_char(h.dia, 'DD/MM') || ' até 05h45:' || to_char(h.dia, 'YYYYMMDD'),
         'Nenhum episódio publicado no catálogo do app para o dia.'
  FROM h
  WHERE NOT EXISTS (SELECT 1 FROM public.pulso_news_episodios e
                    WHERE e.publicado_em = h.dia AND e.status = 'publicado')
  UNION ALL
  SELECT 'cron_failed',
         'Disparo do Pulso Brasil não rodou em ' || to_char(h.dia, 'DD/MM') || ':' || to_char(h.dia, 'YYYYMMDD'),
         'Nenhum pedido dos jobs pulso-brasil-disparo e pulso-brasil-disparo-reserva no dia.'
  FROM h
  WHERE NOT EXISTS (SELECT 1 FROM app_private.ops_http_requests r
                    WHERE r.job_name IN ('pulso-brasil-disparo', 'pulso-brasil-disparo-reserva')
                      AND (r.created_at AT TIME ZONE 'America/Cuiaba')::date = h.dia)
  ON CONFLICT (kind, ref) DO NOTHING;
$$);

-- Conferência: 3 linhas ativas (40 8, 15 9 e 45 9).
-- select jobname, schedule, active from cron.job where jobname like 'pulso-brasil%';
-- Alertas e hora do aviso:
-- select ref, created_at, notified_at from app_private.ops_alerts
--  where ref like '%Pulso Brasil%' order by id desc limit 5;
-- Desligar: select cron.unschedule('pulso-brasil-alerta-ausencia');
