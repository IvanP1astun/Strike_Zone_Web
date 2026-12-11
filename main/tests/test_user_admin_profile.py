import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from main.models import Profile

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(client):
    User.objects.create_superuser('boss', 'boss@example.com', 'pw-12345-xyz-long')
    client.login(username='boss', password='pw-12345-xyz-long')
    return client


def test_user_page_shows_profile_inline(admin_client):
    user = User.objects.create_user('player', 'p@example.com', 'pw-12345-xyz-long')
    Profile.objects.create(user=user, callsign='Falcon')
    html = admin_client.get(reverse('admin:auth_user_change', args=[user.pk])).content.decode()
    assert 'profile-0-callsign' in html
    assert 'Falcon' in html
    assert 'telegram_link_token' not in html


def test_user_without_profile_page_still_opens(admin_client):
    user = User.objects.create_user('noprofile', 'n@example.com', 'pw-12345-xyz-long')
    response = admin_client.get(reverse('admin:auth_user_change', args=[user.pk]))
    assert response.status_code == 200
    assert 'profile-0-callsign' in response.content.decode()


def test_user_list_shows_callsign_column(admin_client):
    user = User.objects.create_user('player2', 'p2@example.com', 'pw-12345-xyz-long')
    Profile.objects.create(user=user, callsign='Raven')
    html = admin_client.get(reverse('admin:auth_user_changelist')).content.decode()
    assert 'Raven' in html
