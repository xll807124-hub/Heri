from unittest.mock import patch
from unittest import TestCase

from rest_framework.test import APIClient
from django.conf import settings
from config.security import BoundedPageNumberPagination


class HealthTests(TestCase):
    def test_api_query_limits(self):
        client = APIClient()
        self.assertEqual(client.get('/api/v1/health/live/?a=' + 'x' * 2046).status_code, 200)
        self.assertEqual(client.get('/api/v1/health/live/?' + 'a=' + 'x' * 2048).status_code, 414)
        self.assertEqual(client.get('/api/v1/health/live/?' + '&'.join('a=1' for _ in range(51))).status_code, 400)
        self.assertEqual(client.get('/api/v1/health/live/?' + '&'.join('a=1' for _ in range(50))).status_code, 200)

    @patch('config.security.settings.API_MAX_QUERY_BYTES', 8)
    @patch('config.security.settings.API_MAX_QUERY_PARAMS', 2)
    def test_configured_limits_are_enforced_before_view(self):
        client = APIClient()
        self.assertEqual(client.get('/api/v1/health/live/?a=123456').status_code, 200)
        self.assertEqual(client.get('/api/v1/health/live/?a=1234567').status_code, 414)
        with patch('config.security.settings.API_MAX_QUERY_BYTES', 20):
            self.assertEqual(client.get('/api/v1/health/live/?a=&b=&c=').status_code, 400)

    def test_pagination_has_hard_maximum(self):
        pagination = BoundedPageNumberPagination()
        self.assertEqual(pagination.max_page_size, 100)
        self.assertEqual(settings.REST_FRAMEWORK['PAGE_SIZE'], 20)

    def test_live_does_not_depend_on_database(self):
        response = APIClient().get("/api/v1/health/live/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    @patch("config.views.redis.Redis.from_url")
    @patch("config.views.connection.cursor")
    def test_ready_checks_both_dependencies(self, cursor, from_url):
        response = APIClient().get("/api/v1/health/ready/")
        self.assertEqual(response.status_code, 200)
        cursor.return_value.__enter__.return_value.execute.assert_called_once_with("SELECT 1")
        from_url.return_value.ping.assert_called_once_with()

    @patch("config.views.connection.cursor", side_effect=ConnectionError)
    def test_ready_returns_503_when_dependency_fails(self, _cursor):
        response = APIClient().get("/api/v1/health/ready/")
        self.assertEqual(response.status_code, 503)
