\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE estibaq_lab_reader NOLOGIN;
CREATE SCHEMA estibaq_lab;
CREATE TABLE estibaq_lab.memberships (principal name, tenant text, PRIMARY KEY(principal,tenant));
CREATE TABLE estibaq_lab.complaints (id integer PRIMARY KEY, tenant text NOT NULL, body text NOT NULL);
CREATE ROLE estibaq_lab_a NOLOGIN;
CREATE ROLE estibaq_lab_b NOLOGIN;
GRANT estibaq_lab_reader TO estibaq_lab_a, estibaq_lab_b;
INSERT INTO estibaq_lab.memberships VALUES ('estibaq_lab_a','a'),('estibaq_lab_b','b');
INSERT INTO estibaq_lab.complaints VALUES (1,'a','synthetic a'),(2,'b','synthetic b');
GRANT USAGE ON SCHEMA estibaq_lab TO estibaq_lab_reader;
GRANT SELECT ON estibaq_lab.memberships TO estibaq_lab_reader;
GRANT SELECT, INSERT, UPDATE, DELETE ON estibaq_lab.complaints TO estibaq_lab_reader;
ALTER TABLE estibaq_lab.memberships ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_membership ON estibaq_lab.memberships FOR SELECT TO estibaq_lab_reader USING (principal=current_user);
ALTER TABLE estibaq_lab.complaints ENABLE ROW LEVEL SECURITY;
ALTER TABLE estibaq_lab.complaints FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON estibaq_lab.complaints TO estibaq_lab_reader
USING (tenant IN (SELECT m.tenant FROM estibaq_lab.memberships m WHERE m.principal=current_user))
WITH CHECK (tenant IN (SELECT m.tenant FROM estibaq_lab.memberships m WHERE m.principal=current_user));
SET ROLE estibaq_lab_a;
DO $$ BEGIN
 IF (SELECT array_agg(id ORDER BY id) FROM estibaq_lab.complaints) IS DISTINCT FROM ARRAY[1] THEN RAISE EXCEPTION 'read isolation failed'; END IF;
 UPDATE estibaq_lab.complaints SET body='blocked' WHERE id=2;
 IF FOUND THEN RAISE EXCEPTION 'foreign update succeeded'; END IF;
 DELETE FROM estibaq_lab.complaints WHERE id=2;
 IF FOUND THEN RAISE EXCEPTION 'foreign delete succeeded'; END IF;
 BEGIN
 INSERT INTO estibaq_lab.complaints VALUES (3,'b','blocked');
 RAISE EXCEPTION 'foreign insert succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
 UPDATE estibaq_lab.complaints SET tenant='b' WHERE id=1;
 RAISE EXCEPTION 'tenant reassignment succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 INSERT INTO estibaq_lab.complaints VALUES (4,'a','allowed');
END $$;
RESET ROLE;
SET ROLE estibaq_lab_b;
DO $$ BEGIN
 IF (SELECT array_agg(id ORDER BY id) FROM estibaq_lab.complaints) IS DISTINCT FROM ARRAY[2] THEN RAISE EXCEPTION 'reverse isolation failed'; END IF;
END $$;
RESET ROLE;

-- Separate read-only exact-scope lab, not a production schema or IAM system.
CREATE ROLE estibaq_lab_c NOLOGIN;
CREATE ROLE estibaq_lab_d NOLOGIN;
GRANT estibaq_lab_reader TO estibaq_lab_c, estibaq_lab_d;
INSERT INTO estibaq_lab.memberships VALUES ('estibaq_lab_d','a');
CREATE TABLE estibaq_lab.scope_grants (
 principal name NOT NULL, tenant text NOT NULL, service text NOT NULL, channel text NOT NULL,
 valid_until timestamptz NOT NULL, revoked boolean NOT NULL DEFAULT false,
 restricted_knowledge boolean NOT NULL DEFAULT false,
 PRIMARY KEY(principal,tenant,service,channel)
);
CREATE TABLE estibaq_lab.scoped_complaints (
 id integer PRIMARY KEY, tenant text NOT NULL, service text NOT NULL, channel text NOT NULL,
 is_test boolean NOT NULL, body text NOT NULL
);
CREATE TABLE estibaq_lab.scoped_knowledge (
 id integer PRIMARY KEY, tenant text NOT NULL, service text NOT NULL, channel text NOT NULL,
 is_test boolean NOT NULL, restricted boolean NOT NULL, body text NOT NULL
);
INSERT INTO estibaq_lab.scope_grants VALUES
 ('estibaq_lab_a','a','retail','qr',statement_timestamp()+interval '1 day',false,false),
 ('estibaq_lab_a','a','retail','web',statement_timestamp()-interval '1 day',false,true),
 ('estibaq_lab_a','a','support','qr',statement_timestamp()+interval '1 day',true,true),
 ('estibaq_lab_b','b','retail','qr',statement_timestamp()+interval '1 day',false,true),
 ('estibaq_lab_c','a','retail','qr',statement_timestamp()+interval '1 day',false,true);
INSERT INTO estibaq_lab.scoped_complaints VALUES
 (11,'a','retail','qr',true,'synthetic own'),
 (12,'a','retail','web',true,'synthetic sibling channel, expired'),
 (13,'a','support','qr',true,'synthetic sibling service, revoked'),
 (14,'b','retail','qr',true,'synthetic other tenant'),
 (15,'a','retail','qr',false,'synthetic non-test marker'),
 (16,'a','support','web',true,'synthetic no grant');
INSERT INTO estibaq_lab.scoped_knowledge VALUES
 (21,'a','retail','qr',true,false,'synthetic own public'),
 (22,'a','retail','qr',true,true,'synthetic own restricted'),
 (23,'a','retail','web',true,false,'synthetic sibling channel'),
 (24,'a','support','qr',true,false,'synthetic sibling service'),
 (25,'b','retail','qr',true,false,'synthetic other tenant public'),
 (26,'b','retail','qr',true,true,'synthetic other tenant restricted'),
 (27,'a','retail','qr',false,false,'synthetic non-test marker'),
 (28,'a','support','web',true,false,'synthetic no grant');

ALTER TABLE estibaq_lab.scope_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE estibaq_lab.scope_grants FORCE ROW LEVEL SECURITY;
CREATE POLICY own_grants ON estibaq_lab.scope_grants FOR SELECT TO estibaq_lab_reader
 USING (principal=current_user);
GRANT SELECT ON estibaq_lab.scope_grants,estibaq_lab.scoped_complaints,estibaq_lab.scoped_knowledge TO estibaq_lab_reader;
ALTER TABLE estibaq_lab.scoped_complaints ENABLE ROW LEVEL SECURITY;
ALTER TABLE estibaq_lab.scoped_complaints FORCE ROW LEVEL SECURITY;
CREATE POLICY scoped_complaint_read ON estibaq_lab.scoped_complaints FOR SELECT TO estibaq_lab_reader
 USING (is_test AND EXISTS (
  SELECT 1 FROM estibaq_lab.scope_grants g
  JOIN estibaq_lab.memberships m ON m.principal=g.principal AND m.tenant=g.tenant
  WHERE g.principal=current_user AND g.tenant=scoped_complaints.tenant
    AND g.service=scoped_complaints.service AND g.channel=scoped_complaints.channel
    AND NOT g.revoked AND g.valid_until>statement_timestamp()
 ));
ALTER TABLE estibaq_lab.scoped_knowledge ENABLE ROW LEVEL SECURITY;
ALTER TABLE estibaq_lab.scoped_knowledge FORCE ROW LEVEL SECURITY;
CREATE POLICY scoped_knowledge_read ON estibaq_lab.scoped_knowledge FOR SELECT TO estibaq_lab_reader
 USING (is_test AND EXISTS (
  SELECT 1 FROM estibaq_lab.scope_grants g
  JOIN estibaq_lab.memberships m ON m.principal=g.principal AND m.tenant=g.tenant
  WHERE g.principal=current_user AND g.tenant=scoped_knowledge.tenant
    AND g.service=scoped_knowledge.service AND g.channel=scoped_knowledge.channel
    AND NOT g.revoked AND g.valid_until>statement_timestamp()
    AND (NOT scoped_knowledge.restricted OR g.restricted_knowledge)
 ));

SET ROLE estibaq_lab_a;
DO $$ BEGIN
 IF (SELECT array_agg(id ORDER BY id) FROM estibaq_lab.scoped_complaints) IS DISTINCT FROM ARRAY[11] THEN RAISE EXCEPTION 'exact complaint isolation failed'; END IF;
 IF (SELECT array_agg(id ORDER BY id) FROM estibaq_lab.scoped_knowledge) IS DISTINCT FROM ARRAY[21] THEN RAISE EXCEPTION 'exact knowledge/role isolation failed'; END IF;
 IF (SELECT count(*) FROM estibaq_lab.scope_grants WHERE principal<>'estibaq_lab_a')<>0 THEN RAISE EXCEPTION 'other grant visible'; END IF;
 BEGIN
  INSERT INTO estibaq_lab.scoped_complaints VALUES (17,'a','retail','qr',true,'blocked');
  RAISE EXCEPTION 'read-only complaint insert succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  UPDATE estibaq_lab.scoped_complaints SET body='blocked' WHERE id=11;
  RAISE EXCEPTION 'read-only complaint update succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  DELETE FROM estibaq_lab.scoped_complaints WHERE id=11;
  RAISE EXCEPTION 'read-only complaint delete succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  UPDATE estibaq_lab.scoped_knowledge SET restricted=false WHERE id=22;
  RAISE EXCEPTION 'knowledge relabel succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  UPDATE estibaq_lab.scope_grants SET restricted_knowledge=true WHERE principal=current_user;
  RAISE EXCEPTION 'self privilege escalation succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
SET ROLE estibaq_lab_b;
DO $$ BEGIN
 IF (SELECT array_agg(id ORDER BY id) FROM estibaq_lab.scoped_complaints) IS DISTINCT FROM ARRAY[14] THEN RAISE EXCEPTION 'reverse exact complaint isolation failed'; END IF;
 IF (SELECT array_agg(id ORDER BY id) FROM estibaq_lab.scoped_knowledge) IS DISTINCT FROM ARRAY[25,26] THEN RAISE EXCEPTION 'authorized restricted knowledge missing or foreign leak'; END IF;
END $$;
RESET ROLE;
SET ROLE estibaq_lab_c;
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM estibaq_lab.scoped_complaints) OR EXISTS (SELECT 1 FROM estibaq_lab.scoped_knowledge) THEN RAISE EXCEPTION 'grant without membership read succeeded'; END IF;
END $$;
RESET ROLE;
SET ROLE estibaq_lab_d;
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM estibaq_lab.scoped_complaints) OR EXISTS (SELECT 1 FROM estibaq_lab.scoped_knowledge) THEN RAISE EXCEPTION 'membership without exact grant read succeeded'; END IF;
END $$;
RESET ROLE;
-- A trusted provisioning actor changes a grant; a subsequent read under the
-- same principal must see its removal, not a cached authorization.
UPDATE estibaq_lab.scope_grants SET revoked=true
 WHERE principal='estibaq_lab_a' AND tenant='a' AND service='retail' AND channel='qr';
SET ROLE estibaq_lab_a;
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM estibaq_lab.scoped_complaints) OR EXISTS (SELECT 1 FROM estibaq_lab.scoped_knowledge) THEN RAISE EXCEPTION 'revoked grant still reads'; END IF;
END $$;
RESET ROLE;
SET ROLE estibaq_lab_b;
DO $$ BEGIN
 IF (SELECT array_agg(id ORDER BY id) FROM estibaq_lab.scoped_complaints) IS DISTINCT FROM ARRAY[14] THEN RAISE EXCEPTION 'unrelated grant revocation affected B'; END IF;
 IF (SELECT array_agg(id ORDER BY id) FROM estibaq_lab.scoped_knowledge) IS DISTINCT FROM ARRAY[25,26] THEN RAISE EXCEPTION 'unrelated grant revocation affected B knowledge'; END IF;
END $$;
RESET ROLE;
\echo ESTIBAQ_EXACT_SCOPE_RLS_PASS
ROLLBACK;
\echo ESTIBAQ_RLS_LAB_PASS
