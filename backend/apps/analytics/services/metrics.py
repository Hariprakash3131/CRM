"""Dashboard numbers (brief §7.2), read ONLY from the vw_* reporting views through the
`reporting` connection (MySQL user crm_report: SELECT on views, no base tables — rule 9).

Every query is parameterised; filter columns come from a whitelist per view. A filter is applied
only to views that carry that column (e.g. cost-per-hire has no source).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.db import connections
from django.utils import timezone

from common.statuses import MAIN_FLOW

DB = "reporting"

# view -> (date column or None, filter columns it carries)
VIEW_COLUMNS: dict[str, tuple[str | None, set[str]]] = {
    "vw_jobs": ("created_date", {"job_id", "client_id", "recruiter_id"}),
    "vw_funnel_reached": ("applied_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_applications_daily": ("applied_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_screening_stats": ("screened_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_aptitude_stats": ("submitted_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_interview_stats": ("scheduled_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_round2_stats": ("submitted_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_offer_stats": ("sent_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_time_to_hire": ("joined_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_hiring_costs": ("spent_on", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_cost_per_hire": (None, {"job_id", "client_id", "recruiter_id"}),
    "vw_source_quality": ("applied_date", {"job_id", "client_id", "recruiter_id", "source_id"}),
    "vw_recruiter_performance": (
        "applied_date",
        {"job_id", "client_id", "recruiter_id", "source_id"},
    ),
    "vw_integrity_pending": (
        "submitted_date",
        {"job_id", "client_id", "recruiter_id", "source_id"},
    ),
    "vw_open_applications": (None, {"job_id", "client_id", "recruiter_id", "source_id"}),
}
SENT_STATES = ("sent", "accepted", "declined", "expired")
# Expected days a candidate waits in a stage before someone should act (drop-off risk).
STAGE_DAYS = {
    "applied": 3,
    "profile_complete": 3,
    "screened": 3,
    "shortlisted": 3,
    "aptitude_invited": 3,
    "aptitude_passed": 3,
    "round1_scheduled": 5,
    "round1_passed": 5,
    "round2_passed": 5,
    "client_approved": 5,
    "hr_interview": 5,
    "selected": 3,
    "offer_sent": 5,
    "offer_accepted": 21,
    "on_hold": 10,
    "under_integrity_review": 2,
}


@dataclass
class Filters:
    company_id: int
    date_from: date | None = None
    date_to: date | None = None
    job_id: int | None = None
    recruiter_id: int | None = None
    client_id: int | None = None
    source_id: int | None = None
    forced: dict = field(default_factory=dict)  # from permission scope (own / assigned)

    def ids(self) -> dict[str, int]:
        out = {
            k: getattr(self, k)
            for k in ("job_id", "recruiter_id", "client_id", "source_id")
            if getattr(self, k)
        }
        out.update(self.forced)
        return out


def _where(
    view: str,
    f: Filters,
    *,
    use_dates: bool = True,
    extra: str = "",
    extra_params: list | None = None,
) -> tuple[str, list]:
    date_col, cols = VIEW_COLUMNS[view]
    sql, params = ["company_id = %s"], [f.company_id]
    for col, value in f.ids().items():
        if col in cols:
            sql.append(f"{col} = %s")
            params.append(value)
        elif col in f.forced:
            sql.append("1 = 0")  # scope cannot be checked on this view: show nothing
    if use_dates and date_col:
        if f.date_from:
            sql.append(f"{date_col} >= %s")
            params.append(f.date_from)
        if f.date_to:
            sql.append(f"{date_col} <= %s")
            params.append(f.date_to)
    if extra:
        sql.append(extra)
        params += extra_params or []
    return " AND ".join(sql), params


def _rows(sql: str, params: list) -> list[dict]:
    with connections[DB].cursor() as cur:
        cur.execute(sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def _one(sql: str, params: list):
    with connections[DB].cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()[0]


def _n(x) -> float:
    return float(x or 0)


def _rate(part, whole) -> float | None:
    return round(100 * _n(part) / _n(whole), 2) if whole else None


def _sum(view: str, expr: str, f: Filters, **kw) -> float:
    where, params = _where(view, f, **kw)
    return _n(_one(f"SELECT COALESCE(SUM({expr}), 0) FROM {view} WHERE {where}", params))


# ------------------------------------------------------------------ KPIs


def summary(f: Filters, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    week_start = today - timedelta(days=6)

    def n_apps(d1, d2):
        return int(
            _sum(
                "vw_applications_daily",
                "applications",
                f,
                use_dates=False,
                extra="applied_date BETWEEN %s AND %s",
                extra_params=[d1, d2],
            )
        )

    funnel = funnel_reached(f)
    reached = {row["stage"]: row["applications"] for row in funnel}

    apt_where, apt_params = _where("vw_aptitude_stats", f)
    passed, failed, apt_attempts, apt_sum = _rows(
        "SELECT COALESCE(SUM(passed),0) p, COALESCE(SUM(failed),0) fl, "
        "COALESCE(SUM(scored),0) a, COALESCE(SUM(percent_sum),0) s "
        f"FROM vw_aptitude_stats WHERE {apt_where}",
        apt_params,
    )[0].values()

    offers = {
        state: int(_sum("vw_offer_stats", "offers", f, extra="status = %s", extra_params=[state]))
        for state in ("accepted", "declined", "expired")
    }
    offers["sent"] = int(
        _sum(
            "vw_offer_stats",
            "offers",
            f,
            extra="status IN ('sent','accepted','declined','expired')",
        )
    )
    tth = time_to_hire(f)
    cost = cost_per_hire(f, tth["hires"])
    return {
        "open_jobs": int(_one(*_count_sql("vw_jobs", f, "status = 'open'", use_dates=False))),
        "open_positions": int(
            _sum("vw_jobs", "openings", f, use_dates=False, extra="status = 'open'")
        ),
        "applications_today": n_apps(today, today),
        "applications_week": n_apps(week_start, today),
        "applications": int(_sum("vw_applications_daily", "applications", f)),
        "funnel": funnel,
        "shortlist_rate": _rate(reached.get("shortlisted", 0), reached.get("screened", 0)),
        "aptitude_pass_rate": _rate(passed, _n(passed) + _n(failed)),
        "average_scores": average_scores(f, apt_sum, apt_attempts),
        "interviews_today": int(
            _sum(
                "vw_interview_stats",
                "interviews",
                f,
                use_dates=False,
                extra="scheduled_date = %s AND status <> 'cancelled'",
                extra_params=[today],
            )
        ),
        "offers": offers,
        "joinings": tth["hires"],
        "time_to_hire_days": {"average": tth["average"], "median": tth["median"]},
        "cost_per_hire": cost,
        "integrity_flags_pending": int(_one(*_count_sql("vw_integrity_pending", f))),
        "top_sources": sources(f)[:5],
        "as_of": today.isoformat(),
    }


def _count_sql(view: str, f: Filters, extra: str = "", use_dates: bool = True):
    where, params = _where(view, f, extra=extra, use_dates=use_dates)
    return f"SELECT COUNT(*) FROM {view} WHERE {where}", params


def funnel_reached(f: Filters) -> list[dict]:
    where, params = _where("vw_funnel_reached", f)
    rows = _rows(
        f"SELECT stage, SUM(applications) n FROM vw_funnel_reached WHERE {where} " "GROUP BY stage",
        params,
    )
    by = {r["stage"]: int(r["n"]) for r in rows}
    return [{"stage": s, "applications": by.get(s, 0)} for s in MAIN_FLOW]


def average_scores(f: Filters, apt_sum=None, apt_attempts=None) -> dict:
    def avg(view, total, count, extra=""):
        where, params = _where(view, f, extra=extra)
        t, c = _rows(
            f"SELECT COALESCE(SUM({total}),0) t, COALESCE(SUM({count}),0) c "
            f"FROM {view} WHERE {where}",
            params,
        )[0].values()
        return round(_n(t) / _n(c), 2) if c else None

    if apt_sum is None:
        aptitude = avg("vw_aptitude_stats", "percent_sum", "scored")
    else:
        aptitude = round(_n(apt_sum) / _n(apt_attempts), 2) if apt_attempts else None
    return {
        "screening": avg("vw_screening_stats", "score_sum", "results"),
        "aptitude": aptitude,
        "round1": avg("vw_interview_stats", "score_sum", "scored", "round = 'round1'"),
        "round2": avg("vw_round2_stats", "percent_sum", "attempts"),
    }


def time_to_hire(f: Filters) -> dict:
    where, params = _where("vw_time_to_hire", f)
    days = [
        int(r["d"])
        for r in _rows(f"SELECT days_to_hire d FROM vw_time_to_hire WHERE {where}", params)
    ]
    return {
        "hires": len(days),
        "average": round(sum(days) / len(days), 1) if days else None,
        "median": float(statistics.median(days)) if days else None,
    }


def cost_per_hire(f: Filters, hires: int) -> dict:
    total = int(_sum("vw_hiring_costs", "amount", f))
    return {
        "total_cost": total,
        "hires": hires,
        "cost_per_hire": round(total / hires) if hires else None,
    }


def sources(f: Filters) -> list[dict]:
    where, params = _where("vw_source_quality", f)
    rows = _rows(
        "SELECT source_id, source_name, source_kind, SUM(applications) applications, "
        "SUM(shortlisted) shortlisted, SUM(hires) hires FROM vw_source_quality "
        f"WHERE {where} GROUP BY source_id, source_name, source_kind",
        params,
    )
    out = [
        {
            "source_id": r["source_id"],
            "source": r["source_name"],
            "kind": r["source_kind"],
            "applications": int(r["applications"]),
            "shortlisted": int(r["shortlisted"]),
            "hires": int(r["hires"]),
            "shortlist_rate": _rate(r["shortlisted"], r["applications"]),
        }
        for r in rows
    ]
    return sorted(out, key=lambda r: (-r["hires"], -r["shortlisted"], -r["applications"]))


def recruiters(f: Filters) -> list[dict]:
    where, params = _where("vw_recruiter_performance", f)
    rows = _rows(
        "SELECT recruiter_id, recruiter_name, SUM(applications) applications, "
        "SUM(shortlisted) shortlisted, SUM(hires) hires FROM vw_recruiter_performance "
        f"WHERE {where} GROUP BY recruiter_id, recruiter_name",
        params,
    )
    tth_where, tth_params = _where("vw_time_to_hire", f)
    tth = {
        r["recruiter_id"]: _n(r["a"])
        for r in _rows(
            f"SELECT recruiter_id, AVG(days_to_hire) a FROM vw_time_to_hire WHERE {tth_where} "
            "GROUP BY recruiter_id",
            tth_params,
        )
    }
    jw, jp = _where("vw_jobs", f, use_dates=False)
    jobs = {
        r["recruiter_id"]: int(r["n"])
        for r in _rows(
            f"SELECT recruiter_id, COUNT(*) n FROM vw_jobs WHERE {jw} GROUP BY recruiter_id", jp
        )
    }
    out = [
        {
            "recruiter_id": r["recruiter_id"],
            "recruiter": r["recruiter_name"],
            "jobs_owned": jobs.get(r["recruiter_id"], 0),
            "applications": int(r["applications"]),
            "shortlisted": int(r["shortlisted"]),
            "hires": int(r["hires"]),
            "shortlist_rate": _rate(r["shortlisted"], r["applications"]),
            "avg_time_to_hire_days": (
                round(tth[r["recruiter_id"]], 1) if r["recruiter_id"] in tth else None
            ),
        }
        for r in rows
    ]
    return sorted(out, key=lambda r: (-r["hires"], -r["applications"]))


# ------------------------------------------------------------------ forecast + drop-off risk


def forecast(f: Filters, today: date | None = None) -> dict:
    """Explainable time-to-fill: median past days-to-hire (≥ 3 hires, else none) added to each
    open job's publish date. Uses only vw_time_to_hire and vw_jobs."""
    today = today or timezone.localdate()
    past = time_to_hire(Filters(company_id=f.company_id, client_id=f.client_id, forced=f.forced))
    median = past["median"]
    where, params = _where("vw_jobs", f, use_dates=False, extra="status = 'open'")
    jobs = _rows(
        f"SELECT job_id, job_title, openings, published_date FROM vw_jobs "
        f"WHERE {where} ORDER BY published_date",
        params,
    )
    rows = []
    for j in jobs:
        if median is None or j["published_date"] is None:
            rows.append({**_job(j), "expected_fill_date": None, "days_left": None})
            continue
        expected = j["published_date"] + timedelta(days=round(median))
        rows.append(
            {
                **_job(j),
                "expected_fill_date": expected.isoformat(),
                "days_left": max(0, (expected - today).days),
                "overdue": expected < today,
            }
        )
    basis = (
        f"Median of {past['hires']} past hires: {median:g} days from application to "
        "joining, added to each job's publish date."
        if median is not None and past["hires"] >= 3
        else "Not enough past hires (need 3) to forecast."
    )
    if past["hires"] < 3:
        rows = [{**r, "expected_fill_date": None, "days_left": None} for r in rows]
    return {
        "median_days_to_hire": median,
        "based_on_hires": past["hires"],
        "basis": basis,
        "jobs": rows,
    }


def _job(j) -> dict:
    return {
        "job_id": j["job_id"],
        "job": j["job_title"],
        "openings": j["openings"],
        "published_date": j["published_date"].isoformat() if j["published_date"] else None,
    }


def drop_off_risk(f: Filters) -> dict:
    """Explainable rule: days in the current stage ÷ the expected days for that stage
    (STAGE_DAYS). ≥ 2 → high, ≥ 1 → medium. Only ids leave the view (no names)."""
    where, params = _where("vw_open_applications", f)
    rows = _rows(
        "SELECT application_id, job_id, status, days_in_status "
        f"FROM vw_open_applications WHERE {where}",
        params,
    )
    items = []
    for r in rows:
        expected = STAGE_DAYS.get(r["status"])
        if not expected:
            continue
        ratio = int(r["days_in_status"]) / expected
        if ratio >= 1:
            items.append(
                {
                    "application_id": r["application_id"],
                    "job_id": r["job_id"],
                    "status": r["status"],
                    "days_in_status": int(r["days_in_status"]),
                    "expected_days": expected,
                    "risk": "high" if ratio >= 2 else "medium",
                    "why": f"{int(r['days_in_status'])} days at {r['status'].replace('_', ' ')}; "
                    f"usually under {expected}.",
                }
            )
    items.sort(key=lambda i: -i["days_in_status"] / i["expected_days"])
    return {
        "rule": "days in the current stage ÷ expected days for that stage; " "≥ 2 high, ≥ 1 medium",
        "high": sum(i["risk"] == "high" for i in items),
        "medium": sum(i["risk"] == "medium" for i in items),
        "applications": items,
    }


def cost_per_job(f: Filters) -> list[dict]:
    """All-time spend and hires per job (vw_cost_per_hire; date filters do not apply)."""
    where, params = _where("vw_cost_per_hire", f, use_dates=False)
    rows = _rows(
        "SELECT job_id, job_title, total_cost, hires, cost_per_hire "
        f"FROM vw_cost_per_hire WHERE {where} ORDER BY job_title",
        params,
    )
    return [
        {
            "job_id": r["job_id"],
            "job": r["job_title"],
            "total_cost": int(r["total_cost"]),
            "hires": int(r["hires"]),
            "cost_per_hire": int(r["cost_per_hire"]) if r["cost_per_hire"] is not None else None,
        }
        for r in rows
    ]


def integrity(f: Filters) -> dict:
    where, params = _where("vw_integrity_pending", f)
    rows = _rows(
        "SELECT attempt_id, application_id, job_id, status, strikes, integrity_score, "
        f"submitted_at FROM vw_integrity_pending WHERE {where} "
        "ORDER BY submitted_at",
        params,
    )
    return {"pending": len(rows), "attempts": rows}
