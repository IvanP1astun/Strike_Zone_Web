"""Security-related settings are read from the environment (checked in a subprocess)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parents[2]
KEYS = [
    'USE_HTTPS', 'SECURE_SSL_REDIRECT', 'SECURE_PROXY_SSL_HEADER', 'SECURE_REDIRECT_EXEMPT',
    'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE', 'SECURE_HSTS_SECONDS',
    'SECURE_HSTS_INCLUDE_SUBDOMAINS', 'SECURE_HSTS_PRELOAD', 'CSRF_TRUSTED_ORIGINS',
    'SECURE_CONTENT_TYPE_NOSNIFF', 'X_FRAME_OPTIONS', 'SESSION_COOKIE_HTTPONLY',
]
SCRIPT = (
    'import json, sys; sys.path.insert(0, %r); '
    'from strikezoneweb import settings as s; '
    'print(json.dumps({k: getattr(s, k, None) for k in %r}))'
) % (str(BASE_DIR), KEYS)


def load_settings(**env):
    clean = {k: v for k, v in os.environ.items() if k not in KEYS and k != 'DEBUG'}
    clean.update({'SECRET_KEY': 'x' * 60, 'DB_ENGINE': 'sqlite'})
    clean.update(env)
    result = subprocess.run(
        [sys.executable, '-c', SCRIPT], env=clean, capture_output=True, text=True, cwd=str(BASE_DIR),
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_plain_http_setup_is_not_changed():
    data = load_settings()
    assert data['USE_HTTPS'] is False
    assert not data['SECURE_SSL_REDIRECT']
    assert not data['SESSION_COOKIE_SECURE']
    assert not data['SECURE_HSTS_SECONDS']


def test_always_on_protections():
    data = load_settings()
    assert data['SECURE_CONTENT_TYPE_NOSNIFF'] is True
    assert data['X_FRAME_OPTIONS'] == 'DENY'
    assert data['SESSION_COOKIE_HTTPONLY'] is True


def test_https_mode():
    data = load_settings(USE_HTTPS='True')
    assert data['SECURE_SSL_REDIRECT'] is True
    assert data['SESSION_COOKIE_SECURE'] is True
    assert data['CSRF_COOKIE_SECURE'] is True
    assert data['SECURE_PROXY_SSL_HEADER'] == ['HTTP_X_FORWARDED_PROTO', 'https']
    assert data['SECURE_HSTS_SECONDS'] == 3600  # cautious default
    assert data['SECURE_HSTS_INCLUDE_SUBDOMAINS'] is False


def test_health_check_is_exempt_from_https_redirect():
    import re
    data = load_settings(USE_HTTPS='True')
    assert any(re.match(pattern, 'health/') for pattern in data['SECURE_REDIRECT_EXEMPT'])


def test_https_options_from_environment():
    data = load_settings(
        USE_HTTPS='yes', SECURE_SSL_REDIRECT='False', SECURE_HSTS_SECONDS='31536000',
        SECURE_HSTS_INCLUDE_SUBDOMAINS='True', SECURE_HSTS_PRELOAD='1',
    )
    assert data['SECURE_SSL_REDIRECT'] is False
    assert data['SECURE_HSTS_SECONDS'] == 31536000
    assert data['SECURE_HSTS_INCLUDE_SUBDOMAINS'] is True
    assert data['SECURE_HSTS_PRELOAD'] is True


@pytest.mark.parametrize('raw, expected', [
    ('', []),
    ('https://a.example.com', ['https://a.example.com']),
    (' https://a.example.com , https://b.example.com ,', ['https://a.example.com', 'https://b.example.com']),
])
def test_csrf_trusted_origins(raw, expected):
    assert load_settings(CSRF_TRUSTED_ORIGINS=raw)['CSRF_TRUSTED_ORIGINS'] == expected


def test_health_endpoint_not_redirected_in_https_mode(client, settings):
    """With the redirect on, the plain-HTTP Docker health check must still get 200."""
    settings.SECURE_SSL_REDIRECT = True
    settings.SECURE_REDIRECT_EXEMPT = [r'^health/$']
    settings.SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    assert client.get('/health/').status_code in (200, 503)
    assert client.get('/').status_code == 301
