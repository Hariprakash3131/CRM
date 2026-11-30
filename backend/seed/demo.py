"""seed_demo: two fictional companies with every role, jobs, 30+ candidates with CV files, a full
spread of statuses (and the records each status implies), a question bank, an aptitude test,
Round 2 assessments with test cases and an agency client. Deterministic (fixed random seed).

All data is fictional (CLAUDE.md rule 10). AI rows are marked model="seed-fake" so they are never
mistaken for real model output.
"""

from __future__ import annotations

import hashlib
import random
from datetime import timedelta
from decimal import Decimal

from django.apps import apps as django_apps
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, RestrictedError
from django.utils import timezone
from django.utils.text import slugify

from apps.ai_engine.models import AIResult
from apps.aptitude.models import (
    AptitudeTest,
    AttemptStatus,
    Question,
    ReviewStatus,
    TestAttempt,
    TestInvite,
    Violation,
)
from apps.assessments.models import (
    Assessment,
    AssessmentAttempt,
    CodingProblem,
    Round2Report,
    TestCase,
)
from apps.candidates.models import (
    Candidate,
    CandidateEducation,
    CandidateExperience,
    CandidateFile,
    CandidateProject,
    CandidateSkill,
    ScreeningResult,
    TalentPoolEntry,
)
from apps.candidates.services.status import change_status
from apps.hiring.models import (
    CandidateShare,
    Client,
    ClientFeedback,
    ClientUser,
    DocumentKind,
    HireConfidenceReport,
    HRFeedback,
    Joining,
    Offer,
    OfferTemplate,
    OnboardingDocument,
)
from apps.interviews.models import Interview, Scorecard
from apps.jobs.models import Application, HiringCost, Job, JobApproval, JobRound, Source
from apps.platform.models import Company, Consent, Team, User, UserType
from apps.platform.seed_data import DEFAULT_SETTINGS
from apps.platform.services.seed import assign_role, seed_company
from common.models import CompanyScopedModel
from common.statuses import MAIN_FLOW, CandidateStatus, OfferStatus, ScreeningDecision
from common.storage import put_file

from . import data
from .files import make_docx, make_pdf

DEMO_COMPANIES = [
    ("acme-demo", "Acme Staffing (fictional)"),
    ("globex-demo", "Globex Tech (fictional)"),
]
STAFF = [
    ("superadmin", "Super Admin"),
    ("admin", "Admin"),
    ("hr", "HR Manager"),
    ("recruiter1", "Recruiter"),
    ("recruiter2", "Recruiter"),
    ("interviewer", "Interviewer"),
    ("management", "Management"),
]
SEED_MODEL = "seed-fake"
SEED_PROMPT = "seed-v1"


class SeedError(Exception):
    pass


# ============================================================================ reset


def purge_company(company: Company) -> None:
    """Delete every row of one company (demo data only). Retries until FK order works out."""
    scoped = [m for m in django_apps.get_models() if issubclass(m, CompanyScopedModel)]
    for _ in range(len(scoped) + 2):
        remaining = False
        for model in scoped:
            qs = model._base_manager.filter(company=company)
            if not qs.exists():
                continue
            try:
                with transaction.atomic():
                    qs.delete()
            except (ProtectedError, RestrictedError, IntegrityError):
                remaining = True
        if not remaining:
            break
    company.delete()


# ============================================================================ helpers


class Seeder:
    def __init__(self, password: str):
        self.password = password
        self.rng = random.Random(2026)
        self.now = timezone.now()
        self.name_i = 0
        self.counts: dict[str, int] = {}

    def count(self, key: str, n: int = 1) -> None:
        self.counts[key] = self.counts.get(key, 0) + n

    def ai(self, company, function, obj, score, reason, evidence, output=None) -> AIResult:
        self.count("ai_results")
        return AIResult.objects.create(
            company=company,
            function=function,
            object_type=obj._meta.model_name,
            object_id=obj.pk,
            score=score,
            reason=reason,
            evidence=evidence,
            output=output or {},
            model=SEED_MODEL,
            prompt_version=SEED_PROMPT,
        )

    def next_name(self) -> str:
        first = data.FIRST_NAMES[self.name_i % len(data.FIRST_NAMES)]
        last = data.LAST_NAMES[(self.name_i * 7) % len(data.LAST_NAMES)]
        self.name_i += 1
        return f"{first} {last}"

    # ------------------------------------------------------------------ company + users

    def company(self, slug: str, name: str) -> tuple[Company, dict[str, User]]:
        company = Company.objects.create(name=name, slug=slug)
        seed_company(company)
        team = Team.objects.create(company=company, name="Delivery team")
        users: dict[str, User] = {}
        domain = f"{slug}.example.test"
        for key, role in STAFF:
            user = User.objects.create_user(
                company=company,
                email=f"{key}@{domain}",
                user_type=UserType.STAFF,
                full_name=f"{role} ({name.split(' ')[0]} demo)",
                password=self.password,
                team=team if key.startswith("recruiter") else None,
            )
            assign_role(user, role)
            users[key] = user
            self.count("users")
        team.lead = users["recruiter1"]
        team.save(update_fields=["lead"])
        sources = {
            code: Source.objects.get_or_create(
                company=company, code=code, defaults={"name": label, "kind": kind}
            )[0]
            for code, label, kind in data.SOURCES
        }
        self.sources = sources
        return company, users

    # ---------------------------------------------- question bank, test, assessments

    def question_bank(self, company, author) -> list[Question]:
        rng, qs = self.rng, []

        def add(topic, difficulty, text, options, correct):
            qs.append(
                Question(
                    company=company,
                    topic=topic,
                    difficulty=difficulty,
                    text=text,
                    options=options,
                    answer=[correct],
                    marks=1,
                    created_by=author,
                )
            )

        for i, (text, opts, ans) in enumerate(data.VERBAL):
            add("verbal", "easy" if i < 3 else "medium", text, opts, ans)
        for i, (text, opts, ans) in enumerate(data.LOGICAL):
            add("logical", ["easy", "easy", "medium", "medium", "hard", "hard"][i], text, opts, ans)
        for i in range(18):
            difficulty = "easy" if i < 5 else "medium" if i < 12 else "hard"
            if difficulty == "easy":
                a, b = rng.randint(12, 90), rng.randint(12, 90)
                text, value = f"What is {a} + {b}?", a + b
            elif difficulty == "medium":
                pct, base = rng.choice([10, 15, 20, 25, 30]), rng.randint(4, 20) * 20
                text, value = f"What is {pct}% of {base}?", pct * base // 100
            else:
                speed, hours = rng.randint(40, 80), rng.randint(2, 6)
                text = (
                    f"A train travels at {speed} km/h for {hours} hours, then at "
                    f"{speed + 10} km/h for 1 hour. Total distance in km?"
                )
                value = speed * hours + speed + 10
            options = sorted(
                {
                    value,
                    value + rng.randint(1, 9),
                    value - rng.randint(1, 9),
                    value + 10 * rng.randint(1, 3),
                }
            )
            while len(options) < 4:
                options.append(options[-1] + 3)
            add("quantitative", difficulty, text, [str(o) for o in options], options.index(value))
        Question.objects.bulk_create(qs)
        self.count("questions", len(qs))
        return qs

    def aptitude_test(self, company, job=None) -> AptitudeTest:
        self.count("tests")
        return AptitudeTest.objects.create(
            company=company,
            name="General Aptitude (fictional)",
            job=job,
            duration_min=30,
            counts_by_difficulty={"easy": 4, "medium": 4, "hard": 2},
            topics=["quantitative", "logical", "verbal"],
            pass_percent=50,
            validity_hours=72,
        )

    def assessments(self, company) -> dict[str, Assessment]:
        py = Assessment.objects.create(
            company=company,
            role="python",
            title="Python Developer – Round 2 (fictional)",
            description="One coding problem and one debugging task.",
            duration_min=60,
        )
        p1 = CodingProblem.objects.create(
            company=company,
            assessment=py,
            kind="coding",
            order=1,
            weight=2,
            title="Sum of even numbers",
            statement="Read n, then n integers on the next line. Print the sum of the even ones.",
            starter_code={"71": "n = int(input())\nnums = list(map(int, input().split()))\n"},
            allowed_languages=[71, 62, 63],
        )
        for order, (inp, out, hidden) in enumerate(
            [
                ("5\n1 2 3 4 5", "6", False),
                ("3\n2 4 6", "12", False),
                ("4\n1 3 5 7", "0", True),
                ("6\n-2 -4 1 0 9 10", "4", True),
                ("1\n1000000", "1000000", True),
            ],
            start=1,
        ):
            TestCase.objects.create(
                company=company,
                problem=p1,
                input=inp,
                expected_output=out,
                is_hidden=hidden,
                order=order,
                weight=2 if hidden else 1,
            )
        p2 = CodingProblem.objects.create(
            company=company,
            assessment=py,
            kind="debugging",
            order=2,
            weight=1,
            title="Fix the average function",
            statement="The function returns the wrong average for an empty list and for "
            "integers. Fix it so it prints the average with 2 decimals, or 0.00 for no numbers.",
            starter_code={"71": "def avg(nums):\n    return sum(nums) // len(nums)\n"},
            allowed_languages=[71],
        )
        for order, (inp, out, hidden) in enumerate(
            [
                ("1 2 3 4", "2.50", False),
                ("", "0.00", True),
                ("5", "5.00", True),
            ],
            start=1,
        ):
            TestCase.objects.create(
                company=company,
                problem=p2,
                input=inp,
                expected_output=out,
                is_hidden=hidden,
                order=order,
            )
        analyst = Assessment.objects.create(
            company=company,
            role="data_analytics",
            title="Data Analyst – Round 2 (fictional)",
            description="A real-time SQL problem and a small dashboard task.",
            duration_min=45,
        )
        CodingProblem.objects.create(
            company=company,
            assessment=analyst,
            kind="realtime",
            order=1,
            title="Monthly sales by region",
            statement="Given the orders table, write SQL that returns total sales per region "
            "per month, highest first. Explain one insight in two lines.",
        )
        react = Assessment.objects.create(
            company=company,
            role="frontend",
            title="React Frontend – Round 2 (fictional)",
            description="Build a small responsive page.",
            duration_min=60,
        )
        CodingProblem.objects.create(
            company=company,
            assessment=react,
            kind="project",
            order=1,
            title="Job card list",
            statement="Build a responsive list of job cards with a search box using React and "
            "Tailwind CSS. Submit a zip of the src folder.",
        )
        self.count("assessments", 3)
        self.count("test_cases", 8)
        return {"python": py, "analyst": analyst, "react": react}

    # ------------------------------------------------------------------ jobs

    def job(self, company, spec, owner, approver, client=None, test=None, assessment=None) -> Job:
        created = self.now - timedelta(days=45)
        job = Job.objects.create(
            company=company,
            client=client,
            title=spec["title"],
            slug=slugify(spec["title"])[:200],
            description=spec["description"],
            skills=spec["skills"],
            min_exp_months=spec["min_exp"],
            max_exp_months=spec["max_exp"],
            qualification=spec["qualification"],
            salary_min=spec["salary"][0],
            salary_max=spec["salary"][1],
            location=spec["location"],
            work_mode=spec["work_mode"],
            openings=spec["openings"],
            status="open",
            owner=owner,
            team=owner.team,
            approved_by=approver,
            approved_at=created + timedelta(days=1),
            published_at=created + timedelta(days=1),
        )
        Job.objects.filter(pk=job.pk).update(created_at=created)
        JobApproval.objects.create(
            company=company,
            job=job,
            approver=approver,
            decision="approved",
            comment="Looks good. Publish.",
        )
        pass_marks = {"aptitude": 50, "ai_interview": 60, "round2": 60}
        for order, round_type in enumerate(spec["rounds"], start=1):
            config = {}
            if round_type == "aptitude" and test:
                config = {"test_id": test.pk}
            if round_type == "round2" and assessment:
                config = {"assessment_id": assessment.pk}
            JobRound.objects.create(
                company=company,
                job=job,
                round_type=round_type,
                order=order,
                pass_mark=pass_marks.get(round_type),
                config=config,
            )
        self.count("jobs")
        return job

    # ------------------------------------------------------------------ candidates

    def candidate(self, company, job, spec, target, owner, portal=False):
        rng = self.rng
        name = self.next_name()
        slug = slugify(name).replace("-", ".")
        email = f"{slug}{self.name_i}@candidates.example.test"
        phone = f"+9190000{self.name_i:05d}"
        weak = target == "not_qualified"
        min_exp = spec["min_exp"]
        exp_months = (
            rng.randint(4, max(6, min_exp // 2))
            if weak
            else rng.randint(min_exp, (spec["max_exp"] or min_exp + 36))
        )
        required = [s["name"] for s in spec["skills"]]
        has = required[:2] if weak else required[: rng.randint(len(required) - 1, len(required))]
        has += rng.sample(spec["extra_skills"], k=2)
        city = rng.choice(data.CITIES)
        current_ctc = rng.randint(30, 110) * 10000
        cand = Candidate.objects.create(
            company=company,
            full_name=name,
            email=email,
            phone=phone,
            gender=rng.choice(["female", "male", "female", "male", "undisclosed"]),
            date_of_birth=self.now.date().replace(
                year=rng.randint(1990, 2002), month=rng.randint(1, 12), day=rng.randint(1, 28)
            ),
            location=city,
            current_title=spec["title"] if not weak else "Trainee",
            current_company=rng.choice(data.PAST_EMPLOYERS),
            total_exp_months=exp_months,
            current_ctc=current_ctc,
            expected_ctc=int(current_ctc * 1.3 // 10000 * 10000),
            notice_days=rng.choice([15, 30, 60, 90]),
            availability="Weekdays after 6 PM",
            highest_qualification=spec["qualification"].split(" / ")[0],
            owner=owner,
            source=self.sources[
                rng.choice(
                    ["career-page", "naukri", "linkedin", "whatsapp", "referral", "bulk-upload"]
                )
            ],
            profile_completed_at=self.now,
        )
        self.count("candidates")
        for skill in has:
            CandidateSkill.objects.create(
                company=company,
                candidate=cand,
                name=skill,
                normalized=skill.lower(),
                years=Decimal(rng.randint(1, 5)),
            )
        start = (self.now - timedelta(days=30 * exp_months)).date()
        employer = cand.current_company
        CandidateExperience.objects.create(
            company=company,
            candidate=cand,
            company_name=employer,
            title=cand.current_title,
            start_date=start,
            is_current=True,
            description=f"Worked on {', '.join(has[:3])} in a product team.",
        )
        college = rng.choice(data.COLLEGES)
        grad_year = start.year - rng.randint(0, 1)
        CandidateEducation.objects.create(
            company=company,
            candidate=cand,
            degree=cand.highest_qualification,
            field_of_study="Computer Science" if job else "",
            institution=college,
            start_year=grad_year - 4,
            end_year=grad_year,
            grade=f"{rng.randint(65, 92)}%",
        )
        project = f"{spec['title']} portfolio project"
        CandidateProject.objects.create(
            company=company,
            candidate=cand,
            title=project,
            description=f"Built with {', '.join(has[:2])}.",
            tech=has[:3],
        )

        lines = [
            name,
            f"Email: {email} | Phone: {phone} | {city}",
            "",
            "SUMMARY",
            f"{cand.current_title} with {exp_months // 12} years {exp_months % 12} months of "
            f"experience.",
            "",
            "SKILLS",
            ", ".join(has),
            "",
            "EXPERIENCE",
            f"{employer} - {cand.current_title} ({start:%b %Y} - Present)",
            f"Worked on {', '.join(has[:3])} in a product team.",
            "",
            "EDUCATION",
            f"{cand.highest_qualification}, {college} ({grad_year})",
            "",
            "PROJECTS",
            f"{project}: built with {', '.join(has[:2])}.",
        ]
        pdf = self.name_i % 2 == 0
        content = make_pdf(lines) if pdf else make_docx(lines)
        ext = "pdf" if pdf else "docx"
        path = put_file(f"{company.slug}/cvs/{cand.pk}-cv.{ext}", content)
        CandidateFile.objects.create(
            company=company,
            candidate=cand,
            kind="cv",
            path=path,
            original_name=f"{slug}-cv.{ext}",
            mime=(
                "application/pdf"
                if pdf
                else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ),
            size_bytes=len(content),
            text_hash=hashlib.sha256("\n".join(lines).encode()).hexdigest(),
            parse_status="parsed",
            parsed_at=self.now,
        )
        self.count("cv_files")

        if portal:
            user = User.objects.create_user(
                company=company, email=email, full_name=name, user_type=UserType.CANDIDATE
            )
            assign_role(user, "Candidate")
            cand.user = user
            cand.save(update_fields=["user"])
            Consent.objects.create(
                company=company, user=user, kind="data_use", version="1.0", granted=True
            )
            self.count("users")
        return cand, has, lines

    # ------------------------------------------------------------------ pipeline

    def pipeline(self, company, job, spec, cand, has, cv_lines, target, users, ctx):
        rng = self.rng
        agency = bool(spec.get("agency"))
        flow = [s for s in MAIN_FLOW if agency or s != CandidateStatus.CLIENT_APPROVED]
        reason = ""
        if target in data.SIDE_PATHS:
            base, reason = data.SIDE_PATHS[target]
            steps = flow[: flow.index(base) + 1] + [target]
        else:
            steps = flow[: flow.index(target) + 1]
        reached = set(steps)

        when = self.now - timedelta(days=rng.randint(22, 38), hours=rng.randint(0, 9))
        app = Application.objects.create(
            company=company,
            job=job,
            candidate=cand,
            source=cand.source,
            status="applied",
            applied_at=when,
            owner=job.owner,
            team=job.team,
        )
        self.count("applications")
        recruiter = job.owner
        for step in steps:
            actor = None if step in ("applied", "profile_complete", "screened") else recruiter
            hr_decision = step == "selected" or (
                app.status in ("hr_interview", "on_hold") and step in ("rejected", "on_hold")
            )
            if hr_decision:  # brief §6.3: HR feedback with a reason comes first
                HRFeedback.objects.create(
                    company=company,
                    application=app,
                    decided_by=users["hr"],
                    decision=step,
                    reason=(
                        "Clear communication, strong Round 2, fits the team."
                        if step == "selected"
                        else (reason or "Decision after the HR interview.")
                    ),
                    notes="Offer at the middle of the range." if step == "selected" else "",
                )
                actor = users["hr"]
            change_status(
                app,
                step,
                actor=actor,
                reason=reason if step == target and step in data.SIDE_PATHS else "",
                at=when,
            )
            when = min(
                when + timedelta(days=rng.randint(1, 2), hours=rng.randint(1, 6)),
                self.now - timedelta(hours=1),
            )

        if "screened" in reached:
            self.screening(company, job, spec, app, has, cv_lines, target, reached)
        if "aptitude_invited" in reached:
            self.aptitude(company, app, target, reached, ctx["test"])
        if "round1_scheduled" in reached:
            self.round1(company, app, target, reached)
        if "round2_passed" in reached:
            self.round2(company, app, ctx["assessments"].get(spec["key"]))
        if "client_approved" in reached:
            share = CandidateShare.objects.create(
                company=company,
                application=app,
                client=job.client,
                shared_by=recruiter,
                note="Strong SQL; good Round 2 report.",
            )
            ClientFeedback.objects.create(
                company=company,
                share=share,
                author=ctx["client_user"],
                decision="approved",
                comment="Please schedule HR round.",
            )
        if "hr_interview" in reached:
            done = "selected" in reached
            Interview.objects.create(
                company=company,
                application=app,
                round="hr",
                kind="human",
                status="completed" if done else "scheduled",
                interviewer=users["hr"],
                scheduled_at=self.now + (timedelta(days=-3) if done else timedelta(days=2)),
                meeting_link="https://teams.example.test/meet/demo",
                result="pass" if done else "",
            )
        if "selected" in reached:
            score = Decimal(rng.randint(72, 91))
            report = HireConfidenceReport.objects.create(
                company=company,
                application=app,
                score=score,
                summary="Consistent scores across rounds with no integrity flags.",
                evidence=["Screening match above cutoff", "Round 1 Pass", "Round 2 Pass"],
            )
            report.ai_result = self.ai(
                company, "hire_confidence", report, score, report.summary, report.evidence
            )
            report.save(update_fields=["ai_result"])
        if "offer_sent" in reached:
            self.offer(company, app, job, target, reached, users, ctx["offer_template"])
        if target in ("not_qualified", "withdrawn"):
            TalentPoolEntry.objects.create(
                company=company,
                candidate=cand,
                added_by=recruiter,
                tags=[spec["key"], "future"],
                note="Keep for future openings.",
            )
        return app

    def screening(self, company, job, spec, app, has, cv_lines, target, reached):
        rng = self.rng
        required = [s["name"] for s in spec["skills"]]
        matched = [s for s in required if s in has]
        missing = [s for s in required if s not in has]
        if target == "not_qualified":
            score, decision = Decimal(rng.randint(18, 38)), ScreeningDecision.NOT_QUALIFIED
        elif target == "screened":
            score, decision = Decimal(rng.randint(42, 58)), ScreeningDecision.RECRUITER_REVIEW
        else:
            score, decision = Decimal(rng.randint(63, 93)), ScreeningDecision.SHORTLISTED
        weights = job.screening_weights or DEFAULT_SETTINGS["screening.weights"]
        breakdown = {k: float(round(score * v / 100, 2)) for k, v in weights.items()}
        gap = max(0, job.min_exp_months - app.candidate.total_exp_months)
        reason = (
            f"Matches {len(matched)} of {len(required)} required skills"
            + (f"; missing {', '.join(missing)}" if missing else "")
            + (f"; {gap} months below the minimum experience" if gap else "")
            + "."
        )
        evidence = [line for line in cv_lines if any(s in line for s in matched)][:3] or cv_lines[
            7:8
        ]
        result = ScreeningResult.objects.create(
            company=company,
            application=app,
            score=score,
            breakdown=breakdown,
            weights=weights,
            matched_skills=matched,
            missing_skills=missing,
            experience_gap_months=gap,
            reason=reason,
            evidence=evidence,
            decision=decision,
            final_decision=decision,
        )
        result.ai_result = self.ai(
            company,
            "match_job",
            result,
            score,
            reason,
            evidence,
            {"matched": matched, "missing": missing},
        )
        result.save(update_fields=["ai_result"])

    def aptitude(self, company, app, target, reached, test):
        rng = self.rng
        invite = TestInvite.objects.create(
            company=company,
            test=test,
            application=app,
            token_hash=hashlib.sha256(f"seed-invite-{app.pk}".encode()).hexdigest(),
            expires_at=self.now + timedelta(days=3),
            sent_at=self.now - timedelta(days=5),
        )
        if target == "aptitude_invited":
            TestAttempt.objects.create(company=company, invite=invite)
            return
        started = self.now - timedelta(days=4)
        if target == "under_integrity_review":
            attempt = TestAttempt.objects.create(
                company=company,
                invite=invite,
                status=AttemptStatus.FROZEN,
                started_at=started,
                deadline_at=started + timedelta(minutes=30),
                strikes=3,
                integrity_score=50,
                review_status=ReviewStatus.PENDING,
            )
            for strike, (kind, points) in enumerate(
                [("tab_switch", 10), ("multiple_faces", 25), ("no_face", 15)], start=1
            ):
                Violation.objects.create(
                    company=company,
                    attempt=attempt,
                    kind=kind,
                    points=points,
                    strike_no=strike,
                    occurred_at=started + timedelta(minutes=4 * strike),
                    detail={"seed": True, "note": "Clip not stored for seed data"},
                )
            self.count("violations", 3)
            return
        percent = Decimal(rng.randint(56, 92))
        violations = rng.choice([0, 0, 1])
        attempt = TestAttempt.objects.create(
            company=company,
            invite=invite,
            status=AttemptStatus.SUBMITTED,
            started_at=started,
            deadline_at=started + timedelta(minutes=30),
            submitted_at=started + timedelta(minutes=26),
            strikes=violations,
            integrity_score=100 - 10 * violations,
            score=percent / 10,
            max_score=Decimal(10),
            percent=percent,
            passed=True,
        )
        if violations:
            Violation.objects.create(
                company=company,
                attempt=attempt,
                kind="tab_switch",
                points=10,
                strike_no=1,
                occurred_at=started + timedelta(minutes=9),
            )
            self.count("violations")

    def round1(self, company, app, target, reached):
        rng = self.rng
        weights = DEFAULT_SETTINGS["round1.weights"]
        if target in ("round1_scheduled",):
            Interview.objects.create(
                company=company,
                application=app,
                round="round1",
                kind="ai",
                status="scheduled",
                scheduled_at=self.now + timedelta(days=1),
            )
            return
        if target == "no_show":
            Interview.objects.create(
                company=company,
                application=app,
                round="round1",
                kind="ai",
                status="no_show",
                no_show_count=2,
                scheduled_at=self.now - timedelta(days=2),
            )
            return
        passed = target != "rejected"
        parts = {
            k: Decimal(rng.randint(62, 92) if passed else rng.randint(35, 58)) for k in weights
        }
        total = sum(parts[k] * weights[k] for k in weights) / 100
        if not passed:
            total = Decimal("48.00")
        interview = Interview.objects.create(
            company=company,
            application=app,
            round="round1",
            kind="ai",
            status="completed",
            scheduled_at=self.now - timedelta(days=6),
            started_at=self.now - timedelta(days=6),
            ended_at=self.now - timedelta(days=6) + timedelta(minutes=24),
            result="pass" if passed else "fail",
            score=round(total, 2),
        )
        card = Scorecard.objects.create(
            company=company,
            interview=interview,
            technical=parts["technical"],
            problem_solving=parts["problem_solving"],
            practical=parts["practical"],
            communication=parts["communication"],
            confidence=parts["confidence"],
            weights=weights,
            total=round(total, 2),
            result="pass" if passed else "fail",
            summary=(
                "Explained past project clearly; solid fundamentals."
                if passed
                else "Struggled with core concepts asked from the CV."
            ),
            evidence=(
                ["Answer to Q3 described caching correctly"]
                if passed
                else ["Could not explain the main project's database design"]
            ),
        )
        card.ai_result = self.ai(
            company, "score_answer", card, card.total, card.summary, card.evidence
        )
        card.save(update_fields=["ai_result"])

    def round2(self, company, app, assessment):
        if assessment is None:
            return
        percent = Decimal(self.rng.randint(62, 90))
        attempt = AssessmentAttempt.objects.create(
            company=company,
            application=app,
            assessment=assessment,
            status="submitted",
            started_at=self.now - timedelta(days=4),
            submitted_at=self.now - timedelta(days=4),
            score=percent,
            percent=percent,
            passed=True,
        )
        report = Round2Report.objects.create(
            company=company,
            attempt=attempt,
            score=percent,
            passed=True,
            summary="Passed all visible and most hidden test cases; readable code.",
            details={"plagiarism": "none found", "copy_paste_events": 0},
        )
        report.ai_result = self.ai(
            company,
            "evaluate_code",
            report,
            percent,
            report.summary,
            ["4 of 5 test cases passed on first submit"],
        )
        report.save(update_fields=["ai_result"])

    def offer(self, company, app, job, target, reached, users, template):
        sent = self.now - timedelta(days=4)
        status = OfferStatus.SENT
        if "offer_accepted" in reached:
            status = OfferStatus.ACCEPTED
        elif target == "offer_declined":
            status = OfferStatus.DECLINED
        ctc = (job.salary_min + job.salary_max) // 2
        Offer.objects.create(
            company=company,
            application=app,
            template=template,
            designation=job.title,
            ctc=ctc,
            breakup={"basic": ctc * 40 // 100, "hra": ctc * 20 // 100, "special": ctc * 40 // 100},
            joining_date=(self.now + timedelta(days=20)).date(),
            location=job.location,
            status=status,
            created_by=job.owner,
            approved_by=users["hr"],
            approved_at=sent - timedelta(hours=3),
            sent_at=sent,
            valid_until=sent + timedelta(days=7),
            accepted_at=sent + timedelta(days=1) if status == OfferStatus.ACCEPTED else None,
            accepted_ip="127.0.0.1" if status == OfferStatus.ACCEPTED else None,
            declined_at=sent + timedelta(days=2) if status == OfferStatus.DECLINED else None,
            decline_reason=(
                data.SIDE_PATHS["offer_declined"][1] if status == OfferStatus.DECLINED else ""
            ),
        )
        self.count("offers")
        if "offer_accepted" in reached:
            joined = "joined" in reached
            for kind in DocumentKind.values:
                OnboardingDocument.objects.create(
                    company=company,
                    application=app,
                    kind=kind,
                    status="verified" if joined else "uploaded",
                    path=f"{company.slug}/onboarding/{app.pk}/{kind}.pdf",
                    original_name=f"{kind}.pdf",
                    uploaded_at=self.now - timedelta(days=3),
                    verified_by=users["hr"] if joined else None,
                    verified_at=self.now - timedelta(days=2) if joined else None,
                )
            Joining.objects.create(
                company=company,
                application=app,
                joining_date=(
                    (self.now - timedelta(days=1)).date()
                    if joined
                    else (self.now + timedelta(days=20)).date()
                ),
                status="joined" if joined else "confirmed",
                joined_on=(self.now - timedelta(days=1)).date() if joined else None,
            )


# ============================================================================ entry point


@transaction.atomic
def seed_demo(*, password: str, reset: bool = False) -> dict[str, int]:
    existing = Company.objects.filter(slug__in=[s for s, _ in DEMO_COMPANIES])
    if existing.exists():
        if not reset:
            raise SeedError("Demo companies already exist. Run with --reset to recreate them.")
        for company in existing:
            purge_company(company)

    s = Seeder(password)

    # ---------------- Company A: agency with 3 jobs and 30 candidates
    slug, name = DEMO_COMPANIES[0]
    company, users = s.company(slug, name)
    s.count("companies")
    client = Client.objects.create(
        company=company,
        name="Initech Solutions (fictional)",
        industry="Retail analytics",
        contact_name="Client Contact (fictional)",
        contact_email="contact@initech.example.test",
        owner=users["recruiter1"],
    )
    client_user = User.objects.create_user(
        company=company,
        email="client@initech.example.test",
        user_type=UserType.CLIENT,
        full_name="Initech Hiring Lead (fictional)",
    )
    assign_role(client_user, "Client")
    ClientUser.objects.create(company=company, client=client, user=client_user)
    s.count("users")

    questions_author = users["hr"]
    s.question_bank(company, questions_author)
    test = s.aptitude_test(company)
    assessments = s.assessments(company)
    template = OfferTemplate.objects.create(
        company=company,
        name="Standard offer (fictional)",
        validity_days=7,
        body="<h1>Offer of employment</h1><p>Dear {{ name }},</p><p>We are pleased to offer you "
        "the role of {{ designation }} at {{ company }} with an annual CTC of ₹{{ ctc }}, "
        "joining on {{ joining_date }} at {{ location }}.</p>",
    )
    ctx = {
        "test": test,
        "assessments": assessments,
        "offer_template": template,
        "client_user": client_user,
    }

    owners = [users["recruiter1"], users["recruiter2"], users["recruiter1"]]
    for spec, owner in zip(data.JOBS_A, owners, strict=True):
        job = s.job(
            company,
            spec,
            owner,
            users["hr"],
            client=client if spec.get("agency") else None,
            test=test,
            assessment=assessments.get(spec["key"]),
        )
        for i, target in enumerate(data.TARGETS[spec["key"]]):
            cand, has, lines = s.candidate(company, job, spec, target, owner, portal=i < 2)
            s.pipeline(company, job, spec, cand, has, lines, target, users, ctx)
        HiringCost.objects.create(
            company=company,
            job=job,
            source=s.sources["naukri"],
            amount=15000,
            note="Job portal posting",
            spent_on=(s.now - timedelta(days=40)).date(),
        )
        HiringCost.objects.create(
            company=company,
            job=job,
            source=s.sources["linkedin"],
            amount=20000,
            note="Sponsored post",
            spent_on=(s.now - timedelta(days=38)).date(),
        )

    # ---------------- Company B: in-house, small, for isolation demos
    slug, name = DEMO_COMPANIES[1]
    company_b, users_b = s.company(slug, name)
    s.count("companies")
    test_b = s.aptitude_test(company_b)
    s.question_bank(company_b, users_b["hr"])
    job_b = s.job(company_b, data.JOB_B, users_b["recruiter1"], users_b["hr"], test=test_b)
    ctx_b = {"test": test_b, "assessments": {}, "offer_template": None, "client_user": None}
    for target in data.TARGETS_B:
        cand, has, lines = s.candidate(company_b, job_b, data.JOB_B, target, users_b["recruiter1"])
        s.pipeline(company_b, job_b, data.JOB_B, cand, has, lines, target, users_b, ctx_b)

    return s.counts
