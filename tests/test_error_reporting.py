"""
Sentry starts only when a DSN is configured, and never sends personal data
or request bodies.
"""
from unittest import mock

from django.test import SimpleTestCase

from config.error_reporting import init_error_reporting

SENTRY_INIT = 'config.error_reporting.sentry_sdk.init'
DSN = 'https://public-key@o0.ingest.sentry.io/0'


class ErrorReportingTests(SimpleTestCase):
    def test_does_not_start_without_a_dsn(self):
        for environ in ({}, {'SENTRY_DSN': ''}, {'SENTRY_DSN': '   '}):
            with self.subTest(environ=environ), mock.patch(SENTRY_INIT) as init:
                self.assertFalse(init_error_reporting(environ))
                init.assert_not_called()

    def test_starts_with_a_dsn_and_sends_no_personal_data_or_bodies(self):
        with mock.patch(SENTRY_INIT) as init:
            started = init_error_reporting({'SENTRY_DSN': DSN, 'RENDER_GIT_COMMIT': 'abc123'})

        self.assertTrue(started)
        options = init.call_args.kwargs
        self.assertEqual(options['dsn'], DSN)
        self.assertIs(options['send_default_pii'], False)
        self.assertEqual(options['max_request_body_size'], 'never')
        self.assertEqual((options['environment'], options['release']), ('production', 'abc123'))
