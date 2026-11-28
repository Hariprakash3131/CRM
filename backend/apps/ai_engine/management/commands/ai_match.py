import json

from django.core.management.base import BaseCommand, CommandError

from apps.ai_engine import service
from apps.candidates.models import CandidateFile
from apps.candidates.services.cv_text import extract_text
from apps.jobs.models import Application
from common.storage import read_file


class Command(BaseCommand):
    help = (
        "Run ai_engine.match_job on an application's CV file and job; prints and saves the result."
    )

    def add_arguments(self, parser):
        parser.add_argument("--application", type=int, help="Application id (default: first one)")
        parser.add_argument("--blind", action="store_true", help="Blind mode (hide name/college)")

    def handle(self, *args, **opts):
        apps = Application.objects.select_related("job", "candidate").order_by("id")
        app = apps.filter(pk=opts["application"]).first() if opts["application"] else apps.first()
        if app is None:
            raise CommandError("No application found. Run seed_demo first.")
        cv = CandidateFile.objects.filter(candidate=app.candidate, kind="cv").first()
        if cv is None:
            raise CommandError("This candidate has no CV file.")
        text = extract_text(read_file(cv.path), filename=cv.original_name, mime=cv.mime)
        outcome = service.match_job(
            app.company,
            job=app.job,
            cv_text=text,
            blind=opts["blind"],
            candidate_name=app.candidate.full_name,
            obj=app,
        )
        self.stdout.write(f"Application {app.pk}: {app.job.title} — CV {cv.original_name}")
        self.stdout.write(json.dumps(outcome.data, indent=2, ensure_ascii=False))
        r = outcome.result
        self.stdout.write(
            self.style.SUCCESS(
                f"Saved ai_results #{r.pk}: model={r.model} prompt={r.prompt_version} "
                f"tokens={r.input_tokens}+{r.output_tokens} cost=₹{r.cost_inr} {r.latency_ms} ms"
            )
        )
