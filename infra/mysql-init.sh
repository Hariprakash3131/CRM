#!/bin/sh
# Runs once, on the first start of the MySQL container (docker-entrypoint-initdb.d).
# Fills the password placeholders in mysql-init.sql from env vars and applies it as root.
# Passwords must not contain "|" (used as the sed delimiter).
set -eu

: "${CRM_APP_PASSWORD:?CRM_APP_PASSWORD is required}"
: "${CRM_MIGRATE_PASSWORD:?CRM_MIGRATE_PASSWORD is required}"
: "${CRM_REPORT_PASSWORD:?CRM_REPORT_PASSWORD is required}"
: "${CRM_BACKUP_PASSWORD:?CRM_BACKUP_PASSWORD is required}"
: "${CRM_ADMIN_PASSWORD:?CRM_ADMIN_PASSWORD is required}"

sed -e "s|__CRM_APP_PASSWORD__|${CRM_APP_PASSWORD}|g" \
    -e "s|__CRM_MIGRATE_PASSWORD__|${CRM_MIGRATE_PASSWORD}|g" \
    -e "s|__CRM_REPORT_PASSWORD__|${CRM_REPORT_PASSWORD}|g" \
    -e "s|__CRM_BACKUP_PASSWORD__|${CRM_BACKUP_PASSWORD}|g" \
    -e "s|__CRM_ADMIN_PASSWORD__|${CRM_ADMIN_PASSWORD}|g" \
    /crm-init/mysql-init.sql \
  | mysql --protocol=socket -uroot -p"${MYSQL_ROOT_PASSWORD}"

echo "CRM MySQL users created."
