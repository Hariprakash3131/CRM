import os

from django.core.management.base import BaseCommand, CommandError

from seed.demo import DEMO_COMPANIES, SeedError, seed_demo


class Command(BaseCommand):
    help = (
        "Create the fictional demo data: 2 companies (users for every role), 3 jobs + 30 "
        "candidates with CV files in the agency company, questions, an aptitude test, Round 2 "
        "assessments with test cases and an agency client. --reset recreates them."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete and recreate the demo companies (demo data only)",
        )
        parser.add_argument(
            "--password",
            default=os.environ.get("DEMO_PASSWORD", "Demo-Fict!onal-2026"),
            help="Password for every demo staff user (dev only)",
        )

    def handle(self, *args, **opts):
        try:
            counts = seed_demo(password=opts["password"], reset=opts["reset"])
        except SeedError as exc:
            raise CommandError(str(exc)) from exc
        for key in sorted(counts):
            self.stdout.write(f"  {key:<14} {counts[key]}")
        slugs = ", ".join(slug for slug, _ in DEMO_COMPANIES)
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data ready ({slugs}). Staff log in as <role>@<slug>.example.test, "
                "e.g. admin@acme-demo.example.test"
            )
        )
