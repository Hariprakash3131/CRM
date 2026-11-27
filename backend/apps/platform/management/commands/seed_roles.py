from django.core.management.base import BaseCommand, CommandError

from apps.platform.models import Company
from apps.platform.services.seed import seed_company


class Command(BaseCommand):
    help = (
        "Create the permission catalogue, the 8 system roles with the brief 4A matrix, default "
        "message templates and subscription for every company (or one with --company). "
        "Idempotent. --reset restores system roles' permissions to the brief defaults."
    )

    def add_arguments(self, parser):
        parser.add_argument("--company", help="Company slug (default: all companies)")
        parser.add_argument("--reset", action="store_true", help="Reset system role permissions")

    def handle(self, *args, **opts):
        companies = Company.objects.all()
        if opts["company"]:
            companies = companies.filter(slug=opts["company"])
            if not companies.exists():
                raise CommandError(f"No company with slug {opts['company']!r}")
        for company in companies:
            result = seed_company(company, reset_matrix=opts["reset"])
            self.stdout.write(
                f"{company.slug}: {result['permissions']} permissions, "
                f"{result['roles_created']} roles created"
            )
        self.stdout.write(self.style.SUCCESS("seed_roles done"))
