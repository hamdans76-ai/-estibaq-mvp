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
ROLLBACK;
\echo ESTIBAQ_RLS_LAB_PASS
