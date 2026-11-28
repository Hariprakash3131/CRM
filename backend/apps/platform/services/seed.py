"""Create the default catalogue, roles, matrix, settings and templates for a company."""

from __future__ import annotations

from django.db import transaction

from apps.platform.models import (
    Company,
    MessageTemplate,
    Permission,
    Role,
    RolePermission,
    Subscription,
    User,
    UserRole,
)
from apps.platform.seed_data import CATALOGUE, DEFAULT_SOURCES, DEFAULT_TEMPLATES, SYSTEM_ROLES
from apps.platform.services.permissions import bump_users_with_role


@transaction.atomic
def seed_company(company: Company, *, reset_matrix: bool = False) -> dict[str, int]:
    """Idempotent. With reset_matrix=True the system roles' permissions are restored to the
    brief 4A defaults (custom roles and Admin edits to custom roles are left alone)."""
    perms: dict[tuple[str, str], Permission] = {}
    for module, actions in CATALOGUE.items():
        for action in actions:
            perm, _ = Permission.objects.get_or_create(
                company=company,
                module=module,
                action=action,
                defaults={"description": f"{module}.{action}"},
            )
            perms[(module, action)] = perm

    created_roles = 0
    for name, user_type, description, grants in SYSTEM_ROLES:
        role, created = Role.objects.get_or_create(
            company=company,
            name=name,
            defaults={"is_system": True, "user_type": user_type, "description": description},
        )
        created_roles += int(created)
        if created or reset_matrix:
            RolePermission.objects.filter(role=role).delete()
            RolePermission.objects.bulk_create(
                [
                    RolePermission(
                        company=company, role=role, permission=perms[(m, a)], scope=scope
                    )
                    for m, a, scope in grants
                ]
            )
            bump_users_with_role(role.pk)

    for tpl in DEFAULT_TEMPLATES:
        MessageTemplate.objects.get_or_create(
            company=company,
            code=tpl["code"],
            channel=tpl["channel"],
            language="en",
            defaults={"subject": tpl["subject"], "body": tpl["body"]},
        )

    from apps.jobs.models import Source  # platform seeds the jobs defaults too

    for code, name, kind in DEFAULT_SOURCES:
        Source.objects.get_or_create(
            company=company, code=code, defaults={"name": name, "kind": kind}
        )

    Subscription.objects.get_or_create(company=company)
    return {"permissions": len(perms), "roles_created": created_roles}


def assign_role(user: User, role_name: str, assigned_by: User | None = None) -> UserRole:
    """Used by seeds / setup commands only (views assign roles by id)."""
    role = Role.objects.get(company_id=user.company_id, name=role_name)
    user_role, _ = UserRole.objects.get_or_create(
        company_id=user.company_id, user=user, role=role, defaults={"assigned_by": assigned_by}
    )
    user.bump_perm_version()
    return user_role
