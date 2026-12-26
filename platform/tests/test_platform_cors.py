import unittest

from fastapi.middleware.cors import CORSMiddleware

from platform.server import config
from platform.server.main import app


class PlatformCorsTests(unittest.TestCase):
    def test_pages_copy_can_call_the_api(self):
        options = [
            middleware.kwargs
            for middleware in app.user_middleware
            if middleware.cls is CORSMiddleware
        ][0]
        self.assertIn(config.PAGES_SITE_URL, options["allow_origins"])

    def test_no_duplicate_origins(self):
        origins = [
            middleware.kwargs["allow_origins"]
            for middleware in app.user_middleware
            if middleware.cls is CORSMiddleware
        ][0]
        self.assertEqual(len(origins), len(set(origins)))
