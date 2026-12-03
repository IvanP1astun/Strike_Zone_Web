"""Read-only REST API: games, news and the catalog."""
from datetime import timedelta
from decimal import Decimal
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone

from main.models import (
    AirsoftEquipment,
    AirsoftGame,
    GameRating,
    GameRegistration,
    GameTeam,
    Gun,
    GunAccessory,
    GunModule,
    News,
)

pytestmark = pytest.mark.django_db
User = get_user_model()
_numbers = count(1)
BASE = '/api/v1/'


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


def make_user():
    number = next(_numbers)
    return User.objects.create_user('api%d' % number, 'api%d@example.com' % number, 'pass12345')


def make_game(**extra):
    extra.setdefault('max_players', 10)
    return AirsoftGame.objects.create(
        name=extra.pop('name', 'API игра %d' % next(_numbers)),
        date=extra.pop('date', timezone.localdate() + timedelta(days=5)), **extra,
    )


def register(game, status='yes', **extra):
    number = next(_numbers)
    return GameRegistration.objects.create(
        game=game, first_name='Имя%d' % number, last_name='Фамилия%d' % number,
        phone_number='+7933%07d' % number, participation_status=status, **extra,
    )


def get(client, path, **params):
    return client.get(BASE + path, params)


# ------------------------------------------------------------------- games

def test_games_list_is_paginated_json(client):
    for _ in range(3):
        make_game()
    response = get(client, 'games/')
    assert response.status_code == 200
    assert response['Content-Type'].startswith('application/json')
    data = response.json()
    assert data['count'] == 3 and len(data['results']) == 3
    item = data['results'][0]
    assert {'id', 'name', 'date', 'price', 'places_left', 'is_full', 'status_display'} <= set(item)


def test_page_size_is_limited(client):
    for _ in range(3):
        make_game()
    assert len(get(client, 'games/', page_size=2).json()['results']) == 2
    assert get(client, 'games/', page_size=1000).status_code == 200
    assert get(client, 'games/', page=99).status_code == 404


def test_inactive_games_are_hidden(client):
    make_game(name='Скрытая', is_active=False)
    visible = make_game(name='Видимая')
    assert [g['id'] for g in get(client, 'games/').json()['results']] == [visible.id]
    assert get(client, 'games/%d/' % AirsoftGame.objects.get(name='Скрытая').id).status_code == 404


def test_places_and_waiting_list_are_reflected(client):
    game = make_game(max_players=2)
    register(game)
    register(game)
    register(game)  # waiting list
    item = get(client, 'games/').json()['results'][0]
    assert (item['registered_players'], item['places_left'], item['is_full']) == (2, 0, True)


def test_games_search_filter_and_sort(client):
    make_game(name='Ночной штурм', price=Decimal('500'), location='Лес')
    make_game(name='Дневная игра', price=Decimal('900'), location='Поле')
    make_game(name='Старая игра', date=timezone.localdate() - timedelta(days=10), price=Decimal('100'))
    names = lambda **p: [g['name'] for g in get(client, 'games/', **p).json()['results']]  # noqa: E731
    assert names(q='Ночной') == ['Ночной штурм']
    assert names(q='Поле') == ['Дневная игра']
    assert 'Старая игра' not in names(upcoming='1')
    assert names(min_price='400', max_price='600') == ['Ночной штурм']
    assert names(sort='price_desc')[0] == 'Дневная игра'
    assert names(sort='nonsense')  # an unknown sort is ignored, not an error
    assert names(min_price='abc')


def test_game_rating_in_list_and_detail(client):
    game = make_game()
    for value in (5, 4, 4):
        GameRating.objects.create(game=game, user=make_user(), value=value)
    unrated = make_game()
    results = {g['id']: g for g in get(client, 'games/').json()['results']}
    assert results[game.id]['rating_average'] == 4.3 and results[game.id]['rating_count'] == 3
    assert results[unrated.id]['rating_average'] is None and results[unrated.id]['rating_count'] == 0
    assert get(client, 'games/%d/' % game.id).json()['rating_count'] == 3


def test_game_detail_fields(client):
    game = make_game(description='Описание', report='Отчёт')
    data = get(client, 'games/%d/' % game.id).json()
    assert data['description'] == 'Описание' and data['report'] == 'Отчёт'
    assert data['teams'] == [] and data['photos'] == []


def test_teams_only_after_publishing_and_without_personal_data(client):
    game = make_game()
    red = GameTeam.objects.create(game=game, name='Красные', color='red')
    GameTeam.objects.create(game=game, name='Пустая', color='blue')
    member = register(game, team=red, callsign='Тень')
    anonymous = register(game, team=red)
    assert get(client, 'games/%d/' % game.id).json()['teams'] == []

    AirsoftGame.objects.filter(pk=game.pk).update(teams_published=True)
    response = get(client, 'games/%d/' % game.id)
    teams = response.json()['teams']
    assert [t['name'] for t in teams] == ['Красные']  # an empty team is not shown
    assert sorted(teams[0]['members']) == sorted(['Тень', anonymous.first_name])
    body = response.content.decode()
    assert member.phone_number not in body and member.last_name not in body


def test_game_photos_have_absolute_urls(client, settings, tmp_path):
    import io

    from django.core.files.base import ContentFile
    from PIL import Image

    from main.models import GamePhoto
    settings.MEDIA_ROOT = tmp_path
    game = make_game()
    buffer = io.BytesIO()
    Image.new('RGB', (10, 10)).save(buffer, format='PNG')
    GamePhoto.objects.create(
        game=game, uploaded_by=make_user(), caption='Штурм',
        image=ContentFile(buffer.getvalue(), name='p.png'),
    )
    photo = get(client, 'games/%d/' % game.id).json()['photos'][0]
    assert photo['url'].startswith('http://testserver/') and photo['caption'] == 'Штурм'


def test_detail_query_count_does_not_grow_with_teams(client, django_assert_max_num_queries):
    game = make_game(teams_published=True)
    for number in range(5):
        team = GameTeam.objects.create(game=game, name='Команда %d' % number)
        for _ in range(3):
            register(game, team=team, callsign='Игрок')
    with django_assert_max_num_queries(8):
        assert get(client, 'games/%d/' % game.id).status_code == 200


# -------------------------------------------------------------------- news

def test_only_published_news(client):
    author = make_user()
    News.objects.create(title='Видна', content='x', author=author)
    News.objects.create(title='Черновик', content='y', author=author, is_published=False)
    data = get(client, 'news/').json()
    assert [n['title'] for n in data['results']] == ['Видна']
    assert data['results'][0]['author'] == author.username
    draft = News.objects.get(title='Черновик')
    assert get(client, 'news/%d/' % draft.id).status_code == 404


# ----------------------------------------------------------------- catalog

@pytest.mark.parametrize('path, model, extra', [
    ('guns', Gun, {'model': 'M4', 'brand': 'Cyma'}),
    ('equipment', AirsoftEquipment, {'category': 'helmet'}),
    ('accessories', GunAccessory, {'type': 'scope'}),
    ('modules', GunModule, {'material': 'PLA'}),
])
def test_catalog_sections(client, path, model, extra):
    model.objects.create(name='Первый', description='Описание', price=Decimal('100'), in_stock=True, **extra)
    model.objects.create(name='Второй', description='Другое', price=Decimal('300'), in_stock=False, **extra)
    names = lambda **p: [i['name'] for i in get(client, path + '/', **p).json()['results']]  # noqa: E731
    assert sorted(names()) == ['Второй', 'Первый']
    assert names(q='Описание') == ['Первый']
    assert names(in_stock='1') == ['Первый']
    assert names(sort='price_desc') == ['Второй', 'Первый']
    first = model.objects.get(name='Первый')
    assert get(client, '%s/%d/' % (path, first.id)).json()['name'] == 'Первый'


# -------------------------------------------------------------- read-only

@pytest.mark.parametrize('path', ['games/', 'news/', 'guns/', 'equipment/', 'accessories/', 'modules/'])
def test_writing_is_not_allowed(client, path):
    client.force_login(make_user())
    for method in ('post', 'put', 'patch', 'delete'):
        response = getattr(client, method)(BASE + path, {}, content_type='application/json')
        assert response.status_code in (403, 405), (method, path, response.status_code)


def test_throttling(client, settings):
    from rest_framework.throttling import AnonRateThrottle
    original = AnonRateThrottle.THROTTLE_RATES
    AnonRateThrottle.THROTTLE_RATES = {'anon': '3/min'}
    try:
        statuses = [get(client, 'news/').status_code for _ in range(5)]
    finally:
        AnonRateThrottle.THROTTLE_RATES = original
    assert statuses[:3] == [200, 200, 200] and 429 in statuses[3:]


# --------------------------------------------------------------------- docs

def test_openapi_schema_lists_the_endpoints(client):
    response = client.get(BASE + 'schema/', {'format': 'json'})
    assert response.status_code == 200
    paths = response.json()['paths']
    for path in ('/api/v1/games/', '/api/v1/games/{id}/', '/api/v1/news/', '/api/v1/guns/'):
        assert path in paths


def test_swagger_ui(client):
    response = client.get(BASE + 'docs/')
    assert response.status_code == 200
    assert 'swagger' in response.content.decode().lower()
