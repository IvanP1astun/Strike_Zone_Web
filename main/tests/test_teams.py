"""Teams (sides) on a game."""
from datetime import timedelta
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from main.models import AirsoftGame, GameRegistration, GameTeam

pytestmark = pytest.mark.django_db
User = get_user_model()
_numbers = count(1)


def make_user():
    number = next(_numbers)
    return User.objects.create_user(
        'player%d' % number, 'p%d@example.com' % number, 'pass12345'
    )


def make_game(**extra):
    extra.setdefault('max_players', 30)
    return AirsoftGame.objects.create(
        name='Игра %d' % next(_numbers),
        date=timezone.localdate() + timedelta(days=5), **extra,
    )


def register(game, user=None, status='yes', **extra):
    number = next(_numbers)
    return GameRegistration.objects.create(
        game=game, user=user, first_name='Имя%d' % number, last_name='Фамилия%d' % number,
        phone_number='+7900%07d' % number, participation_status=status, **extra,
    )


@pytest.fixture
def organizer(db):
    return User.objects.create_superuser('boss', 'boss@example.com', 'pass12345')


@pytest.fixture
def game(db):
    return make_game()


def post(client, game, **data):
    return client.post(reverse('game_teams', args=[game.id]), data)


# ---------------------------------------------------------------------- model

def test_team_names_are_unique_per_game(game):
    GameTeam.objects.create(game=game, name='Красные')
    GameTeam.objects.create(game=make_game(), name='Красные')  # another game: fine
    with pytest.raises(IntegrityError), transaction.atomic():
        GameTeam.objects.create(game=game, name='Красные')


def test_only_confirmed_players_keep_a_team(game):
    team = GameTeam.objects.create(game=game, name='Красные')
    registration = register(game, team=team)
    registration.refresh_from_db()
    assert registration.team == team

    registration.participation_status = 'no'
    registration.save()
    registration.refresh_from_db()
    assert registration.team is None


def test_waiting_list_player_has_no_team():
    game = make_game(max_players=1)
    team = GameTeam.objects.create(game=game, name='Красные')
    register(game)
    waiting = register(game, team=team)
    waiting.refresh_from_db()
    assert waiting.is_waitlisted
    assert waiting.team is None


def test_deleting_a_team_keeps_its_players(game):
    team = GameTeam.objects.create(game=game, name='Красные')
    registration = register(game, team=team)
    team.delete()
    registration.refresh_from_db()
    assert registration.team is None


def test_deleting_the_game_deletes_teams(game):
    GameTeam.objects.create(game=game, name='Красные')
    game.delete()
    assert GameTeam.objects.count() == 0


def test_unknown_color_falls_back_to_red(game):
    assert GameTeam(game=game, name='X', color='pink').css_color == GameTeam.COLOR_HEX['red']


# ---------------------------------------------------------------- permissions

def test_teams_page_is_for_organizers(client, game):
    url = reverse('game_teams', args=[game.id])
    assert client.get(url).status_code == 302
    client.force_login(make_user())
    assert client.get(url).status_code == 403
    assert client.post(url, {'action': 'create_defaults'}).status_code == 403
    assert not GameTeam.objects.exists()


def test_organizer_opens_the_page(client, organizer, game):
    register(game)
    client.force_login(organizer)
    response = client.get(reverse('game_teams', args=[game.id]))
    assert response.status_code == 200
    assert len(response.context['participants']) == 1


# ------------------------------------------------------------------- creating

def test_create_default_teams_once(client, organizer, game):
    client.force_login(organizer)
    post(client, game, action='create_defaults')
    post(client, game, action='create_defaults')
    assert list(game.teams.values_list('name', 'color')) == [('Красные', 'red'), ('Синие', 'blue')]


def test_add_team(client, organizer, game):
    client.force_login(organizer)
    post(client, game, action='add_team', name='  Зелёные  ', color='green')
    team = game.teams.get()
    assert (team.name, team.color) == ('Зелёные', 'green')


@pytest.mark.parametrize('data', [
    {'name': '', 'color': 'red'},
    {'name': '   ', 'color': 'red'},
    {'name': 'Команда', 'color': 'rainbow'},
    {'name': 'Команда'},
])
def test_invalid_new_team_is_refused(client, organizer, game, data):
    client.force_login(organizer)
    post(client, game, action='add_team', **data)
    assert not game.teams.exists()


def test_duplicate_team_name_is_refused_case_insensitively(client, organizer, game):
    client.force_login(organizer)
    post(client, game, action='add_team', name='Орлы', color='red')
    post(client, game, action='add_team', name='ОРЛЫ', color='blue')
    assert game.teams.count() == 1


def test_long_team_name_is_cut(client, organizer, game):
    client.force_login(organizer)
    post(client, game, action='add_team', name='Я' * 80, color='red')
    assert len(game.teams.get().name) == 50


def test_delete_team_only_of_this_game(client, organizer, game):
    mine = GameTeam.objects.create(game=game, name='Моя')
    foreign = GameTeam.objects.create(game=make_game(), name='Чужая')
    client.force_login(organizer)
    post(client, game, action='delete_team', team_id=foreign.id)
    assert GameTeam.objects.filter(pk=foreign.pk).exists()
    post(client, game, action='delete_team', team_id='abc')
    post(client, game, action='delete_team', team_id=mine.id)
    assert not GameTeam.objects.filter(pk=mine.pk).exists()


# ------------------------------------------------------------------- assigning

def test_assign_players_manually(client, organizer, game):
    red = GameTeam.objects.create(game=game, name='Красные')
    blue = GameTeam.objects.create(game=game, name='Синие')
    first, second, third = register(game), register(game), register(game, team=red)
    client.force_login(organizer)
    post(client, game, action='assign', **{
        'team_%d' % first.id: str(red.id),
        'team_%d' % second.id: str(blue.id),
        'team_%d' % third.id: '',
    })
    for registration in (first, second, third):
        registration.refresh_from_db()
    assert (first.team, second.team, third.team) == (red, blue, None)


def test_assign_ignores_foreign_teams_and_bad_values(client, organizer, game):
    foreign = GameTeam.objects.create(game=make_game(), name='Чужая')
    red = GameTeam.objects.create(game=game, name='Красные')
    registration = register(game, team=red)
    client.force_login(organizer)
    post(client, game, action='assign', **{'team_%d' % registration.id: str(foreign.id)})
    post(client, game, action='assign', **{'team_%d' % registration.id: 'oops'})
    post(client, game, action='assign')
    registration.refresh_from_db()
    assert registration.team == red


def test_assign_never_touches_players_without_a_place(client, organizer):
    game = make_game(max_players=1)
    red = GameTeam.objects.create(game=game, name='Красные')
    register(game)
    waiting = register(game)
    client.force_login(organizer)
    post(client, game, action='assign', **{'team_%d' % waiting.id: str(red.id)})
    waiting.refresh_from_db()
    assert waiting.team is None


def test_shuffle_balances_the_teams(client, organizer, game):
    for name in ('Красные', 'Синие'):
        GameTeam.objects.create(game=game, name=name)
    for _ in range(7):
        register(game)
    register(game, status='no')
    client.force_login(organizer)
    post(client, game, action='shuffle')
    sizes = sorted(team.members.count() for team in game.teams.all())
    assert sizes == [3, 4]
    assert GameRegistration.objects.filter(game=game, team__isnull=False).count() == 7


def test_shuffle_with_three_teams(client, organizer, game):
    for name in ('А', 'Б', 'В'):
        GameTeam.objects.create(game=game, name=name)
    for _ in range(10):
        register(game)
    client.force_login(organizer)
    post(client, game, action='shuffle')
    sizes = sorted(team.members.count() for team in game.teams.all())
    assert max(sizes) - min(sizes) <= 1
    assert sum(sizes) == 10


def test_shuffle_without_teams_does_nothing(client, organizer, game):
    register(game)
    client.force_login(organizer)
    assert post(client, game, action='shuffle').status_code == 302
    assert not GameRegistration.objects.filter(team__isnull=False).exists()


def test_clear(client, organizer, game):
    red = GameTeam.objects.create(game=game, name='Красные')
    register(game, team=red)
    register(game, team=red)
    client.force_login(organizer)
    post(client, game, action='clear')
    assert not GameRegistration.objects.filter(team__isnull=False).exists()
    assert game.teams.count() == 1


def test_unknown_action_is_harmless(client, organizer, game):
    client.force_login(organizer)
    assert post(client, game, action='explode').status_code == 302


# ------------------------------------------------------------------ publishing

def test_teams_are_hidden_until_published(client, game):
    red = GameTeam.objects.create(game=game, name='Красные орлы')
    register(game, team=red, callsign='Тень')
    page = client.get(reverse('game_detail', args=[game.id])).content.decode()
    assert 'Красные орлы' not in page


def test_published_teams_are_shown_to_everybody(client, game):
    red = GameTeam.objects.create(game=game, name='Красные орлы')
    GameTeam.objects.create(game=game, name='Пустая команда')
    register(game, team=red, callsign='Тень')
    AirsoftGame.objects.filter(pk=game.pk).update(teams_published=True)
    page = client.get(reverse('game_detail', args=[game.id]))
    content = page.content.decode()
    assert 'Красные орлы' in content
    assert 'Тень' in content
    assert 'Пустая команда' not in content  # a team without players is not shown
    assert [t.name for t in page.context['teams']] == ['Красные орлы']


def test_player_sees_his_own_team(client, game):
    user = make_user()
    red = GameTeam.objects.create(game=game, name='Красные орлы')
    register(game, user=user, team=red)
    client.force_login(user)
    url = reverse('game_detail', args=[game.id])
    assert 'Ваша команда' not in client.get(url).content.decode()
    AirsoftGame.objects.filter(pk=game.pk).update(teams_published=True)
    assert 'Ваша команда: Красные орлы' in client.get(url).content.decode()


def test_publish_notifies_players_with_a_team(client, organizer, game, django_capture_on_commit_callbacks):
    red = GameTeam.objects.create(game=game, name='Красные')
    in_team, without_team = make_user(), make_user()
    register(game, user=in_team, team=red)
    register(game, user=without_team)
    register(game, user=None, team=red)  # anonymous: nobody to notify
    client.force_login(organizer)

    with django_capture_on_commit_callbacks(execute=True):
        post(client, game, action='publish')

    game.refresh_from_db()
    assert game.teams_published is True
    assert [m.to for m in mail.outbox] == [[in_team.email]]
    assert 'Красные' in mail.outbox[0].body


def test_publishing_twice_does_not_notify_twice(client, organizer, game, django_capture_on_commit_callbacks):
    red = GameTeam.objects.create(game=game, name='Красные')
    register(game, user=make_user(), team=red)
    client.force_login(organizer)
    with django_capture_on_commit_callbacks(execute=True):
        post(client, game, action='publish')
        post(client, game, action='publish')
    assert len(mail.outbox) == 1


def test_unpublish(client, organizer, game):
    AirsoftGame.objects.filter(pk=game.pk).update(teams_published=True)
    client.force_login(organizer)
    post(client, game, action='unpublish')
    game.refresh_from_db()
    assert game.teams_published is False


def test_game_page_button_only_for_organizers(client, organizer, game):
    url_teams = reverse('game_teams', args=[game.id])
    assert url_teams not in client.get(reverse('game_detail', args=[game.id])).content.decode()
    client.force_login(make_user())
    assert url_teams not in client.get(reverse('game_detail', args=[game.id])).content.decode()
    client.force_login(organizer)
    assert url_teams in client.get(reverse('game_detail', args=[game.id])).content.decode()


def test_teams_page_is_translated(client, organizer, game):
    client.force_login(organizer)
    page = client.get(reverse('game_teams', args=[game.id]), headers={'accept-language': 'ja'})
    assert 'チーム' in page.content.decode()
