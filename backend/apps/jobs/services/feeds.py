"""Job feed for portals (Naukri, LinkedIn, Indeed…): published jobs as XML or JSON.

Only public fields (same as the career page). Apply links carry `?source=<code>` so the
application is counted for the portal that sent it.
"""

from __future__ import annotations

from urllib.parse import quote
from xml.etree import ElementTree as ET

from django.conf import settings

from apps.jobs.models import Job, JobFeed
from common.statuses import JobStatus


def published_jobs(company):
    return (
        Job.objects.filter(company=company, status=JobStatus.OPEN, published_at__isnull=False)
        .select_related("company")
        .order_by("-published_at", "-id")
    )


def job_urls(job: Job, source_code: str = "") -> dict[str, str]:
    base = f"{settings.CAREER_SITE_URL}/careers/{job.company.slug}/jobs/{quote(job.slug)}"
    suffix = f"?source={quote(source_code)}" if source_code else ""
    return {"url": base + suffix, "apply_url": f"{base}/apply{suffix}"}


def feed_item(job: Job, source_code: str = "") -> dict:
    return {
        "reference": f"JOB-{job.pk}",
        "title": job.title,
        "company": job.company.name,
        "description": job.description,
        "skills": [s["name"] for s in job.skills if isinstance(s, dict) and s.get("name")],
        "min_experience_months": job.min_exp_months,
        "max_experience_months": job.max_exp_months,
        "qualification": job.qualification,
        "location": job.location,
        "work_mode": job.work_mode,
        "openings": job.openings,
        "published_at": job.published_at.isoformat(),
        **job_urls(job, source_code),
    }


def feed_source_code(feed: JobFeed | None) -> str:
    return feed.source.code if feed and feed.source_id else "career-page"


def build_json(company, feed: JobFeed | None = None) -> dict:
    code = feed_source_code(feed)
    return {
        "company": company.name,
        "jobs": [feed_item(j, code) for j in published_jobs(company)],
    }


def build_xml(company, feed: JobFeed | None = None) -> bytes:
    code = feed_source_code(feed)
    root = ET.Element("source")
    ET.SubElement(root, "publisher").text = company.name
    for job in published_jobs(company):
        item = feed_item(job, code)
        el = ET.SubElement(root, "job")
        for key, value in item.items():
            if key == "skills":
                skills = ET.SubElement(el, "skills")
                for name in value:
                    ET.SubElement(skills, "skill").text = name
            else:
                ET.SubElement(el, key).text = "" if value is None else str(value)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
