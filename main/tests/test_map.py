"""Game coordinates, map block and .ics GEO."""
from datetime import timedelta
from decimal import Decimal
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from main.forms import GameCreateForm
from main.ics import build_calendar
from main.models import AirsoftGame

pytestmark = pytest.mark.django_db
_numbers = count(1)


def make_game(**extra):
    return AirsoftGame.objects.create(
        name='Карта %d' % next(_numbers),
        date=timezone.localdate() + timedelta(days=4), max_players=10, **extra,
    )


def form_data(**extra):
    data = {
        'name': 'Форма %d' % next(_numbers),
        'date': (timezone.localdate() + timedelta(days=3)).isoformat(),
        'max_players': 10, 'is_active': 'on',
    }
    data.update(extra)
    return data


def test_no_coordinates_no_links():
    game = make_game()
    assert game.has_coordinates is False
    assert game.map_links == {}


def test_links_use_dots_not_locale_commas():
    game = make_game(latitude=Decimal('55.751244'), longitude=Decimal('37.618423'))
    links = game.map_links
    assert 'mlat=55.751244&mlon=37.618423' in links['open']
    assert 'marker=55.751244%2C37.618423' in links['embed']
    assert '55.751244' in links['route_google'] and '37.618423' in links['route_yandex']
    assert ',' not in links['open'].split('#')[0]


def test_map_block_visibility(client):
    plain = make_game()
    mapped = make_game(latitude=Decimal('55.75'), longitude=Decimal('37.61'))
    assert 'id="map"' not in client.get(reverse('game_detail', args=[plain.id])).content.decode()
    page = client.get(reverse('game_detail', args=[mapped.id])).content.decode()
    assert 'id="map"' in page and 'openstreetmap.org/export/embed.html' in page


def test_form_accepts_both_or_none():
    assert GameCreateForm(form_data()).is_valid()
    assert GameCreateForm(form_data(latitude='55.75', longitude='37.61')).is_valid()


@pytest.mark.parametrize('extra', [
    {'latitude': '55.75'},
    {'longitude': '37.61'},
    {'latitude': '91', 'longitude': '37'},
    {'latitude': '55', 'longitude': '181'},
    {'latitude': '-91', 'longitude': '0'},
])
def test_form_rejects_bad_coordinates(extra):
    assert not GameCreateForm(form_data(**extra)).is_valid()


def test_ics_has_geo_only_with_coordinates():
    mapped = make_game(latitude=Decimal('55.751244'), longitude=Decimal('37.618423'))
    plain = make_game()
    text = build_calendar([mapped], lambda game: 'http://x/', 'example.com')
    assert 'GEO:55.751244;37.618423' in text
    assert 'GEO:' not in build_calendar([plain], lambda game: 'http://x/', 'example.com')


def test_organizer_creates_game_with_coordinates(client):
    boss = get_user_model().objects.create_superuser('mapboss', 'mb@example.com', 'pass12345')
    client.force_login(boss)
    client.post(reverse('game_create'), form_data(name='С картой', latitude='55.75', longitude='37.61'))
    game = AirsoftGame.objects.get(name='С картой')
    assert (game.latitude, game.longitude) == (Decimal('55.750000'), Decimal('37.610000'))
