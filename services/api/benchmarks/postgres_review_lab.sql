-- Reviewed only offline. One-time bootstrap on the separately approved, isolated lab.
BEGIN;
DO $$
BEGIN
  IF current_database() <> 'samadhan_phase4_lab' OR session_user <> 'samadhan_lab_operator'
     OR inet_server_addr() IS DISTINCT FROM inet '127.0.0.1'
     OR inet_server_port() NOT BETWEEN 49152 AND 65535
     OR current_setting('cluster_name') <> current_setting('samadhan.approved_lab_id')
     OR current_setting('samadhan.approved_lab_id')::uuid IS NULL
     OR (SELECT version_num FROM public.alembic_version) IS DISTINCT FROM '0d74c4a21f88'
     OR EXISTS (SELECT FROM public.rag_release_domains WHERE status <> 'disabled')
  THEN RAISE EXCEPTION 'Invalid isolated review lab'; END IF;
END $$;

CREATE ROLE samadhan_probe_reviewer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE samadhan_probe_observer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE samadhan_probe_definer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE ALL ON DATABASE samadhan_phase4_lab FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, samadhan_probe_reviewer, samadhan_probe_observer;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
CREATE SCHEMA review_ops;
REVOKE ALL ON SCHEMA review_ops FROM PUBLIC;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
CREATE TABLE review_ops.operator_binding (
    login_name name PRIMARY KEY, actor_id varchar(36) NOT NULL UNIQUE REFERENCES public.users(id)
);
CREATE TABLE review_ops.maintenance_fence (
    singleton boolean PRIMARY KEY CHECK(singleton), fenced boolean NOT NULL
);
INSERT INTO review_ops.maintenance_fence VALUES(true,true);
GRANT USAGE ON SCHEMA review_ops,public TO samadhan_probe_definer;
GRANT CREATE ON SCHEMA review_ops TO samadhan_probe_definer;
GRANT CONNECT ON DATABASE samadhan_phase4_lab TO samadhan_probe_reviewer,samadhan_probe_observer;
GRANT SELECT ON review_ops.operator_binding, review_ops.maintenance_fence,
    public.users,public.user_roles,public.roles,public.role_permissions,public.permissions,
    public.rag_review_mandates,public.rag_release_domains,public.historical_grievances,
    public.rag_review_sources,public.dataset_import_runs,public.rag_historical_approvals,
    public.rag_resolution_attestations TO samadhan_probe_definer;
-- PostgreSQL requires UPDATE privilege for SELECT FOR SHARE/UPDATE.
GRANT UPDATE(fenced) ON review_ops.maintenance_fence TO samadhan_probe_definer;
GRANT UPDATE(epoch) ON public.rag_release_domains TO samadhan_probe_definer;
GRANT UPDATE(status,active_slot) ON public.rag_historical_approvals,public.rag_resolution_attestations TO samadhan_probe_definer;
GRANT INSERT ON public.rag_review_decisions TO samadhan_probe_definer;

CREATE FUNCTION review_ops.withdraw_revision(p_domain varchar,p_epoch bigint,p_doc varchar,
    p_digest varchar,p_att varchar,p_correlation uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    d public.rag_release_domains%ROWTYPE;
    a public.rag_historical_approvals%ROWTYPE;
    h public.historical_grievances%ROWTYPE;
    who varchar;
    checksum varchar;
    capability varchar := CASE WHEN p_att IS NULL THEN 'revoke' ELSE 'withdraw' END;
BEGIN
    IF (SELECT fenced FROM review_ops.maintenance_fence WHERE singleton FOR SHARE) IS DISTINCT FROM false
        THEN RAISE EXCEPTION 'Maintenance fence' USING ERRCODE='42501'; END IF;
    SELECT * INTO STRICT d FROM public.rag_release_domains WHERE dataset=p_domain FOR UPDATE;
    IF d.epoch IS DISTINCT FROM p_epoch THEN RAISE EXCEPTION 'Stale review'; END IF;
    SELECT * INTO STRICT a FROM public.rag_historical_approvals
      WHERE id=p_doc AND domain_id=d.id AND digest=p_digest AND status='approved' AND active_slot=1;
    SELECT * INTO STRICT h FROM public.historical_grievances WHERE id=a.historical_id;
    SELECT u.id INTO who FROM review_ops.operator_binding b JOIN public.users u ON u.id=b.actor_id
      WHERE b.login_name=session_user AND u.is_active;
    IF who IS NULL OR NOT EXISTS (
      SELECT FROM public.user_roles ur JOIN public.roles r ON (r.id,r.scope_type)=(ur.role_id,ur.scope_type)
      JOIN public.role_permissions rp ON rp.role_id=r.id JOIN public.permissions p ON p.id=rp.permission_id
      JOIN public.rag_review_mandates m ON (m.actor_id,m.department_id)=(ur.user_id,ur.department_id)
      WHERE ur.user_id=who AND ur.department_id=h.department_id AND r.code IN ('officer','department_admin')
        AND p.code='grievance.read_department' AND m.dataset=d.dataset AND m.operation=capability
    ) THEN RAISE EXCEPTION 'Review unavailable' USING ERRCODE='42501'; END IF;
    SELECT i.checksum INTO STRICT checksum FROM public.rag_review_sources s
      JOIN public.dataset_import_runs i ON i.id=s.import_id WHERE s.historical_id=h.id
       AND s.dataset=d.dataset AND s.department_id=h.department_id AND s.category_id=h.category_id
       AND i.dataset_name='mock_grievance_history' AND i.status='completed';
    UPDATE public.rag_resolution_attestations SET status='revoked',active_slot=NULL
       WHERE domain_id=d.id AND document_revision=a.id AND active_slot=1 AND (p_att IS NULL OR id=p_att);
    IF p_att IS NOT NULL AND NOT FOUND THEN RAISE EXCEPTION 'Inactive attestation'; END IF;
    IF p_att IS NULL THEN
      UPDATE public.rag_historical_approvals SET status='revoked',active_slot=NULL WHERE id=a.id;
    END IF;
    INSERT INTO public.rag_review_decisions(id,actor_id,operation,domain_id,historical_id,department_id,
       category_id,document_revision,attestation_id,digest,import_checksum,dataset_version,policy_version,
       reason,correlation_id) VALUES(gen_random_uuid()::text,who,capability,d.id,h.id,h.department_id,
       h.category_id,a.id,p_att,a.digest,checksum,a.dataset_version,a.policy_version,
       CASE WHEN p_att IS NULL THEN 'approval_withdrawn' ELSE 'corroboration_withdrawn' END,p_correlation::text);
    UPDATE public.rag_release_domains SET epoch=epoch+1 WHERE id=d.id;
END
$fn$;
ALTER FUNCTION review_ops.withdraw_revision(varchar,bigint,varchar,varchar,varchar,uuid) OWNER TO samadhan_probe_definer;
REVOKE ALL ON FUNCTION review_ops.withdraw_revision(varchar,bigint,varchar,varchar,varchar,uuid) FROM PUBLIC;
GRANT USAGE ON SCHEMA review_ops TO samadhan_probe_reviewer,samadhan_probe_observer;
GRANT EXECUTE ON FUNCTION review_ops.withdraw_revision(varchar,bigint,varchar,varchar,varchar,uuid) TO samadhan_probe_reviewer;
CREATE VIEW review_ops.release_health AS SELECT count(*) AS domains,
    count(*) FILTER (WHERE status='enabled') AS enabled_domains FROM public.rag_release_domains;
GRANT SELECT ON review_ops.release_health TO samadhan_probe_observer;
-- A short-lived validated intent is transport from the application. It grants no evidence access.
CREATE ROLE samadhan_probe_preparer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE TABLE review_ops.prepared_intent (
    id uuid PRIMARY KEY, domain_id varchar(36) NOT NULL REFERENCES public.rag_release_domains(id),
    expected_epoch bigint NOT NULL, actor_id varchar(36) NOT NULL REFERENCES public.users(id),
    operation text NOT NULL CHECK(operation IN ('approve','attest')),
    historical_id varchar(36) NOT NULL REFERENCES public.rag_review_sources(historical_id),
    department_id varchar(36) NOT NULL, category_id varchar(36) NOT NULL,
    document_revision uuid NOT NULL, digest text NOT NULL CHECK(digest ~ '^[0-9a-f]{64}$'),
    dataset_version varchar(128) NOT NULL, policy_version varchar(128) NOT NULL,
    import_checksum text NOT NULL CHECK(import_checksum ~ '^[0-9a-f]{64}$'),
    corroboration_digest text, correlation_id uuid NOT NULL, expires timestamptz NOT NULL,
    CHECK((operation='approve' AND corroboration_digest IS NULL) OR
          (operation='attest' AND corroboration_digest IS NOT NULL AND corroboration_digest ~ '^[0-9a-f]{64}$'))
);
GRANT USAGE ON SCHEMA review_ops TO samadhan_probe_preparer;
GRANT INSERT ON review_ops.prepared_intent TO samadhan_probe_preparer;
GRANT SELECT,DELETE ON review_ops.prepared_intent TO samadhan_probe_definer;
GRANT SELECT ON public.categories,public.rag_review_decisions TO samadhan_probe_definer;
GRANT INSERT ON public.rag_historical_approvals,public.rag_resolution_attestations TO samadhan_probe_definer;

CREATE FUNCTION review_ops.commit_review(p_intent uuid) RETURNS varchar
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $fn$
DECLARE
    t review_ops.prepared_intent%ROWTYPE;
    d public.rag_release_domains%ROWTYPE;
    prior varchar(36);
    att varchar(36);
    original_approver varchar(36);
BEGIN
    IF (SELECT fenced FROM review_ops.maintenance_fence WHERE singleton FOR SHARE) IS DISTINCT FROM false
        THEN RAISE EXCEPTION 'Maintenance fence' USING ERRCODE='42501'; END IF;
    DELETE FROM review_ops.prepared_intent WHERE id=p_intent RETURNING * INTO STRICT t;
    SELECT * INTO STRICT d FROM public.rag_release_domains WHERE id=t.domain_id FOR UPDATE;
    IF t.expires <= clock_timestamp() OR t.expires > clock_timestamp()+interval '5 minutes'
       OR t.expected_epoch <> d.epoch OR d.dataset <> 'fictional_fixture' OR t.dataset_version <> t.import_checksum
       OR NOT EXISTS(SELECT FROM review_ops.operator_binding b JOIN public.users u ON b.actor_id=u.id
          JOIN public.user_roles ur ON ur.user_id=u.id JOIN public.roles r ON (r.id,r.scope_type)=(ur.role_id,ur.scope_type)
          JOIN public.role_permissions rp ON rp.role_id=r.id JOIN public.permissions p ON p.id=rp.permission_id
          JOIN public.rag_review_mandates m ON (m.actor_id,m.department_id)=(ur.user_id,ur.department_id)
          WHERE b.login_name=session_user AND u.id=t.actor_id AND u.is_active AND ur.department_id=t.department_id
          AND r.code IN ('officer','department_admin') AND p.code='grievance.read_department'
          AND m.dataset=d.dataset AND m.operation=t.operation)
       THEN RAISE EXCEPTION 'Review unavailable' USING ERRCODE='42501'; END IF;
    IF NOT EXISTS(SELECT FROM public.historical_grievances h JOIN public.categories c ON c.id=h.category_id
       JOIN public.rag_review_sources s ON s.historical_id=h.id JOIN public.dataset_import_runs i ON i.id=s.import_id
       WHERE h.id=t.historical_id AND (h.category_id,h.department_id)=(t.category_id,t.department_id)
       AND (s.category_id,s.department_id)=(t.category_id,t.department_id) AND s.dataset=d.dataset
       AND h.source_payload->>'grievance_id'=h.external_id AND h.source_payload->>'sensitive'='False'
       AND h.source_payload->>'identity_hiding'='False' AND c.is_sensitive IS FALSE AND c.is_identity_hiding IS FALSE
       AND i.dataset_name='mock_grievance_history' AND i.status='completed' AND i.checksum=t.import_checksum)
       THEN RAISE EXCEPTION 'Source unavailable'; END IF;
    SELECT id INTO prior FROM public.rag_historical_approvals WHERE domain_id=d.id
       AND historical_id=t.historical_id AND active_slot=1;
    IF t.operation='approve' THEN
       IF prior IS NOT NULL THEN
          UPDATE public.rag_resolution_attestations SET active_slot=NULL,status='revoked'
             WHERE domain_id=d.id AND document_revision=prior AND active_slot=1;
          UPDATE public.rag_historical_approvals SET active_slot=NULL,status='revoked' WHERE id=prior;
       END IF;
       INSERT INTO public.rag_historical_approvals(id,domain_id,historical_id,digest,dataset_version,
          policy_version,status,active_slot) VALUES(t.document_revision::text,d.id,t.historical_id,t.digest,
          t.dataset_version,t.policy_version,'approved',1);
    ELSE
       SELECT j.actor_id INTO STRICT original_approver FROM public.rag_review_decisions j
          JOIN public.rag_historical_approvals a ON a.id=j.document_revision
          WHERE j.operation='approve' AND a.id=prior AND a.id=t.document_revision::text AND a.digest=t.digest
          AND j.historical_id=t.historical_id AND j.domain_id=d.id AND j.digest=t.digest
          AND j.import_checksum=t.import_checksum AND j.department_id=t.department_id AND j.category_id=t.category_id
          AND (a.dataset_version,a.policy_version)=(t.dataset_version,t.policy_version);
       IF original_approver=t.actor_id THEN RAISE EXCEPTION 'Independent attestation required' USING ERRCODE='42501'; END IF;
       UPDATE public.rag_resolution_attestations SET active_slot=NULL,status='revoked'
          WHERE domain_id=d.id AND document_revision=prior AND active_slot=1;
       att:=gen_random_uuid()::text;
       INSERT INTO public.rag_resolution_attestations(id,domain_id,historical_id,document_revision,digest,
          status,active_slot) VALUES(att,d.id,t.historical_id,prior,t.digest,'approved',1);
    END IF;
    INSERT INTO public.rag_review_decisions(id,actor_id,operation,domain_id,historical_id,department_id,
       category_id,document_revision,attestation_id,digest,import_checksum,dataset_version,policy_version,
       reason,correlation_id,corroboration_digest) VALUES(gen_random_uuid()::text,t.actor_id,t.operation,d.id,
       t.historical_id,t.department_id,t.category_id,t.document_revision::text,att,t.digest,t.import_checksum,
       t.dataset_version,t.policy_version,CASE WHEN t.operation='approve' THEN 'sanitized_projection_reviewed'
       ELSE 'resolution_corroborated' END,t.correlation_id::text,t.corroboration_digest);
    UPDATE public.rag_release_domains SET epoch=epoch+1 WHERE id=d.id;
    RETURN coalesce(att,t.document_revision::text);
END
$fn$;
ALTER FUNCTION review_ops.commit_review(uuid) OWNER TO samadhan_probe_definer;
REVOKE ALL ON FUNCTION review_ops.commit_review(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION review_ops.commit_review(uuid) TO samadhan_probe_reviewer;
REVOKE CREATE ON SCHEMA review_ops FROM samadhan_probe_definer;
GRANT CONNECT ON DATABASE samadhan_phase4_lab TO samadhan_probe_preparer;
COMMIT;
