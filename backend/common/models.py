"""Base models. Every CRM table except `companies` inherits CompanyScopedModel (rule 1)."""

from __future__ import annotations

from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class CompanyScopedQuerySet(models.QuerySet):
    def for_company(self, company) -> CompanyScopedQuerySet:
        company_id = getattr(company, "pk", company)
        if company_id is None:
            return self.none()
        return self.filter(company_id=company_id)


class CompanyScopedManager(models.Manager.from_queryset(CompanyScopedQuerySet)):
    pass


class CompanyScopedModel(TimeStampedModel):
    """Has company_id. Always read through `.for_company(...)` or BaseCompanyViewSet."""

    company = models.ForeignKey(
        "platform.Company", on_delete=models.PROTECT, related_name="+", db_index=True
    )

    objects = CompanyScopedManager()

    class Meta:
        abstract = True
