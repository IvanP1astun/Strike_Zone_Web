from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

from main.models import AirsoftGame, Gun, News, Profile

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def owner():
    return User.objects.create_superuser('owner', 'o@example.com', 'pw-12345-xyz-long')


def test_requires_confirmation(owner):
    with pytest.raises(CommandError):
        call_command('seed_demo')
    assert AirsoftGame.objects.count() == 0


def test_requires_a_user():
    with pytest.raises(CommandError):
        call_command('seed_demo', '--yes')


def test_seeds_games_news_and_catalog(owner):
    call_command('seed_demo', '--yes')
    assert AirsoftGame.objects.filter(status='upcoming').count() == 3
    finished = AirsoftGame.objects.get(name='Открытие сезона')
    assert finished.status == 'finished'
    assert finished.report
    assert News.objects.count() == 3
    assert Gun.objects.count() == 4
    assert all(game.has_coordinates for game in AirsoftGame.objects.all())


def test_repeat_does_not_duplicate(owner):
    call_command('seed_demo', '--yes')
    call_command('seed_demo', '--yes')
    assert AirsoftGame.objects.count() == 4
    assert News.objects.count() == 3


def test_demo_news_do_not_notify_subscribers(owner, mailoutbox, django_capture_on_commit_callbacks):
    subscriber = User.objects.create_user('fan', 'fan@example.com', 'pw-12345-xyz-long')
    Profile.objects.create(user=subscriber, notify_news=True, notify_email=True)
    mailoutbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        call_command('seed_demo', '--yes')
    assert [m for m in mailoutbox if 'fan@example.com' in m.to] == []


def test_clear_removes_only_demo_items(owner):
    own = AirsoftGame.objects.create(name='Моя игра', date=date(2030, 1, 1))
    call_command('seed_demo', '--yes')
    call_command('seed_demo', '--yes', '--clear')
    assert list(AirsoftGame.objects.all()) == [own]
    assert News.objects.count() == 0
    assert Gun.objects.count() == 0
