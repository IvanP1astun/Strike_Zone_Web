"""Regression tests: pages that used to fail with an error."""
import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

pytestmark = pytest.mark.django_db
User = get_user_model()


def test_logged_out_page_renders(client):
    user = User.objects.create_user('leaver', 'l@example.com', 'pass12345')
    client.force_login(user)
    response = client.post(reverse('logout'), follow=True)
    assert response.status_code == 200


@pytest.mark.parametrize('name', ['password_reset_done', 'password_change_done'])
def test_account_pages_render_and_link_home(client, name):
    user = User.objects.create_user('someone', 's@example.com', 'pass12345')
    client.force_login(user)
    response = client.get(reverse(name))
    assert response.status_code == 200
    assert 'href="%s"' % reverse('home') in response.content.decode()


def test_logged_out_template_links_home(client):
    from django.template.loader import render_to_string
    html = render_to_string('registration/logged_out.html')
    assert 'href="%s"' % reverse('home') in html


@pytest.fixture
def admin_client(client):
    boss = User.objects.create_superuser('regboss', 'rb@example.com', 'pass12345')
    client.force_login(boss)
    return client


def test_profile_admin_pages_open(admin_client):
    user = User.objects.create_user('player', 'p@example.com', 'pass12345')
    from main.models import Profile
    profile, _ = Profile.objects.get_or_create(user=user)
    assert admin_client.get(reverse('admin:main_profile_changelist')).status_code == 200
    assert admin_client.get(reverse('admin:main_profile_add')).status_code == 200
    response = admin_client.get(reverse('admin:main_profile_change', args=[profile.pk]))
    assert response.status_code == 200
    assert 'notify_news' in response.content.decode()


def test_profile_can_be_saved_in_admin(admin_client):
    user = User.objects.create_user('player2', 'p2@example.com', 'pass12345')
    from main.models import Profile
    profile, _ = Profile.objects.get_or_create(user=user)
    url = reverse('admin:main_profile_change', args=[profile.pk])
    response = admin_client.post(url, {
        'user': user.pk, 'role': profile.role, 'callsign': 'Тень',
        'notify_email': 'on', 'notify_news': 'on', 'notification_language': 'en',
    })
    assert response.status_code == 302
    profile.refresh_from_db()
    assert (profile.callsign, profile.notify_news, profile.notification_language) == ('Тень', True, 'en')
