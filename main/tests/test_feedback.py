"""Game report, comments and rating."""
from datetime import timedelta
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from main.models import AirsoftGame, GameComment, GameRating, GameRegistration

pytestmark = pytest.mark.django_db
User = get_user_model()
_numbers = count(1)


def make_user():
    number = next(_numbers)
    return User.objects.create_user('fb%d' % number, 'fb%d@example.com' % number, 'pass12345')


def make_game(days=-1):
    return AirsoftGame.objects.create(
        name='Отзывы %d' % next(_numbers),
        date=timezone.localdate() + timedelta(days=days), max_players=30,
    )


def register(game, user, attended=None):
    number = next(_numbers)
    return GameRegistration.objects.create(
        game=game, user=user, first_name='Имя%d' % number, last_name='Фам%d' % number,
        phone_number='+7911%07d' % number, participation_status='yes', attended=attended,
    )


@pytest.fixture
def organizer(db):
    return User.objects.create_superuser('fboss', 'fboss@example.com', 'pass12345')


@pytest.fixture
def game(db):
    return make_game()


# ---------------------------------------------------------------- report

def test_organizer_saves_and_clears_report(client, organizer, game):
    client.force_login(organizer)
    url = reverse('game_report', args=[game.id])
    client.post(url, {'report': '  Отличная игра  '})
    game.refresh_from_db()
    assert game.report == 'Отличная игра'
    assert game.report_updated_at is not None
    assert 'Отличная игра' in client.get(reverse('game_detail', args=[game.id])).content.decode()

    client.post(url, {'report': ''})
    game.refresh_from_db()
    assert game.report == ''
    assert game.report_updated_at is None


def test_report_is_for_organizers_and_post_only(client, organizer, game):
    url = reverse('game_report', args=[game.id])
    assert client.post(url, {'report': 'x'}).status_code == 302  # to login
    client.force_login(make_user())
    assert client.post(url, {'report': 'x'}).status_code == 403
    client.force_login(organizer)
    assert client.get(url).status_code == 405
    game.refresh_from_db()
    assert game.report == ''


def test_report_form_only_for_organizers(client, organizer, game):
    url = reverse('game_report', args=[game.id])
    page = client.get(reverse('game_detail', args=[game.id])).content.decode()
    assert url not in page
    client.force_login(organizer)
    assert url in client.get(reverse('game_detail', args=[game.id])).content.decode()


# -------------------------------------------------------------- comments

def test_comment_requires_login(client, game):
    response = client.post(reverse('game_comment_add', args=[game.id]), {'text': 'привет'})
    assert response.status_code == 302
    assert not GameComment.objects.exists()


def test_add_comment_and_see_it(client, game):
    user = make_user()
    client.force_login(user)
    client.post(reverse('game_comment_add', args=[game.id]), {'text': '  Было круто  '})
    comment = GameComment.objects.get()
    assert (comment.user, comment.text) == (user, 'Было круто')
    client.logout()
    assert 'Было круто' in client.get(reverse('game_detail', args=[game.id])).content.decode()


@pytest.mark.parametrize('text', ['', '   ', 'я' * 2001])
def test_bad_comment_is_refused(client, game, text):
    client.force_login(make_user())
    client.post(reverse('game_comment_add', args=[game.id]), {'text': text})
    assert not GameComment.objects.exists()


def test_comment_is_escaped(client, game):
    user = make_user()
    GameComment.objects.create(game=game, user=user, text='<script>alert(1)</script>')
    page = client.get(reverse('game_detail', args=[game.id])).content.decode()
    assert '<script>alert(1)</script>' not in page


def test_delete_comment_rules(client, organizer, game):
    author, stranger = make_user(), make_user()
    comment = GameComment.objects.create(game=game, user=author, text='x')
    url = reverse('game_comment_delete', args=[comment.id])

    client.force_login(stranger)
    assert client.post(url).status_code == 403
    assert GameComment.objects.exists()

    client.force_login(author)
    assert client.get(url).status_code == 405
    client.post(url)
    assert not GameComment.objects.exists()

    comment = GameComment.objects.create(game=game, user=author, text='y')
    client.force_login(organizer)
    client.post(reverse('game_comment_delete', args=[comment.id]))
    assert not GameComment.objects.exists()


# ---------------------------------------------------------------- rating

def test_only_attended_players_rate(client, game):
    came, absent, nobody = make_user(), make_user(), make_user()
    register(game, came, attended=True)
    register(game, absent, attended=False)
    url = reverse('game_rate', args=[game.id])
    for user in (absent, nobody):
        client.force_login(user)
        client.post(url, {'value': '5'})
    assert not GameRating.objects.exists()
    client.force_login(came)
    client.post(url, {'value': '5'})
    assert GameRating.objects.get().value == 5


def test_rating_is_updated_not_duplicated(client, game):
    user = make_user()
    register(game, user, attended=True)
    client.force_login(user)
    url = reverse('game_rate', args=[game.id])
    client.post(url, {'value': '3'})
    client.post(url, {'value': '4'})
    assert GameRating.objects.get().value == 4


@pytest.mark.parametrize('value', ['0', '6', '-1', 'abc', ''])
def test_invalid_rating_is_refused(client, game, value):
    user = make_user()
    register(game, user, attended=True)
    client.force_login(user)
    client.post(reverse('game_rate', args=[game.id]), {'value': value})
    assert not GameRating.objects.exists()


def test_cannot_rate_a_future_game(client):
    game = make_game(days=3)
    user = make_user()
    register(game, user, attended=True)
    client.force_login(user)
    client.post(reverse('game_rate', args=[game.id]), {'value': '5'})
    assert not GameRating.objects.exists()


def test_average_rating_is_shown(client, game):
    for value in (5, 4, 4):
        GameRating.objects.create(game=game, user=make_user(), value=value)
    response = client.get(reverse('game_detail', args=[game.id]))
    assert response.context['rating_summary'] == {'average': 4.3, 'count': 3}


def test_rating_form_visibility(client, game):
    user = make_user()
    register(game, user, attended=True)
    url = reverse('game_rate', args=[game.id])
    assert url not in client.get(reverse('game_detail', args=[game.id])).content.decode()
    client.force_login(user)
    assert url in client.get(reverse('game_detail', args=[game.id])).content.decode()


def test_feedback_block_is_translated(client, game):
    page = client.get(reverse('game_detail', args=[game.id]), headers={'accept-language': 'ja'})
    assert 'コメント' in page.content.decode()
