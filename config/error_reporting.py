"""
Error reporting to Sentry.

Off unless SENTRY_DSN is set. When on, it sends no personal data: no user
emails or IP addresses, no cookies, and no request bodies (AGENTS.md §8).
"""
import os

import sentry_sdk

# A small share of requests is timed, to spot slow endpoints without using up the free quota.
TRACES_SAMPLE_RATE = 0.05


def init_error_reporting(environ=os.environ):
    """Start Sentry if a DSN is configured. Returns True when it was started."""
    dsn = environ.get('SENTRY_DSN', '').strip()
    if not dsn:
        return False
    sentry_sdk.init(
        dsn=dsn,
        environment=environ.get('SENTRY_ENVIRONMENT', 'production'),
        release=environ.get('RENDER_GIT_COMMIT') or None,
        send_default_pii=False,
        max_request_body_size='never',
        traces_sample_rate=TRACES_SAMPLE_RATE,
    )
    return True
