"""Shared serializer helpers."""

from __future__ import annotations

from rest_framework import serializers


class CompanyPKField(serializers.PrimaryKeyRelatedField):
    """A foreign key that only accepts rows of the caller's company (rule 1).

    An id from another company answers "does not exist", the same as a wrong id."""

    def get_queryset(self):
        qs = super().get_queryset()
        request = self.context.get("request")
        company = getattr(request, "company", None)
        if company is None:
            return qs.none()
        return qs.filter(company_id=company.pk)
