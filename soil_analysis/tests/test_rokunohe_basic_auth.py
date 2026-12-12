import base64

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

from soil_analysis.middleware import RokunoheLandRegistryBasicAuthMiddleware


@override_settings(
    ROKUNOHE_BASIC_AUTH_USERNAME="test-user",
    ROKUNOHE_BASIC_AUTH_PASSWORD="test-password",
)
class RokunoheLandRegistryBasicAuthTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.downstream_calls = 0

        def get_response(request):
            self.downstream_calls += 1
            return HttpResponse("protected page")

        self.middleware = RokunoheLandRegistryBasicAuthMiddleware(get_response)

    def test_missing_or_invalid_credentials_return_challenge(self):
        """Scenario:
        - Given a protected path and missing, malformed, or incorrect Basic credentials.
        - When the middleware receives each request.
        - Then it returns 401 with a challenge without calling the view.
        """
        requests = [
            self.factory.get("/soil_analysis/rokunohe/land-registry"),
            self.factory.get(
                "/soil_analysis/rokunohe/land-registry",
                HTTP_AUTHORIZATION="Basic !!!",
            ),
            self.factory.get(
                "/soil_analysis/rokunohe/land-registry",
                HTTP_AUTHORIZATION=(
                    "Basic "
                    + base64.b64encode(b"incorrect:credentials").decode("ascii")
                ),
            ),
        ]

        for request in requests:
            with self.subTest(authorization=request.META.get("HTTP_AUTHORIZATION")):
                response = self.middleware(request)
                self.assertEqual(response.status_code, 401)
                self.assertIn("Basic", response["WWW-Authenticate"])
                self.assertEqual(response["Cache-Control"], "private, no-store")

        self.assertEqual(self.downstream_calls, 0)

    def test_valid_credentials_reach_view_and_disable_caching(self):
        """Scenario:
        - Given correct Basic credentials for the protected land registry path.
        - When the middleware receives the request.
        - Then it calls the view and marks the response private and non-cacheable.
        """
        credentials = base64.b64encode(b"test-user:test-password").decode("ascii")
        request = self.factory.get(
            "/soil_analysis/rokunohe/land-registry",
            HTTP_AUTHORIZATION=f"Basic {credentials}",
        )

        response = self.middleware(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"protected page")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(self.downstream_calls, 1)

    @override_settings(ROKUNOHE_BASIC_AUTH_USERNAME="", ROKUNOHE_BASIC_AUTH_PASSWORD="")
    def test_missing_configuration_fails_closed(self):
        """Scenario:
        - Given a protected path and empty Basic authentication configuration.
        - When the middleware receives the request.
        - Then it returns 503 without calling the view and keeps the response private.
        """
        request = self.factory.get("/soil_analysis/rokunohe/land-registry")

        response = self.middleware(request)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(self.downstream_calls, 0)

    def test_neighboring_paths_are_not_protected(self):
        """Scenario:
        - Given a path whose name starts with but is not inside the registry prefix.
        - When the middleware receives the request without credentials.
        - Then it passes the request through and does not add registry cache headers.
        """
        request = self.factory.get("/soil_analysis/rokunohe/land-registry-archive")

        response = self.middleware(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.downstream_calls, 1)
        self.assertNotIn("Cache-Control", response)
