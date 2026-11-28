#!/bin/sh
# Proves rule 9: crm_app can read/write data but cannot CREATE/ALTER/DROP/GRANT,
# and crm_report cannot read base tables.
# Usage: DB_HOST=127.0.0.1 CRM_APP_PASSWORD=.. CRM_MIGRATE_PASSWORD=.. CRM_REPORT_PASSWORD=.. \
#        sh infra/check-db-privileges.sh
set -u

HOST="${DB_HOST:-127.0.0.1}"
PORT="${DB_PORT:-3306}"
FAIL=0

as_user() { # user password sql
  mysql -h"$HOST" -P"$PORT" -u"$1" -p"$2" crm -e "$3" 2>/dev/null
}

expect_ok() {
  if as_user "$1" "$2" "$3"; then echo "PASS  $1 can:    $3"
  else echo "FAIL  $1 should be able to: $3"; FAIL=1; fi
}

expect_denied() {
  if as_user "$1" "$2" "$3"; then echo "FAIL  $1 must NOT be able to: $3"; FAIL=1
  else echo "PASS  $1 denied: $3"; fi
}

# Probe table owned by crm_migrate.
as_user crm_migrate "$CRM_MIGRATE_PASSWORD" \
  "DROP TABLE IF EXISTS _priv_probe; CREATE TABLE _priv_probe (id INT PRIMARY KEY);" \
  || { echo "FAIL  crm_migrate cannot create a table"; exit 1; }
echo "PASS  crm_migrate can create tables"

APP="$CRM_APP_PASSWORD"
expect_ok     crm_app "$APP" "INSERT INTO _priv_probe VALUES (1)"
expect_ok     crm_app "$APP" "SELECT * FROM _priv_probe"
expect_ok     crm_app "$APP" "UPDATE _priv_probe SET id = 2"
expect_ok     crm_app "$APP" "DELETE FROM _priv_probe"
expect_denied crm_app "$APP" "ALTER TABLE _priv_probe ADD COLUMN x INT"
expect_denied crm_app "$APP" "DROP TABLE _priv_probe"
expect_denied crm_app "$APP" "CREATE TABLE _priv_probe2 (id INT)"
expect_denied crm_app "$APP" "CREATE INDEX ix_probe ON _priv_probe (id)"
expect_denied crm_app "$APP" "GRANT SELECT ON crm._priv_probe TO 'crm_report'@'%'"
expect_denied crm_report "$CRM_REPORT_PASSWORD" "SELECT * FROM _priv_probe"
expect_ok     crm_backup "$CRM_BACKUP_PASSWORD" "SELECT * FROM _priv_probe"
expect_ok     crm_backup "$CRM_BACKUP_PASSWORD" "LOCK TABLES _priv_probe READ; UNLOCK TABLES"
expect_denied crm_backup "$CRM_BACKUP_PASSWORD" "INSERT INTO _priv_probe VALUES (9)"
expect_denied crm_backup "$CRM_BACKUP_PASSWORD" "DROP TABLE _priv_probe"
expect_denied crm_admin  "$CRM_ADMIN_PASSWORD"  "SELECT 1"   # locked until an emergency

as_user crm_migrate "$CRM_MIGRATE_PASSWORD" "DROP TABLE IF EXISTS _priv_probe;"

[ "$FAIL" -eq 0 ] && echo "All privilege checks passed." || echo "Privilege checks FAILED."
exit "$FAIL"
