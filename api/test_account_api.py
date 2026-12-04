"""REST API for logged-in users: token, profile, registration, gear."""
from datetime import timedelta
from decimal import Decimal
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from main.models import (
    AirsoftGame,
    ChronoMeasurement,
    GameRegistration,
    GameTeam,
    PlayerGear,
    Profile,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_numbers = count(1)
BASE = '/api/v1/'


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


def make_user(**profile):
    number = next(_numbers)
    user = User.objects.create_user(
        'acc%d' % number, 'acc%d@example.com' % number, 'pass12345',
        first_name='Иван', last_name='Тестов',
    )
    Profile.objects.update_or_create(user=user, defaults=profile)
    return user


def make_game(**extra):
    extra.setdefault('max_players', 10)
    return AirsoftGame.objects.create(
        name='Акк игра %d' % next(_numbers),
        date=timezone.localdate() + timedelta(days=5), **extra,
    )


@pytest.fixture
def user():
    return make_user(phone_number='+79001112233', callsign='Тень')


@pytest.fixture
def api(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def anon():
    return APIClient()


# --------------------------------------------------------------------- token

def test_token_login_and_use(anon, user):
    response = anon.post(BASE + 'auth/token/', {'username': user.username, 'password': 'pass12345'}, format='json')
    assert response.status_code == 200
    token = response.json()['token']
    assert Token.objects.get(user=user).key == token
    anon.credentials(HTTP_AUTHORIZATION='Token ' + token)
    assert anon.get(BASE + 'me/').json()['username'] == user.username


def test_token_rejects_bad_credentials(anon, user):
    response = anon.post(BASE + 'auth/token/', {'username': user.username, 'password': 'wrong'}, format='json')
    assert response.status_code == 400
    assert not Token.objects.exists()


def test_inactive_user_gets_no_token(anon, user):
    user.is_active = False
    user.save()
    assert anon.post(BASE + 'auth/token/', {'username': user.username, 'password': 'pass12345'}, format='json').status_code == 400


def test_login_attempts_are_throttled(anon, user, monkeypatch):
    from rest_framework.throttling import ScopedRateThrottle
    monkeypatch.setattr(ScopedRateThrottle, 'THROTTLE_RATES', {'auth': '3/min', 'anon': '99/min', 'user': '99/min'})
    statuses = [
        anon.post(BASE + 'auth/token/', {'username': user.username, 'password': 'x'}, format='json').status_code
        for _ in range(5)
    ]
    assert statuses[:3] == [400, 400, 400] and 429 in statuses[3:]


def test_revoke_token(anon, user):
    token = Token.objects.create(user=user)
    anon.credentials(HTTP_AUTHORIZATION='Token ' + token.key)
    assert anon.post(BASE + 'auth/token/revoke/').status_code == 204
    assert not Token.objects.exists()
    assert anon.get(BASE + 'me/').status_code == 401


@pytest.mark.parametrize('path', ['me/', 'me/registrations/', 'me/gear/'])
def test_login_is_required(anon, path):
    assert anon.get(BASE + path).status_code == 401


def test_register_requires_login(anon):
    game = make_game()
    assert anon.post(BASE + 'games/%d/register/' % game.id, {}, format='json').status_code == 401


# ------------------------------------------------------------------------ me

def test_me_shows_profile_and_stats(api, user):
    data = api.get(BASE + 'me/').json()
    assert (data['username'], data['callsign'], data['role']) == (user.username, 'Тень', 'player')
    assert data['stats']['played'] == 0 and data['stats']['badges'] == []
    assert 'telegram_chat_id' not in data and 'telegram_link_token' not in data


def test_me_can_be_changed(api, user):
    response = api.patch(BASE + 'me/', {
        'first_name': 'Пётр', 'callsign': 'Волк', 'notify_news': True, 'notification_language': 'ja',
    }, format='json')
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.first_name == 'Пётр' and user.last_name == 'Тестов'
    profile = Profile.objects.get(user=user)
    assert (profile.callsign, profile.notify_news, profile.notification_language) == ('Волк', True, 'ja')


def test_me_protects_role_and_validates_language(api, user):
    api.patch(BASE + 'me/', {'role': 'admin'}, format='json')
    assert Profile.objects.get(user=user).role == 'player'
    assert api.patch(BASE + 'me/', {'notification_language': 'xx'}, format='json').status_code == 400
    assert api.put(BASE + 'me/', {}, format='json').status_code == 405


def test_me_creates_a_missing_profile():
    user = User.objects.create_user('noprofile', 'n@example.com', 'pass12345')
    Profile.objects.filter(user=user).delete()
    client = APIClient()
    client.force_authenticate(user)
    assert client.get(BASE + 'me/').status_code == 200


# -------------------------------------------------------------- registration

def test_register_uses_profile_data(api, user):
    game = make_game()
    response = api.post(BASE + 'games/%d/register/' % game.id, {}, format='json')
    assert response.status_code == 201, response.content
    data = response.json()
    assert (data['participation_status'], data['is_waitlisted']) == ('yes', False)
    registration = GameRegistration.objects.get()
    assert (registration.user, registration.phone_number, registration.callsign) == (user, '+79001112233', 'Тень')
    assert registration.first_name == 'Иван'
    game.refresh_from_db()
    assert game.registered_players == 1


def test_register_sends_a_notification(api, django_capture_on_commit_callbacks):
    game = make_game()
    with django_capture_on_commit_callbacks(execute=True):
        api.post(BASE + 'games/%d/register/' % game.id, {}, format='json')
    assert len(mail.outbox) == 1


def test_full_game_puts_player_on_the_waiting_list(api):
    game = make_game(max_players=1)
    other = make_user(phone_number='+79005550000')
    GameRegistration.objects.create(
        game=game, user=other, first_name='А', last_name='Б', phone_number='+79005550000', participation_status='yes',
    )
    data = api.post(BASE + 'games/%d/register/' % game.id, {}, format='json').json()
    assert data['is_waitlisted'] is True and data['waitlist_position'] == 1


def test_register_twice_is_a_conflict(api):
    game = make_game()
    api.post(BASE + 'games/%d/register/' % game.id, {}, format='json')
    assert api.post(BASE + 'games/%d/register/' % game.id, {}, format='json').status_code == 409
    assert GameRegistration.objects.count() == 1


def test_phone_is_required(api, user):
    user.profile.phone_number = ''
    user.profile.save()
    game = make_game()
    response = api.post(BASE + 'games/%d/register/' % game.id, {}, format='json')
    assert response.status_code == 400 and 'phone_number' in response.json()
    ok = api.post(BASE + 'games/%d/register/' % game.id, {'phone_number': '+79007778899'}, format='json')
    assert ok.status_code == 201


def test_phone_already_used_by_someone_else_is_refused(api):
    game = make_game()
    GameRegistration.objects.create(
        game=game, first_name='Чужой', last_name='Игрок', phone_number='+79001112233', participation_status='yes',
    )
    response = api.post(BASE + 'games/%d/register/' % game.id, {}, format='json')
    assert response.status_code == 400 and 'phone_number' in response.json()


@pytest.mark.parametrize('body', [
    {'participation_status': 'maybe'},
    {'has_equipment': 'lots'},
])
def test_invalid_registration_input(api, body):
    game = make_game()
    assert api.post(BASE + 'games/%d/register/' % game.id, body, format='json').status_code == 400
    assert not GameRegistration.objects.exists()


def test_cannot_register_for_hidden_or_finished_games(api):
    hidden = make_game(is_active=False)
    finished = make_game()
    AirsoftGame.objects.filter(pk=finished.pk).update(status='finished')
    assert api.post(BASE + 'games/%d/register/' % hidden.id, {}, format='json').status_code == 404
    assert api.post(BASE + 'games/%d/register/' % finished.id, {}, format='json').status_code == 409


def test_get_my_registration(api):
    game = make_game()
    assert api.get(BASE + 'games/%d/register/' % game.id).status_code == 404
    api.post(BASE + 'games/%d/register/' % game.id, {'comment': 'еду на машине', 'has_car': True}, format='json')
    data = api.get(BASE + 'games/%d/register/' % game.id).json()
    assert data['comment'] == 'еду на машине' and data['has_car'] is True


def test_change_registration(api, django_capture_on_commit_callbacks):
    game = make_game()
    api.post(BASE + 'games/%d/register/' % game.id, {'participation_status': 'no'}, format='json')
    game.refresh_from_db()
    assert game.registered_players == 0
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        response = api.patch(BASE + 'games/%d/register/' % game.id, {'participation_status': 'yes'}, format='json')
    assert response.status_code == 200 and response.json()['participation_status'] == 'yes'
    game.refresh_from_db()
    assert game.registered_players == 1
    assert len(mail.outbox) == 1  # the place is confirmed by email
    assert api.patch(BASE + 'games/%d/register/' % game.id, {'participation_status': 'zzz'}, format='json').status_code == 400


def test_change_without_registration(api):
    game = make_game()
    assert api.patch(BASE + 'games/%d/register/' % game.id, {'comment': 'x'}, format='json').status_code == 404
    assert api.delete(BASE + 'games/%d/register/' % game.id).status_code == 404


def test_cancel_gives_the_place_to_the_waiting_list(api):
    game = make_game(max_players=1)
    api.post(BASE + 'games/%d/register/' % game.id, {}, format='json')
    waiting = GameRegistration.objects.create(
        game=game, first_name='Ждун', last_name='Очередин', phone_number='+79003334455', participation_status='yes',
    )
    waiting.refresh_from_db()
    assert waiting.is_waitlisted
    assert api.delete(BASE + 'games/%d/register/' % game.id).status_code == 204
    waiting.refresh_from_db()
    assert waiting.is_waitlisted is False
    assert not GameRegistration.objects.filter(user__isnull=False).exists()


def test_cannot_cancel_after_the_game(api, user):
    game = make_game()
    GameRegistration.objects.create(
        game=game, user=user, first_name='И', last_name='Т', phone_number='+79001112233', participation_status='yes',
    )
    AirsoftGame.objects.filter(pk=game.pk).update(status='finished')
    assert api.delete(BASE + 'games/%d/register/' % game.id).status_code == 409
    assert GameRegistration.objects.count() == 1


def test_my_registrations_and_team_visibility(api, user):
    game = make_game()
    other_game = make_game()
    team = GameTeam.objects.create(game=game, name='Красные')
    GameRegistration.objects.create(
        game=game, user=user, team=team, first_name='И', last_name='Т',
        phone_number='+79001112233', participation_status='yes',
    )
    stranger = make_user()
    GameRegistration.objects.create(
        game=other_game, user=stranger, first_name='С', last_name='Т',
        phone_number='+79009990000', participation_status='yes',
    )
    data = api.get(BASE + 'me/registrations/').json()
    assert data['count'] == 1 and data['results'][0]['game_id'] == game.id
    assert data['results'][0]['team'] is None  # not published yet
    AirsoftGame.objects.filter(pk=game.pk).update(teams_published=True)
    assert api.get(BASE + 'me/registrations/').json()['results'][0]['team'] == 'Красные'


# ---------------------------------------------------------------------- gear

def test_gear_crud(api, user):
    created = api.post(BASE + 'me/gear/', {'name': 'M4A1', 'kind': 'aeg', 'notes': 'тюнинг'}, format='json')
    assert created.status_code == 201
    gear_id = created.json()['id']
    assert PlayerGear.objects.get().owner == user
    assert api.get(BASE + 'me/gear/').json()['count'] == 1
    assert api.patch(BASE + 'me/gear/%d/' % gear_id, {'name': 'M4A1 v2'}, format='json').json()['name'] == 'M4A1 v2'
    assert api.delete(BASE + 'me/gear/%d/' % gear_id).status_code == 204
    assert not PlayerGear.objects.exists()


def test_gear_validation_and_limit(api, monkeypatch):
    assert api.post(BASE + 'me/gear/', {'name': '', 'kind': 'aeg'}, format='json').status_code == 400
    assert api.post(BASE + 'me/gear/', {'name': 'X', 'kind': 'laser'}, format='json').status_code == 400
    monkeypatch.setattr('api.account_views.GEAR_PER_USER', 2)
    codes = [api.post(BASE + 'me/gear/', {'name': 'G%d' % n, 'kind': 'aeg'}, format='json').status_code for n in range(3)]
    assert codes == [201, 201, 400]


def test_gear_of_other_players_is_invisible(api):
    stranger = make_user()
    foreign = PlayerGear.objects.create(owner=stranger, name='Чужой')
    assert api.get(BASE + 'me/gear/').json()['count'] == 0
    for method in ('get', 'patch', 'delete'):
        assert getattr(api, method)(BASE + 'me/gear/%d/' % foreign.id).status_code == 404
    assert api.post(BASE + 'me/gear/%d/measurements/' % foreign.id, {}, format='json').status_code == 404
    assert PlayerGear.objects.filter(pk=foreign.pk).exists()


def test_measurements(api, user):
    gear = PlayerGear.objects.create(owner=user, name='AK')
    url = BASE + 'me/gear/%d/measurements/' % gear.id
    created = api.post(url, {'velocity_ms': '100.0', 'bb_weight_g': '0.20'}, format='json')
    assert created.status_code == 201, created.content
    data = created.json()
    assert Decimal(data['energy_joules']) == Decimal('1.00') and data['velocity_fps'] == 328
    assert len(api.get(url).json()) == 1
    assert api.get(BASE + 'me/gear/%d/' % gear.id).json()['last_measurement']['velocity_ms'] == '100.0'


@pytest.mark.parametrize('body', [
    {'velocity_ms': '0', 'bb_weight_g': '0.2'},
    {'velocity_ms': '401', 'bb_weight_g': '0.2'},
    {'velocity_ms': '100', 'bb_weight_g': '3'},
    {'velocity_ms': 'abc', 'bb_weight_g': '0.2'},
    {'bb_weight_g': '0.2'},
])
def test_invalid_measurement(api, user, body):
    gear = PlayerGear.objects.create(owner=user, name='AK')
    assert api.post(BASE + 'me/gear/%d/measurements/' % gear.id, body, format='json').status_code == 400
    assert not ChronoMeasurement.objects.exists()


def test_future_measurement_date_is_refused(api, user):
    gear = PlayerGear.objects.create(owner=user, name='AK')
    tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
    response = api.post(
        BASE + 'me/gear/%d/measurements/' % gear.id,
        {'velocity_ms': '100', 'bb_weight_g': '0.2', 'measured_at': tomorrow}, format='json',
    )
    assert response.status_code == 400


def test_delete_measurement_only_own(api, user):
    mine = ChronoMeasurement.objects.create(
        gear=PlayerGear.objects.create(owner=user, name='AK'), velocity_ms=100, bb_weight_g='0.2')
    foreign = ChronoMeasurement.objects.create(
        gear=PlayerGear.objects.create(owner=make_user(), name='Чужой'), velocity_ms=100, bb_weight_g='0.2')
    assert api.delete(BASE + 'me/measurements/%d/' % foreign.id).status_code == 404
    assert api.delete(BASE + 'me/measurements/%d/' % mine.id).status_code == 204
    assert ChronoMeasurement.objects.count() == 1


# --------------------------------------------------------------------- docs

def test_schema_includes_the_account_endpoints(anon):
    paths = anon.get(BASE + 'schema/', {'format': 'json'}).json()['paths']
    for path in ('/api/v1/auth/token/', '/api/v1/me/', '/api/v1/games/{id}/register/',
                 '/api/v1/me/gear/', '/api/v1/me/gear/{id}/measurements/'):
        assert path in paths, path
