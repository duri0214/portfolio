import base64
import binascii
import secrets

from django.conf import settings
from django.http import HttpResponse


class RokunoheLandRegistryBasicAuthMiddleware:
    """Require Basic authentication for the Rokunohe land registry pages."""

    path_prefix = "/soil_analysis/rokunohe/land-registry"
    challenge = 'Basic realm="Rokunohe Land Registry", charset="UTF-8"'

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not self._is_protected_path(request.path_info):
            return self.get_response(request)

        username = settings.ROKUNOHE_BASIC_AUTH_USERNAME
        password = settings.ROKUNOHE_BASIC_AUTH_PASSWORD
        if not username or not password:
            response = HttpResponse(
                "Rokunohe land registry authentication is not configured.",
                status=503,
            )
        elif self._has_valid_credentials(request, username, password):
            response = self.get_response(request)
        else:
            response = HttpResponse("Basic authentication required.", status=401)
            response["WWW-Authenticate"] = self.challenge

        response["Cache-Control"] = "private, no-store"
        return response

    @classmethod
    def _is_protected_path(cls, path):
        return path == cls.path_prefix or path.startswith(f"{cls.path_prefix}/")

    @staticmethod
    def _has_valid_credentials(request, expected_username, expected_password):
        authorization = request.META.get("HTTP_AUTHORIZATION", "")
        scheme, separator, encoded_credentials = authorization.partition(" ")
        if (
            not separator
            or scheme.lower() != "basic"
            or not encoded_credentials
            or encoded_credentials != encoded_credentials.strip()
        ):
            return False

        try:
            raw_credentials = base64.b64decode(
                encoded_credentials.encode("ascii"), validate=True
            ).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, UnicodeEncodeError, ValueError):
            return False

        username, separator, password = raw_credentials.partition(":")
        if not separator:
            return False

        username_matches = secrets.compare_digest(
            username.encode("utf-8"), expected_username.encode("utf-8")
        )
        password_matches = secrets.compare_digest(
            password.encode("utf-8"), expected_password.encode("utf-8")
        )
        return username_matches and password_matches
