"""PWA: manifest, service worker, offline page."""
import json

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_manifest(client):
    response = client.get(reverse('pwa_manifest'))
    assert response.status_code == 200
    assert response['Content-Type'].startswith('application/manifest+json')
    data = json.loads(response.content)
    assert data['display'] == 'standalone'
    assert data['start_url'] == '/'
    sizes = {icon['sizes'] for icon in data['icons']}
    assert {'192x192', '512x512'} <= sizes
    assert any(icon['purpose'] == 'maskable' for icon in data['icons'])
    assert all(icon['src'].startswith('/static/') for icon in data['icons'])


def test_manifest_follows_language(client):
    data = json.loads(client.get(reverse('pwa_manifest'), headers={'accept-language': 'ja'}).content)
    assert data['lang'] == 'ja'
    assert 'エアソフト' in data['description']


def test_service_worker_is_served_from_root(client):
    response = client.get('/sw.js')
    assert response.status_code == 200
    assert 'javascript' in response['Content-Type']
    assert response['Service-Worker-Allowed'] == '/'
    assert response['Cache-Control'] == 'no-cache'
    body = response.content.decode()
    assert "'/offline/'" in body and "addEventListener('fetch'" in body


def test_service_worker_never_caches_pages(client):
    """Pages may hold personal data: only /static/ responses are stored."""
    body = client.get('/sw.js').content.decode()
    assert body.count('cache.put') == 1
    assert "startsWith('/static/')" in body


def test_offline_page(client):
    response = client.get(reverse('offline'))
    assert response.status_code == 200
    assert 'Нет соединения' in response.content.decode()


def test_pwa_urls_are_read_only(client):
    for name in ('pwa_manifest', 'service_worker', 'offline'):
        assert client.post(reverse(name)).status_code == 405


def test_pages_link_the_manifest_and_register_the_worker(client):
    page = client.get(reverse('home')).content.decode()
    assert reverse('pwa_manifest') in page
    assert 'serviceWorker.register' in page
    assert 'apple-touch-icon' in page
    assert 'theme-color' in page


def test_icons_exist_with_the_declared_size():
    from django.contrib.staticfiles import finders
    from PIL import Image

    for name, size in (('icon-192.png', 192), ('icon-512.png', 512), ('icon-maskable-512.png', 512)):
        path = finders.find('main/pwa/' + name)
        assert path, name
        with Image.open(path) as image:
            assert image.size == (size, size)
