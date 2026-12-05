"""
Signing in returns the church's module switches and contact details, so the
dashboard hides switched-off modules and shows the real phone and address
straight after sign-in, without a second request.
"""
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from apps.authentication.models import User
from apps.churches.models import Church

SCHEMA = 'signinchurch'
LOGIN_URL = '/api/v1/auth/login/'
ADMIN_EMAIL = 'admin@signin.example.test'
ADMIN_PASSWORD = 'signin-test-pass-1'
MODULES = {'dues': False, 'giving': True}


class SigninChurchDetailsTests(TransactionTestCase):
    # See tests/test_tenant_binding.py: makes the flush use TRUNCATE ... CASCADE.
    available_apps = list(settings.INSTALLED_APPS)

    def setUp(self):
        cache.clear()
        connection.set_schema_to_public()
        self.church = Church.objects.create(
            schema_name=SCHEMA, subdomain=SCHEMA, name='Signin Church', email='office@signin.example.test',
            phone='030 212 3456', address='7 Ring Road', denomination='Pentecostal',
            features={'modules': MODULES}, bypass_subscription_check=True,
        )
        User.objects.create_user(email=ADMIN_EMAIL, password=ADMIN_PASSWORD, name='Pastor',
                                 church=self.church, role='admin')

    def tearDown(self):
        cache.clear()
        connection.set_schema_to_public()
        with connection.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA IF EXISTS "{SCHEMA}" CASCADE')

    def _church_details(self):
        client = APIClient()
        client.credentials(HTTP_X_TENANT_SUBDOMAIN=SCHEMA)
        credentials = {'email': ADMIN_EMAIL, 'password': ADMIN_PASSWORD}
        response = client.post(LOGIN_URL, credentials, format='json')
        self.assertEqual(response.status_code, 200)
        return response.json()['user']['church_details']

    def test_signin_returns_the_churchs_module_switches(self):
        self.assertEqual(self._church_details()['features'], {'modules': MODULES})

    def test_signin_returns_the_churchs_contact_details(self):
        details = self._church_details()

        self.assertEqual(
            (details['phone'], details['address'], details['denomination']),
            ('030 212 3456', '7 Ring Road', 'Pentecostal'),
        )

    def test_signin_still_returns_the_existing_fields(self):
        details = self._church_details()

        for field in ('id', 'name', 'subdomain', 'email', 'plan', 'subscription_status', 'trial_end_date'):
            with self.subTest(field=field):
                self.assertIn(field, details)
