"""OpenAPI description of CompanyJWTAuthentication so Swagger shows the Bearer 'Authorize' box."""

from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class CompanyJWTScheme(SimpleJWTScheme):
    target_class = "common.authentication.CompanyJWTAuthentication"
    name = "jwtAuth"
