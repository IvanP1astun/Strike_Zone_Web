"""Regression tests: pages that used to fail with an error."""
import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

pytestmark = pytest.mark.django_db
User = get_user_model()


def test_account_templates_do_not_use_a_missing_url():
    """These templates used {% url 'blog:index' %} (no such URL).

    Django admin ships templates with the same names and, being earlier in
    INSTALLED_APPS, currently wins, so the error was hidden; it would appear as
    soon as the project templates are used.
    """
    from pathlib import Path
    folder = Path(__file__).resolve().parents[1] / 'templates' / 'registration'
    for name in ('logged_out.html', 'password_change_done.html', 'password_reset_done.html'):
        source = (folder / name).read_text(encoding='utf-8')
        assert 'blog:' not in source, name
        assert "{% url 'home' %}" in source, name


@pytest.mark.parametrize('name', ['password_reset_done', 'password_change_done'])
def test_account_pages_render(client, name):
    user = User.objects.create_user('someone', 's@example.com', 'pass12345')
    client.force_login(user)
    assert client.get(reverse(name)).status_code == 200


def test_logout_page_renders(client):
    user = User.objects.create_user('leaver', 'l@example.com', 'pass12345')
    client.force_login(user)
    assert client.post(reverse('logout'), follow=True).status_code == 200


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
