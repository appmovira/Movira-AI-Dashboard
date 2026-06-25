-- movira-ai-insights · persistencia de insights y feedback
-- Ejecutar en el SQL Editor de Supabase (proyecto único del ecosistema).

-- Historial de insights generados (auditoría + "lo que te dijimos antes")
create table if not exists insight_log (
  ins_id             uuid primary key default gen_random_uuid(),
  ins_emp_id_empresa uuid not null references empresa(emp_id_empresa) on delete cascade,
  ins_periodo_desde  date not null,
  ins_periodo_hasta  date not null,
  ins_grafo_hash     text not null,
  ins_tipo           text not null,
  ins_severidad      text not null,
  ins_titulo         text not null,
  ins_detalle        text,
  ins_payload        jsonb not null,
  ins_modo           text not null,
  ins_modelo         text,
  ins_fecha_creacion timestamptz not null default now()
);
create index if not exists idx_insight_log_empresa  on insight_log (ins_emp_id_empresa, ins_fecha_creacion desc);
create index if not exists idx_insight_log_hash     on insight_log (ins_grafo_hash);

-- Feedback de la empresa (loop de aprendizaje / calibración)
create table if not exists insight_feedback (
  inf_id             uuid primary key default gen_random_uuid(),
  inf_ins_id         uuid references insight_log(ins_id) on delete cascade,
  inf_emp_id_empresa uuid not null,
  inf_util           boolean not null,
  inf_comentario     text,
  inf_fecha_creacion timestamptz not null default now()
);

-- RLS: cada empresa solo ve lo suyo. Ajustar la función de membresía al patrón del ecosistema.
alter table insight_log      enable row level security;
alter table insight_feedback enable row level security;

-- NOTA: las políticas dependen de la función de pertenencia empresa↔usuario del ecosistema
-- (p. ej. fcn_usuario_pertenece_empresa). Reemplazar el USING/ WITH CHECK según corresponda.
-- create policy "insight_log_select_propio" on insight_log for select
--   using (fcn_usuario_pertenece_empresa(ins_emp_id_empresa));
-- create policy "insight_feedback_insert_propio" on insight_feedback for insert
--   with check (fcn_usuario_pertenece_empresa(inf_emp_id_empresa));
