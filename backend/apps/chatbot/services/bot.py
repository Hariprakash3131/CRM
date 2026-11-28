"""The chatbot core, shared by the web widget and WhatsApp (build guide Step 6).

Flow: consent → name / email / phone (bot code: contact details never go to the AI) → slot
filling with ai_engine.chat_reply (education, experience, role, skills, projects, expected CTC,
notice period, availability) → CV upload → application via the same submit_application as the
career page (duplicate check, screening, emails). Status check and slot booking need a verified
identity (WhatsApp number or a signed-in candidate). Low confidence → handover to a recruiter.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

from apps.ai_engine import service as ai
from apps.candidates.models import (
    Candidate,
    CandidateProject,
    CandidateSkill,
    SkillSource,
    TimelineEvent,
)
from apps.chatbot import texts
from apps.chatbot.models import ChatChannel, ChatMessage, ChatSession, ChatState
from apps.chatbot.texts import t
from apps.interviews.services import booking
from apps.jobs.models import Application, Job
from apps.jobs.services.applications import (
    ApplicationError,
    Consent,
    CvUpload,
    check_cv,
    reference_for,
    submit_application,
)
from apps.platform.models import RolePermission, User, UserRole
from apps.platform.services.notifications import notify
from common.hashing import email_hash, normalize_phone, phone_hash
from common.statuses import CandidateStatus, JobStatus
from common.storage import put_file, read_file

SLOTS = [
    "education",
    "experience",
    "role",
    "skills",
    "projects",
    "expected_ctc",
    "notice_period",
    "availability",
]
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
TAMIL_RE, DEVANAGARI_RE = re.compile(r"[஀-௿]"), re.compile(r"[ऀ-ॿ]")
MENU_SIZE = 5


@dataclass
class BotTurn:
    session: ChatSession | None = None
    out: list[tuple[str, object, float | None]] = field(default_factory=list)

    @property
    def replies(self) -> list[str]:
        return [text for text, _, _ in self.out]

    def say(self, text: str, outcome=None) -> None:
        if text:
            conf = outcome.data["confidence"] if outcome else None
            self.out.append((text, outcome.result if outcome else None, conf))

    def save(self) -> None:
        for text, result, conf in self.out:
            _out(self.session, text, ai_result=result, confidence=conf)


# ------------------------------------------------------------------ answers → profile values


def parse_months(text: str) -> int | None:
    low = text.lower()
    years = re.search(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?|ஆண்டு|वर्ष|साल)", low)
    months = re.search(r"(\d+)\s*(?:months?|mos?|மாத|महीन)", low)
    if years or months:
        total = float(years.group(1)) * 12 if years else 0
        return int(round(total + (int(months.group(1)) if months else 0)))
    if re.search(r"\b(fresher|no experience|none)\b", low):
        return 0
    bare = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", low)
    return int(round(float(bare.group(1)) * 12)) if bare else None


def parse_ctc(text: str) -> int | None:
    """Rupees per year: "8 LPA", "8.5 lakh", "800000", "12L"."""
    low = text.lower().replace(",", "")
    lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|lacs?|l\b|லட்சம்|लाख)", low)
    if lakh:
        return int(round(float(lakh.group(1)) * 100_000))
    num = re.search(r"\d{5,8}", low)
    return int(num.group(0)) if num else None


def parse_notice_days(text: str) -> int | None:
    low = text.lower()
    if re.search(r"immediate|\bnow\b|^\s*0\s*days?|உடனடி|तुरंत", low):
        return 0
    months = re.search(r"(\d+)\s*(?:months?|மாத|महीन)", low)
    if months:
        return int(months.group(1)) * 30
    days = re.search(r"(\d+)\s*(?:days?|நாள்|दिन)?", low)
    return int(days.group(1)) if days else None


def save_answers(candidate: Candidate, slots: dict) -> None:
    """Chat answers into the candidate profile (CV parsing later adds its own rows)."""
    changed = []
    if slots.get("education"):
        candidate.highest_qualification = slots["education"][:160]
        changed.append("highest_qualification")
    months = parse_months(slots.get("experience", ""))
    if months is not None:
        candidate.total_exp_months = months
        changed.append("total_exp_months")
    ctc = parse_ctc(slots.get("expected_ctc", ""))
    if ctc:
        candidate.expected_ctc = ctc
        changed.append("expected_ctc")
    notice = parse_notice_days(slots.get("notice_period", ""))
    if notice is not None:
        candidate.notice_days = min(notice, 365)
        changed.append("notice_days")
    if slots.get("availability"):
        candidate.availability = slots["availability"][:120]
        changed.append("availability")
    if changed:
        candidate.save(update_fields=[*changed, "updated_at"])
    have = set(candidate.skills.values_list("normalized", flat=True))
    for name in re.split(r"[,;/]| and ", slots.get("skills", "")):
        name = name.strip()[:80]
        if name and name.lower() not in have:
            have.add(name.lower())
            CandidateSkill.objects.create(
                company_id=candidate.company_id,
                candidate=candidate,
                name=name,
                normalized=name.lower(),
                source=SkillSource.CHATBOT,
            )
    if slots.get("projects"):
        CandidateProject.objects.create(
            company_id=candidate.company_id,
            candidate=candidate,
            title=slots["projects"][:200],
            description=slots["projects"],
            source=SkillSource.CHATBOT,
        )


# ------------------------------------------------------------------ helpers


def _out(session, text, *, ai_result=None, confidence=None) -> ChatMessage:
    return ChatMessage.objects.create(
        company_id=session.company_id,
        session=session,
        direction=ChatMessage.Direction.OUT,
        text=text,
        ai_result=ai_result,
        confidence=confidence,
    )


def verified(session: ChatSession) -> bool:
    """WhatsApp numbers are verified by WhatsApp; web chats only when signed in."""
    return session.channel == ChatChannel.WHATSAPP or bool(session.slots.get("_signed_in"))


def known_candidate(session: ChatSession) -> Candidate | None:
    if session.candidate_id:
        return session.candidate
    if session.channel == ChatChannel.WHATSAPP and session.wa_id:
        cand = Candidate.objects.filter(
            company_id=session.company_id, phone_hash=phone_hash(session.wa_id)
        ).first()
        if cand:
            session.candidate = cand
            session.save(update_fields=["candidate", "updated_at"])
        return cand
    return None


def recruiters_to_notify(session: ChatSession) -> list[User]:
    owner = None
    if session.application_id:
        owner = session.application.owner
    elif session.job_id:
        owner = session.job.owner
    if owner:
        return [owner]
    role_ids = RolePermission.objects.filter(
        company_id=session.company_id,
        permission__module="candidates",
        permission__action="update",
        scope="all",
    ).values_list("role_id", flat=True)
    user_ids = UserRole.objects.filter(role_id__in=list(role_ids)).values_list("user_id", flat=True)
    return list(
        User.objects.filter(
            pk__in=list(user_ids), user_type="staff", is_active=True, is_platform_admin=False
        )[:5]
    )


def hand_over(session: ChatSession, reason: str) -> None:
    session.state = ChatState.HANDED_OVER
    session.handed_over_at = timezone.now()
    session.save(update_fields=["state", "handed_over_at", "updated_at"])
    name = session.slots.get("_name") or "A candidate"
    for user in recruiters_to_notify(session):
        notify(
            user,
            kind="chat_handover",
            title=f"{name} needs a recruiter in chat",
            body=reason[:500],
            link=f"/chat/handovers/{session.pk}",
        )


def next_slot(slots: dict) -> str:
    return next((s for s in SLOTS if not slots.get(s)), "")


def _after(slot: str, slots: dict) -> str:
    rest = [s for s in SLOTS[SLOTS.index(slot) + 1 :] if not slots.get(s)] if slot else []
    return rest[0] if rest else ("cv" if not slots.get("_cv") else "")


def _history(session) -> list[dict]:
    rows = session.messages.order_by("-created_at", "-id")[:10]
    return [{"from": "candidate" if m.direction == "in" else "bot", "text": m.text} for m in rows][
        ::-1
    ]


def _open_jobs(company_id):
    return Job.objects.filter(
        company_id=company_id, status=JobStatus.OPEN, published_at__isnull=False
    ).order_by("-published_at")


def _menu(session, kind: str, options: list[tuple[int, str]]) -> str:
    session.slots["_menu"] = {"kind": kind, "ids": [pk for pk, _ in options]}
    return "\n".join(f"{i}. {label}" for i, (_, label) in enumerate(options, 1))


# ------------------------------------------------------------------ public entry points


def start_session(
    company,
    *,
    channel: str,
    language: str = "en",
    job=None,
    candidate=None,
    consent: bool = False,
    wa_id: str = "",
    profile_name: str = "",
) -> tuple[ChatSession, BotTurn]:
    session = ChatSession.objects.create(
        company=company,
        channel=channel,
        language=language if language in texts.LANGUAGES else "en",
        job=job,
        wa_id=wa_id,
        wa_id_hash=phone_hash(wa_id) if wa_id else "",
        candidate=candidate,
        slots={},
        last_message_at=timezone.now(),
    )
    slots = session.slots
    if job is not None:
        slots["role"] = job.title
    if candidate is not None:  # signed-in candidate: identity known and verified
        slots.update(
            _name=candidate.full_name,
            _email=candidate.email,
            _phone=candidate.phone,
            _signed_in=True,
        )
    if wa_id:
        slots["_phone"] = wa_id
        if profile_name:
            slots["_name"] = profile_name[:200]
        known = known_candidate(session)  # the number is verified by WhatsApp
        if known is not None:
            slots.update(_name=known.full_name, _email=known.email)
    turn = BotTurn(session=session)
    if consent:
        slots["_consent"] = True
        _ask_current(session, turn)
    else:
        turn.say(t("consent", session.language, company=company.name))
        session.current_slot = "_consent"
    session.save()
    turn.save()
    return session, turn


def _ask_identity_or_slot(session, turn: BotTurn) -> bool:
    """Ask the next identity question. Returns True if one was asked."""
    lang, slots = session.language, session.slots
    for key, text_key in (("_name", "ask_name"), ("_email", "ask_email"), ("_phone", "ask_phone")):
        if not slots.get(key):
            session.current_slot = key
            turn.say(t(text_key, lang))
            return True
    return False


def _ask_current(session, turn: BotTurn) -> None:
    """Re-ask whatever is pending (after a language switch, etc.)."""
    if not session.slots.get("_consent"):
        session.current_slot = "_consent"
        turn.say(t("consent", session.language, company=session.company.name))
    elif not _ask_identity_or_slot(session, turn):
        slot = next_slot(session.slots)
        if slot:
            from apps.ai_engine.fake import SLOT_QUESTIONS  # same wording the AI is told to use

            session.current_slot = slot
            turn.say(SLOT_QUESTIONS[slot][session.language])
        elif not session.slots.get("_cv"):
            session.current_slot = "cv"
            turn.say(t("ask_cv", session.language))


def switch_language(session: ChatSession, language: str) -> BotTurn:
    turn = BotTurn(session=session)
    session.language = language if language in texts.LANGUAGES else "en"
    turn.say(t("language_set", session.language))
    _ask_current(session, turn)
    session.save()
    turn.save()
    return turn


def _language_command(text: str) -> str | None:
    low = text.strip().lower().strip(".!")
    for code, words in texts.LANGUAGE_WORDS.items():
        if low in words or low in (f"/lang {code}", f"lang {code}"):
            return code
    return None


def _detect_script(text: str) -> str | None:
    if TAMIL_RE.search(text):
        return "ta"
    if DEVANAGARI_RE.search(text):
        return "hi"
    return None


@transaction.atomic
def handle_message(
    session: ChatSession,
    text: str = "",
    *,
    cv: CvUpload | None = None,
    provider_message_id: str = "",
) -> BotTurn:
    session = (
        ChatSession.objects.select_for_update().select_related("company", "job").get(pk=session.pk)
    )
    text = (text or "").strip()[:2000]
    ChatMessage.objects.create(
        company_id=session.company_id,
        session=session,
        direction=ChatMessage.Direction.IN,
        text=text or (f"[CV: {cv.name}]" if cv else ""),
        provider_message_id=provider_message_id[:200],
    )
    session.last_message_at = timezone.now()
    turn = BotTurn(session=session)
    if session.state == ChatState.HANDED_OVER:
        session.save(update_fields=["last_message_at", "updated_at"])
        return turn  # a recruiter answers from the handover queue
    _turn(session, text, cv, turn)
    session.save()
    turn.save()
    return turn


def _turn(session, text, cv, turn: BotTurn) -> None:
    lang_cmd = _language_command(text) if text else None
    if lang_cmd:
        session.language = lang_cmd
        turn.say(t("language_set", lang_cmd))
        _ask_current(session, turn)
        return
    script = _detect_script(text) if text else None
    if script and script != session.language:
        session.language = script

    slots, lang = session.slots, session.language
    if not slots.get("_consent"):
        if text.lower().strip(" .!") in texts.YES_WORDS:
            slots["_consent"] = True
            _ask_current(session, turn)
        else:
            turn.say(t("consent_needed", lang))
        return
    if slots.get("_menu") and text and _menu_choice(session, text, turn):
        return
    if cv is not None:
        if _take_cv(session, cv, turn):
            _finish_or_ask(session, turn)
        return
    if session.current_slot in ("_name", "_email", "_phone") and text:
        _take_identity(session, text, turn)
        return
    if session.state == ChatState.COMPLETED or session.application_id:
        _side_turn(session, text, turn, fallback="anything_else")
        return
    if session.current_slot == "cv" and not next_slot(slots):
        _side_turn(session, text, turn, fallback="ask_cv")
        return
    _ai_turn(session, text, turn)


def _finish_or_ask(session, turn: BotTurn) -> None:
    slots = session.slots
    if session.application_id or session.state == ChatState.COMPLETED:
        return
    if (
        all(slots.get(k) for k in ("_name", "_email", "_phone", "_cv"))
        and session.job_id
        and (not next_slot(slots))
    ):
        _finish(session, turn)
    else:
        _ask_current(session, turn)


def _side_turn(session, text: str, turn: BotTurn, *, fallback: str) -> None:
    """Outside slot filling (waiting for the CV, or after applying): status, booking and
    questions still go through the AI; anything else gets the fixed `fallback` text."""
    try:
        outcome = ai.chat_reply(
            session.company,
            message=text,
            language=session.language,
            slots={k: v for k, v in session.slots.items() if not k.startswith("_")},
            next_slot="cv" if fallback == "ask_cv" else "done",
            history=_history(session),
            obj=session,
        )
    except ai.AIError as exc:
        turn.say(t("handover", session.language))
        hand_over(session, f"AI unavailable: {exc}")
        return
    d = outcome.data
    if d["intent"] == "status_check":
        _status(session, turn)
    elif d["intent"] == "slot_booking":
        _offer_slots(session, turn)
    elif d["handover"]:
        turn.say(d["reply"], outcome)
        hand_over(session, f"Low confidence ({d['confidence']:.2f}) on: {text[:200]}")
    elif d["intent"] == "greeting":
        turn.say(d["reply"], outcome)
    else:
        turn.say(t(fallback, session.language))


def _take_identity(session, text: str, turn: BotTurn) -> None:
    slots, lang, slot = session.slots, session.language, session.current_slot
    if slot == "_name":
        name = re.sub(r"\s+", " ", text)[:200]
        if len(name) < 2:
            turn.say(t("ask_name", lang))
            return
        slots["_name"] = name
    elif slot == "_email":
        if not EMAIL_RE.match(text):
            turn.say(t("bad_email", lang))
            return
        slots["_email"] = text.lower()
    elif slot == "_phone":
        try:
            slots["_phone"] = normalize_phone(text)
        except ValueError:
            turn.say(t("bad_phone", lang))
            return
    _ask_current(session, turn)


def _ai_turn(session, text: str, turn: BotTurn) -> None:
    slots, lang = session.slots, session.language
    slot = next_slot(slots) if session.current_slot not in ("cv",) else ""
    public = {k: v for k, v in slots.items() if not k.startswith("_")}
    try:
        outcome = ai.chat_reply(
            session.company,
            message=text,
            language=lang,
            slots=public,
            next_slot=slot,
            following_slot=_after(slot, slots) if slot else "",
            history=_history(session),
            obj=session,
        )
    except ai.AIError as exc:
        turn.say(t("handover", lang))
        hand_over(session, f"AI unavailable: {exc}")
        return
    d = outcome.data
    reply = d["reply"]
    if d["handover"]:
        turn.say(reply, outcome)
        hand_over(session, f"Low confidence ({d['confidence']:.2f}) on: {text[:200]}")
        return
    if d["intent"] == "status_check":
        _status(session, turn)
        return
    if d["intent"] == "slot_booking":
        _offer_slots(session, turn)
        return
    for key, value in (d.get("extracted") or {}).items():
        if key in SLOTS and isinstance(value, str) and value.strip():
            slots[key] = value.strip()[:500]
    if slots.get("role") and session.job_id is None:
        if not _resolve_job(session, turn):
            return
    turn.say(reply, outcome)
    if slot and not slots.get(slot):
        session.current_slot = slot  # the AI did not get an answer; it re-asks in its reply
        return
    session.current_slot = next_slot(slots)
    if not session.current_slot:
        if slots.get("_cv"):
            _finish_or_ask(session, turn)
        else:
            session.current_slot = "cv"
            if "cv" not in reply.lower():
                turn.say(t("ask_cv", session.language))


def _resolve_job(session, turn: BotTurn) -> bool:
    """Match the role answer to an open job; otherwise offer a menu. True = continue."""
    role = session.slots["role"].lower()
    jobs = list(_open_jobs(session.company_id)[:50])
    ref = re.search(r"job-(\d+)", role)
    hits = [
        j
        for j in jobs
        if (ref and j.pk == int(ref.group(1))) or j.title.lower() in role or role in j.title.lower()
    ]
    if len(hits) == 1:
        session.job = hits[0]
        session.slots["role"] = hits[0].title
        return True
    if not jobs:
        turn.say(t("no_jobs", session.language))
        hand_over(session, "Candidate wants to apply but no job is open.")
        return False
    options = [(j.pk, j.title) for j in (hits or jobs)[:MENU_SIZE]]
    turn.say(t("choose_job", session.language) + "\n" + _menu(session, "job", options))
    session.current_slot = "_menu"
    return False


def _menu_choice(session, text: str, turn: BotTurn) -> bool:
    menu = session.slots["_menu"]
    m = re.fullmatch(r"\s*(\d{1,2})\s*", text)
    if not m or not 1 <= int(m.group(1)) <= len(menu["ids"]):
        turn.say(t("pick_number", session.language))
        return True
    chosen = menu["ids"][int(m.group(1)) - 1]
    session.slots.pop("_menu")
    if menu["kind"] == "job":
        job = _open_jobs(session.company_id).filter(pk=chosen).first()
        if job is None:
            return False
        session.job = job
        session.slots["role"] = job.title
        _ask_current(session, turn)
        return True
    if menu["kind"] == "slot":
        interview_id = menu["interview"]
        interview = booking.Interview.objects.filter(
            pk=interview_id, company_id=session.company_id
        ).first()
        try:
            interview = booking.book_slot(interview, chosen, via=session.channel)
        except booking.SlotTaken:
            turn.say(t("slot_taken", session.language))
            _offer_slots(session, turn)
            return True
        when = timezone.localtime(interview.scheduled_at).strftime("%d %b %Y, %I:%M %p")
        turn.say(t("booked", session.language, when=when))
        return True
    return False


def _take_cv(session, cv: CvUpload, turn: BotTurn) -> None:
    try:
        ext, _ = check_cv(cv)
    except ApplicationError as exc:
        turn.say(t("bad_cv", session.language, error=str(exc)))
        return False
    path = put_file(
        f"companies/{session.company_id}/chat/{session.pk}/{uuid.uuid4().hex}{ext}", cv.content
    )
    session.slots["_cv"] = {"path": path, "name": cv.name[:255]}
    if session.current_slot == "cv":
        session.current_slot = ""
    return True


def _finish(session, turn: BotTurn) -> None:
    slots = session.slots
    job = session.job
    if job.status != JobStatus.OPEN:
        turn.say(t("no_jobs", session.language))
        return
    cv = CvUpload(read_file(slots["_cv"]["path"]), slots["_cv"]["name"])
    whatsapp = session.channel == ChatChannel.WHATSAPP
    try:
        outcome = submit_application(
            session.company,
            job,
            full_name=slots.get("_name") or slots["_email"].split("@")[0],
            email=slots["_email"],
            phone=slots.get("_phone", ""),
            cv=cv,
            consent=Consent(basis="whatsapp_chat" if whatsapp else "web_chat"),
            default_source="whatsapp" if whatsapp else "chatbot",
        )
    except ApplicationError as exc:
        if exc.code != "already_applied":
            turn.say(t("bad_cv", session.language, error=str(exc)))
            return
        cand = Candidate.objects.get(
            company_id=session.company_id, email_hash=email_hash(slots["_email"])
        )
        app = Application.objects.get(job=job, candidate=cand)
        session.candidate, session.application = cand, app
        session.state = ChatState.COMPLETED
        turn.say(t("already_applied", session.language, job=job.title))
        return
    session.candidate, session.application = outcome.candidate, outcome.application
    session.state = ChatState.COMPLETED
    session.current_slot = ""
    answers = {k: v for k, v in slots.items() if not k.startswith("_")}
    save_answers(outcome.candidate, answers)
    TimelineEvent.objects.create(
        company_id=session.company_id,
        candidate=outcome.candidate,
        application=outcome.application,
        kind="chatbot_answers",
        title=f"Details collected by the {'WhatsApp' if whatsapp else 'web'} chatbot",
        payload={"session_id": session.pk, "answers": answers, "language": session.language},
    )
    turn.say(
        t("applied", session.language, job=job.title, reference=reference_for(outcome.application))
    )


def _status(session, turn: BotTurn) -> None:
    lang = session.language
    if not verified(session):
        turn.say(t("login_needed", lang))
        return
    cand = known_candidate(session)
    apps = list(cand.applications.select_related("job")) if cand else []
    if not apps:
        turn.say(t("status_none", lang))
        return
    lines = [t("status_intro", lang)] + [
        t("status_line", lang, job=a.job.title, status=CandidateStatus(a.status).label)
        for a in apps
    ]
    turn.say("\n".join(lines))


def _offer_slots(session, turn: BotTurn) -> None:
    lang = session.language
    if not verified(session):
        turn.say(t("login_needed", lang))
        return
    cand = known_candidate(session)
    interview = booking.waiting_interviews(cand).first() if cand else None
    if interview is None:
        turn.say(t("no_interview", lang))
        return
    slots = booking.free_slots(interview)
    if not slots:
        turn.say(t("no_slots", lang))
        hand_over(session, "No free interview slots for a candidate who asked to book.")
        return
    options = [(s.pk, timezone.localtime(s.start_at).strftime("%a %d %b, %I:%M %p")) for s in slots]
    turn.say(t("slots_intro", lang) + "\n" + _menu(session, "slot", options))
    session.slots["_menu"]["interview"] = interview.pk
