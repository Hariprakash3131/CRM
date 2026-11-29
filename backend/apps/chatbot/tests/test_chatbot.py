"""Chatbot: web flow fills profile and applies (acceptance 2), languages, handover, WhatsApp
webhook with signature (acceptance 1, WhatsApp part), status check and slot booking."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.ai_engine.models import AIResult
from apps.candidates.models import Candidate, ScreeningResult, TimelineEvent
from apps.chatbot import whatsapp
from apps.chatbot.models import ChatMessage, ChatSession, WhatsAppEvent
from apps.chatbot.services.bot import parse_ctc, parse_months, parse_notice_days
from apps.interviews.models import Interview, InterviewSlot
from apps.jobs.models import Application
from apps.platform.models import MessageLog, Notification
from seed.files import make_pdf

from .conftest import VERIFY, strong_cv, wa_payload

pytestmark = pytest.mark.django_db

ANSWERS = [
    ("education", "B.E Computer Science"),
    ("experience", "3 years 4 months"),
    ("skills", "Python, Django, REST APIs, MySQL"),
    ("projects", "Hiring tracker built with Django and MySQL"),
    ("expected_ctc", "8.5 LPA"),
    ("notice_period", "30 days"),
    ("availability", "Weekdays after 5 pm"),
]


def run_identity(chat, name="Divya Sekar", email="divya.s@example.test", phone="98765 00001"):
    chat.say(name)
    chat.say(email)
    return chat.say(phone)


# ---------------------------------------------------------------- web: full flow


def test_web_chat_collects_details_and_cv_then_applies(
    web_chat, company_a, screen_job, capture_prompts
):
    chat = web_chat()
    first = chat.start(company_a, screen_job)
    assert first["replies"] == ["Thank you. What is your full name?"]
    r = run_identity(chat)
    assert r["current_slot"] == "education"  # role is known from the job page
    for slot, answer in ANSWERS:
        assert r["current_slot"] == slot, (slot, r)
        r = chat.say(answer)
    assert r["current_slot"] == "cv" and "CV" in r["replies"][-1]

    r = chat.say(cv=make_pdf(strong_cv("Divya Sekar", "divya.s@example.test")))
    assert r["state"] == "completed"
    assert "APP-" in r["replies"][-1] and screen_job.title in r["replies"][-1]

    app = Application.objects.get(job=screen_job)
    cand = app.candidate
    assert app.source.code == "chatbot"
    assert cand.full_name == "Divya Sekar" and cand.phone == "+919876500001"
    assert cand.expected_ctc == 850000 and cand.notice_days == 30
    assert cand.availability == "Weekdays after 5 pm"
    assert cand.skills.filter(source="chatbot").exists() or cand.skills.exists()
    assert cand.projects.filter(source="chatbot").exists()
    answers = TimelineEvent.objects.get(candidate=cand, kind="chatbot_answers").payload["answers"]
    assert answers["expected_ctc"] == "8.5 LPA" and answers["role"] == screen_job.title
    applied = TimelineEvent.objects.get(application=app, kind="applied").payload["consent"]
    assert applied["basis"] == "web_chat"

    # acceptance 2: match % with reasons and the automatic email
    result = ScreeningResult.objects.get(application=app)
    assert result.score >= 60 and result.reason and result.evidence
    app.refresh_from_db()
    assert app.status == "shortlisted"
    assert MessageLog.objects.filter(
        related_id=app.pk, template__code="screening_shortlisted", channel="email"
    ).exists()

    # every conversational reply came from ai_engine.chat_reply and is logged
    session = ChatSession.objects.get(pk=chat.id)
    assert AIResult.objects.filter(function="chat_reply").count() >= len(ANSWERS)
    assert session.messages.filter(direction="out", ai_result__isnull=False).count() >= len(ANSWERS)
    # contact details never reach the AI (they are handled by bot code, not chat_reply)
    prompts = str(capture_prompts)
    assert "divya.s@example.test" not in prompts and "9876500001" not in prompts
    assert "B.E Computer Science" in prompts  # the answers themselves do go to the AI


def test_consent_is_asked_first(web_chat, company_a, screen_job):
    chat = web_chat()
    r = chat.start(company_a, screen_job, consent=False)
    assert "Reply YES" in r["replies"][0]
    assert chat.say("maybe later")["replies"] == ["Please reply YES to agree before we continue."]
    assert chat.say("yes")["replies"] == ["Thank you. What is your full name?"]


def test_bad_email_phone_and_cv_are_asked_again(web_chat, company_a, screen_job):
    chat = web_chat()
    chat.start(company_a, screen_job)
    chat.say("Divya Sekar")
    assert "email" in chat.say("not-an-email")["replies"][0].lower()
    chat.say("divya.s@example.test")
    assert "10-digit" in chat.say("12345")["replies"][0]
    chat.say("98765 00001")
    r = chat.say(cv=b"MZ not a cv", name="cv.exe")
    assert "could not use that file" in r["replies"][0]


def test_without_a_job_the_role_picks_an_open_job(web_chat, company_a, staff, make_job):
    make_job(company_a, staff["recruiter"], title="Python Developer")
    make_job(company_a, staff["recruiter"], title="React Developer")
    chat = web_chat()
    chat.start(company_a)
    run_identity(chat)
    chat.say("B.E")
    r = chat.say("2 years")
    assert r["current_slot"] == "role"
    r = chat.say("Developer")  # matches two jobs -> menu
    assert "1. " in r["replies"][0] and "2. " in r["replies"][0]
    r = chat.say("2")
    session = ChatSession.objects.get(pk=chat.id)
    assert session.job.title in ("Python Developer", "React Developer")
    assert r["current_slot"] == "skills"


# ---------------------------------------------------------------- languages


def test_language_switch_by_word_endpoint_and_script(api, web_chat, company_a, screen_job):
    chat = web_chat()
    chat.start(company_a, screen_job)
    r = chat.say("Tamil")
    assert r["language"] == "ta" and r["replies"][0] == "சரி, இனி தமிழில் தொடர்வோம்."
    assert r["replies"][1] == "நன்றி. உங்கள் முழுப் பெயர் என்ன?"

    r = api().post(
        f"/api/v1/chat/sessions/{chat.id}/language/",
        {"language": "hi"},
        format="json",
        HTTP_X_CHAT_TOKEN=chat.token,
    )
    assert r.status_code == 200 and r.data["language"] == "hi"
    assert r.data["replies"][0] == "ठीक है, अब हम हिंदी में बात करेंगे।"

    run_identity(chat)
    r = chat.say("பி.இ கணினி அறிவியல்")  # Tamil script -> Tamil replies
    assert r["language"] == "ta" and "நன்றி" in r["replies"][0]


# ---------------------------------------------------------------- handover


def test_low_confidence_hands_over_to_recruiter(api, web_chat, company_a, staff, screen_job):
    chat = web_chat()
    chat.start(company_a, screen_job)
    run_identity(chat)
    r = chat.say("Do you sponsor visas for this role?")
    assert r["state"] == "handed_over" and "recruiter" in r["replies"][0].lower()
    assert Notification.objects.filter(user=screen_job.owner, kind="chat_handover").exists()
    assert chat.say("Hello?")["replies"] == []  # the bot stays quiet; a person answers

    rec = api(staff["recruiter"])
    queue = rec.get("/api/v1/chat/handovers/").data["results"]
    assert [q["id"] for q in queue] == [chat.id] and queue[0]["name"] == "Divya Sekar"
    assert rec.post(f"/api/v1/chat/handovers/{chat.id}/take/").data["handed_over_to"] == (
        staff["recruiter"].pk
    )
    r = rec.post(
        f"/api/v1/chat/handovers/{chat.id}/reply/",
        {"text": "We do not sponsor visas for this role."},
        format="json",
    )
    assert r.status_code == 201
    msgs = (
        api().get(f"/api/v1/chat/sessions/{chat.id}/messages/", HTTP_X_CHAT_TOKEN=chat.token).data
    )
    assert msgs[-1]["text"] == "We do not sponsor visas for this role."
    assert rec.post(f"/api/v1/chat/handovers/{chat.id}/release/").data["state"] == "active"
    assert chat.say("B.E")["replies"]  # bot answers again


def test_handover_queue_is_company_scoped_and_token_protected(
    api, web_chat, company_a, company_b, make_user, screen_job
):
    chat = web_chat()
    chat.start(company_a, screen_job)
    run_identity(chat)
    chat.say("Is the salary negotiable?")
    b_hr = make_user(company_b, "HR Manager")
    assert api(b_hr).get("/api/v1/chat/handovers/").data["results"] == []
    assert api(b_hr).post(f"/api/v1/chat/handovers/{chat.id}/take/").status_code == 404
    r = api().post(
        f"/api/v1/chat/sessions/{chat.id}/messages/",
        {"text": "hi"},
        format="json",
        HTTP_X_CHAT_TOKEN="wrong-token",
    )
    assert r.status_code == 404
    cand_user = make_user(company_a, "Candidate", user_type="candidate")
    assert api(cand_user).get("/api/v1/chat/handovers/").status_code == 403


# ---------------------------------------------------------------- status (verified only)


def test_web_status_needs_sign_in(web_chat, company_a, screen_job, api, make_user):
    chat = web_chat()
    chat.start(company_a, screen_job)
    run_identity(chat)
    r = chat.say("What is my application status")
    assert "sign in" in r["replies"][0]

    cand = Candidate.objects.create(
        company=company_a,
        full_name="Signed In",
        email="signed.in@example.test",
        phone="+919876500009",
    )
    Application.objects.create(
        company=company_a,
        job=screen_job,
        candidate=cand,
        applied_at=timezone.now(),
        status="shortlisted",
    )
    user = make_user(company_a, None, user_type="candidate", email="signed.in@example.test")
    cand.user = user
    cand.save()
    chat2 = web_chat(api(user))
    first = chat2.start(company_a)
    assert first["replies"][0].startswith("What is your highest")  # identity known
    r = chat2.say("status please")
    assert f"{screen_job.title}: Shortlisted" in r["replies"][0]


# ---------------------------------------------------------------- WhatsApp webhook


def test_webhook_verification(api, wa_settings):
    ok = api().get(
        "/api/v1/webhooks/whatsapp/",
        {"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "42"},
    )
    assert ok.status_code == 200 and ok.content == b"42"
    bad = api().get(
        "/api/v1/webhooks/whatsapp/",
        {"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"},
    )
    assert bad.status_code == 403


def test_webhook_signature_is_checked(wa_post, wa_settings):
    payload = wa_payload("919876500002", "wamid.1", text="Hi")
    r = wa_post(payload, signature="sha256=" + "0" * 64)
    assert r.status_code == 401
    assert not ChatSession.objects.exists()
    assert WhatsAppEvent.objects.get().signature_ok is False
    assert wa_post(payload, signature="").status_code == 401
    assert wa_post(payload).status_code == 200 and ChatSession.objects.count() == 1


def test_whatsapp_apply_end_to_end(wa_post, wa_settings, screen_job, monkeypatch):
    """Acceptance 1 (WhatsApp part): a candidate applies from WhatsApp."""
    wa = "919876500003"
    n = iter(range(100))

    def send(text="", **kw):
        return wa_post(wa_payload(wa, f"wamid.{next(n)}", text=text, **kw))

    send("Hi")
    session = ChatSession.objects.get()
    assert session.channel == "whatsapp" and session.slots["_phone"] == "+919876500003"
    assert session.slots["_name"] == "Divya Sekar"  # WhatsApp profile name
    send("YES")
    send("divya.wa@example.test")
    send("B.E Computer Science")
    send("3 years 4 months")
    send("Python Developer")  # role -> the open job
    session.refresh_from_db()
    assert session.job_id == screen_job.pk
    for _, answer in ANSWERS[2:]:
        send(answer)
    cv = make_pdf(strong_cv("Divya Sekar", "divya.wa@example.test"))
    monkeypatch.setattr(whatsapp, "download_media", lambda media_id, token: cv)
    send(document={"id": "media-1", "filename": "Divya_CV.pdf", "mime_type": "application/pdf"})

    app = Application.objects.get(job=screen_job)
    assert app.source.code == "whatsapp" and app.candidate.phone == "+919876500003"
    session.refresh_from_db()
    assert session.state == "completed" and session.application_id == app.pk
    outbound = MessageLog.objects.filter(channel="whatsapp", template__code="chat_reply")
    assert outbound.count() >= 10 and all(m.to_masked.endswith("03") for m in outbound)
    assert "APP-" in outbound.order_by("-id").first().body

    # Meta re-delivers the same message id: handled once
    before = ChatMessage.objects.count()
    wa_post(wa_payload(wa, "wamid.0", text="Hi"))
    assert ChatMessage.objects.count() == before

    # status check over WhatsApp (number verified by WhatsApp)
    send("status")
    last = outbound.order_by("-id").first().body
    assert screen_job.title in last


def test_whatsapp_slot_booking(wa_post, wa_settings, company_a, screen_job):
    wa = "919876500004"
    cand = Candidate.objects.create(
        company=company_a,
        full_name="Booking Person",
        email="book.p@example.test",
        phone="+919876500004",
    )
    app = Application.objects.create(
        company=company_a,
        job=screen_job,
        candidate=cand,
        applied_at=timezone.now(),
        status="aptitude_passed",
    )
    interview = Interview.objects.create(
        company=company_a, application=app, round="round1", kind="ai", status="pending_slot"
    )
    start = timezone.now() + timedelta(days=1)
    slots = [
        InterviewSlot.objects.create(
            company=company_a,
            round="round1",
            job=screen_job,
            start_at=start + timedelta(hours=i),
            end_at=start + timedelta(hours=i, minutes=30),
        )
        for i in range(2)
    ]
    InterviewSlot.objects.create(
        company=company_a,
        round="round1",
        start_at=start,
        end_at=start + timedelta(minutes=30),
        is_booked=True,
    )
    wa_post(wa_payload(wa, "w1", text="Hi"))
    wa_post(wa_payload(wa, "w2", text="yes"))
    session = ChatSession.objects.get()
    assert session.candidate_id == cand.pk  # known number: identity filled from the profile
    wa_post(wa_payload(wa, "w3", text="I want to book a slot"))
    menu = MessageLog.objects.filter(channel="whatsapp").order_by("-id").first().body
    assert "1. " in menu and "2. " in menu and "3. " not in menu
    wa_post(wa_payload(wa, "w4", text="2"))
    interview.refresh_from_db()
    assert interview.status == "scheduled" and interview.slot_id == slots[1].pk
    slots[1].refresh_from_db()
    assert slots[1].is_booked
    replies = MessageLog.objects.filter(channel="whatsapp", template__code="chat_reply")
    assert "Booked" in replies.order_by("-id").first().body
    assert MessageLog.objects.filter(
        template__code="interview_scheduled", channel="whatsapp"
    ).exists()
    assert TimelineEvent.objects.filter(kind="interview_booked", application=app).exists()


def test_unknown_number_is_ignored(wa_post, wa_settings):
    payload = wa_payload("919876500005", "x1", text="Hi")
    payload["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"] = "999"
    assert wa_post(payload).status_code == 200
    assert not WhatsAppEvent.objects.exists() and not ChatSession.objects.exists()


# ---------------------------------------------------------------- answer parsing


@pytest.mark.parametrize(
    "text,value",
    [
        ("8 LPA", 800000),
        ("8.5 lakhs", 850000),
        ("12L", 1200000),
        ("₹ 9,50,000", 950000),
        ("not sure", None),
    ],
)
def test_parse_ctc(text, value):
    assert parse_ctc(text) == value


@pytest.mark.parametrize(
    "text,value",
    [("3 years 4 months", 40), ("2.5 years", 30), ("6 months", 6), ("fresher", 0), ("4", 48)],
)
def test_parse_months(text, value):
    assert parse_months(text) == value


@pytest.mark.parametrize(
    "text,value", [("30 days", 30), ("2 months", 60), ("Immediate", 0), ("15", 15)]
)
def test_parse_notice(text, value):
    assert parse_notice_days(text) == value
