-- =====================================================================
-- MySQL users and privileges for the Recruitment & Staffing CRM.
-- Source: docs/brief.md section 4A "Database (MySQL) users".
-- Template: __CRM_*_PASSWORD__ placeholders are replaced by
-- infra/mysql-init.sh (docker) or the CI workflow. Never put real
-- passwords in this file.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS `crm` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

-- 1. crm_app — Django application only.
--    Brief: SELECT, INSERT, UPDATE, DELETE on CRM tables. No DROP, ALTER or GRANT.
CREATE USER IF NOT EXISTS 'crm_app'@'%' IDENTIFIED BY '__CRM_APP_PASSWORD__';
GRANT SELECT, INSERT, UPDATE, DELETE ON `crm`.* TO 'crm_app'@'%';

-- 2. crm_migrate — GitHub Actions deploy only.
--    Brief: CREATE, ALTER, INDEX for Django migrations.
--    Added because Django migrations cannot run without them (confirm with DB admin):
--      SELECT/INSERT/UPDATE/DELETE  django_migrations table + data migrations
--      DROP                         migrations that remove a table/index
--      REFERENCES                   foreign keys
--      CREATE VIEW, SHOW VIEW       reporting views vw_* (P2)
--      GRANT OPTION                 so the P2 migration can grant SELECT on each vw_* to crm_report
--    Test databases (test_crm*) are for CI pytest only.
CREATE USER IF NOT EXISTS 'crm_migrate'@'%' IDENTIFIED BY '__CRM_MIGRATE_PASSWORD__';
GRANT CREATE, ALTER, INDEX, DROP, REFERENCES, CREATE VIEW, SHOW VIEW,
      SELECT, INSERT, UPDATE, DELETE
  ON `crm`.* TO 'crm_migrate'@'%' WITH GRANT OPTION;
GRANT ALL PRIVILEGES ON `test\_crm%`.* TO 'crm_migrate'@'%' WITH GRANT OPTION;

-- 3. crm_report — Dashboard team.
--    Brief: SELECT only, on reporting views. No access to phone, email, ID documents,
--    recordings or individual salary. Nothing on base tables: SELECT is granted per
--    reporting view (vw_*) by the P2 migration, never on crm.*.
CREATE USER IF NOT EXISTS 'crm_report'@'%' IDENTIFIED BY '__CRM_REPORT_PASSWORD__';

-- 4. crm_backup — daily backup job.
--    Brief: read and lock tables for backup. (Use mysqldump --single-transaction
--    --no-tablespaces; SHOW VIEW/TRIGGER/EVENT let it dump views, triggers, events.)
CREATE USER IF NOT EXISTS 'crm_backup'@'%' IDENTIFIED BY '__CRM_BACKUP_PASSWORD__';
GRANT SELECT, LOCK TABLES, SHOW VIEW, TRIGGER, EVENT ON `crm`.* TO 'crm_backup'@'%';

-- 5. crm_admin — database admin, emergencies only, every use logged.
--    Created LOCKED. To use in an emergency:  ALTER USER 'crm_admin'@'%' ACCOUNT UNLOCK;
--    and lock it again afterwards. Logging every use is done by the server audit log
--    on Azure Database for MySQL (enable audit_log for crm_admin on staging/prod).
CREATE USER IF NOT EXISTS 'crm_admin'@'%' IDENTIFIED BY '__CRM_ADMIN_PASSWORD__' ACCOUNT LOCK;
GRANT ALL PRIVILEGES ON *.* TO 'crm_admin'@'%' WITH GRANT OPTION;

FLUSH PRIVILEGES;
