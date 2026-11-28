"""Status enums exactly as in the brief §5 (CLAUDE.md: statuses are enums exactly as in the brief).

Change a status only through the module's status service (it writes status_history and
timeline_events), never by assigning the field directly in a view.
"""

from django.db import models


class CandidateStatus(models.TextChoices):
    """Per application (a candidate can apply to several jobs). Brief §5 "Candidate statuses"."""

    # main flow, in order
    APPLIED = "applied", "Applied"
    PROFILE_COMPLETE = "profile_complete", "Profile complete"
    SCREENED = "screened", "Screened"
    SHORTLISTED = "shortlisted", "Shortlisted"
    APTITUDE_INVITED = "aptitude_invited", "Aptitude invited"
    APTITUDE_PASSED = "aptitude_passed", "Aptitude passed"
    ROUND1_SCHEDULED = "round1_scheduled", "Round 1 scheduled"
    ROUND1_PASSED = "round1_passed", "Round 1 passed"
    ROUND2_PASSED = "round2_passed", "Round 2 passed"
    CLIENT_APPROVED = "client_approved", "Client approved"  # agency jobs only
    HR_INTERVIEW = "hr_interview", "HR interview"
    SELECTED = "selected", "Selected"
    OFFER_SENT = "offer_sent", "Offer sent"
    OFFER_ACCEPTED = "offer_accepted", "Offer accepted"
    JOINED = "joined", "Joined"
    # side statuses
    NOT_QUALIFIED = "not_qualified", "Not qualified"
    REJECTED = "rejected", "Rejected"  # always with a reason
    ON_HOLD = "on_hold", "On hold"
    WITHDRAWN = "withdrawn", "Withdrawn"
    OFFER_DECLINED = "offer_declined", "Offer declined"
    NO_SHOW = "no_show", "No-show"
    UNDER_INTEGRITY_REVIEW = "under_integrity_review", "Under integrity review"


MAIN_FLOW = [
    CandidateStatus.APPLIED,
    CandidateStatus.PROFILE_COMPLETE,
    CandidateStatus.SCREENED,
    CandidateStatus.SHORTLISTED,
    CandidateStatus.APTITUDE_INVITED,
    CandidateStatus.APTITUDE_PASSED,
    CandidateStatus.ROUND1_SCHEDULED,
    CandidateStatus.ROUND1_PASSED,
    CandidateStatus.ROUND2_PASSED,
    CandidateStatus.CLIENT_APPROVED,
    CandidateStatus.HR_INTERVIEW,
    CandidateStatus.SELECTED,
    CandidateStatus.OFFER_SENT,
    CandidateStatus.OFFER_ACCEPTED,
    CandidateStatus.JOINED,
]
SIDE_STATUSES = [
    CandidateStatus.NOT_QUALIFIED,
    CandidateStatus.REJECTED,
    CandidateStatus.ON_HOLD,
    CandidateStatus.WITHDRAWN,
    CandidateStatus.OFFER_DECLINED,
    CandidateStatus.NO_SHOW,
    CandidateStatus.UNDER_INTEGRITY_REVIEW,
]


class JobStatus(models.TextChoices):
    """Brief §5: Draft → Pending approval → Open → On hold → Closed (filled / cancelled)."""

    DRAFT = "draft", "Draft"
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    OPEN = "open", "Open"
    ON_HOLD = "on_hold", "On hold"
    CLOSED = "closed", "Closed"


class JobCloseReason(models.TextChoices):
    FILLED = "filled", "Filled"
    CANCELLED = "cancelled", "Cancelled"


class ScreeningDecision(models.TextChoices):
    """Brief §6.1: ≥60 Shortlisted · 40–59 Recruiter review · <40 Not qualified (defaults)."""

    SHORTLISTED = "shortlisted", "Shortlisted"
    RECRUITER_REVIEW = "recruiter_review", "Recruiter review"
    NOT_QUALIFIED = "not_qualified", "Not qualified"


class ViolationKind(models.TextChoices):
    """Brief §6.2 "Violations recorded"."""

    NO_FACE = "no_face", "No face in camera"
    MULTIPLE_FACES = "multiple_faces", "More than one face"
    LOOKING_AWAY = "looking_away", "Looking away > 5 seconds"
    VOICE_DETECTED = "voice_detected", "Talking / other voices"
    TAB_SWITCH = "tab_switch", "Tab or window switch"
    FULLSCREEN_EXIT = "fullscreen_exit", "Left full screen"
    SCREEN_SHARE_STOPPED = "screen_share_stopped", "Screen share stopped"
    COPY_PASTE = "copy_paste", "Copy / paste"
    PHONE_DETECTED = "phone_detected", "Phone detected"


class OfferStatus(models.TextChoices):
    """Brief §6.4: draft → HR Manager approves → sent → accepted (OTP) / declined / expired."""

    DRAFT = "draft", "Draft"
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    APPROVED = "approved", "Approved"
    SENT = "sent", "Sent"
    ACCEPTED = "accepted", "Accepted"
    DECLINED = "declined", "Declined"
    EXPIRED = "expired", "Expired"
    WITHDRAWN = "withdrawn", "Withdrawn"


class HRDecision(models.TextChoices):
    """Brief §6.3: HR must enter feedback and a reason before saving one of these."""

    SELECTED = "selected", "Selected"
    REJECTED = "rejected", "Rejected"
    ON_HOLD = "on_hold", "On hold"
