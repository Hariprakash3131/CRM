import getpass

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.platform.models import Company, User, UserType
from apps.platform.services.seed import assign_role, seed_company


class Command(BaseCommand):
    help = "Create a company with seeded roles and its first Admin user (fictional data only)."

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True)
        parser.add_argument("--slug", required=True)
        parser.add_argument("--admin-email", required=True)
        parser.add_argument("--admin-name", default="Company Admin")
        parser.add_argument("--password", help="Prompted if omitted")
        parser.add_argument("--platform", action="store_true", help="Our support company")

    @transaction.atomic
    def handle(self, *args, **o):
        if Company.objects.filter(slug=o["slug"]).exists():
            raise CommandError(f"Company {o['slug']!r} already exists")
        password = o["password"] or getpass.getpass("Admin password: ")
        company = Company.objects.create(name=o["name"], slug=o["slug"], is_platform=o["platform"])
        seed_company(company)
        admin = User.objects.create_user(
            company=company,
            email=o["admin_email"],
            full_name=o["admin_name"],
            user_type=UserType.STAFF,
            password=password,
            is_platform_admin=o["platform"],
        )
        assign_role(admin, "Super Admin" if o["platform"] else "Admin")
        self.stdout.write(
            self.style.SUCCESS(f"Created {company.slug} with admin user id {admin.pk}")
        )
