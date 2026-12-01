"""Catalog search / filters / sorting and favorites."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone

from main.models import (
    AirsoftEquipment, AirsoftGame, FavoriteItem, Gun, GunAccessory, GunModule,
)

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user('fan', 'fan@example.com', 'pass12345')


@pytest.fixture
def guns(db):
    return {
        'cheap': Gun.objects.create(name='Старый привод', brand='Tokyo Marui', price=Decimal('5000')),
        'mid': Gun.objects.create(name='Штурмовой привод', brand='Cyma', price=Decimal('12000')),
        'dear': Gun.objects.create(name='Снайперка', brand='Cyma', price=Decimal('30000'), in_stock=False),
        'free': Gun.objects.create(name='Без цены', brand='', price=None),
    }


def names(response):
    return [item.name for item in response.context['items']]


# -------------------------------------------------------------------- filters

# Note: the tests use the same letter case as the data because SQLite (local
# development) does case-insensitive LIKE only for ASCII; PostgreSQL does both.

def test_search_by_name_brand_and_description(client, guns):
    url = reverse('catalog_guns')
    assert names(client.get(url, {'q': 'Снайпер'})) == ['Снайперка']
    assert sorted(names(client.get(url, {'q': 'cyma'}))) == ['Снайперка', 'Штурмовой привод']
    Gun.objects.filter(pk=guns['cheap'].pk).update(description='Подходит новичкам')
    assert names(client.get(url, {'q': 'новичк'})) == ['Старый привод']


def test_search_is_literal_not_a_pattern(client, guns):
    url = reverse('catalog_guns')
    assert names(client.get(url, {'q': '%'})) == []
    assert names(client.get(url, {'q': "' OR 1=1 --"})) == []


def test_in_stock_filter(client, guns):
    response = client.get(reverse('catalog_guns'), {'in_stock': '1'})
    assert 'Снайперка' not in names(response)
    assert len(names(response)) == 3


def test_price_range(client, guns):
    response = client.get(reverse('catalog_guns'), {'min_price': '6000', 'max_price': '20000'})
    assert names(response) == ['Штурмовой привод']


def test_price_accepts_a_comma(client, guns):
    response = client.get(reverse('catalog_guns'), {'min_price': '6000,5'})
    assert sorted(names(response)) == ['Снайперка', 'Штурмовой привод']


@pytest.mark.parametrize('bad', ['abc', '-5', 'nan', 'inf', '1e999', '9' * 40, ''])
def test_broken_prices_are_ignored(client, guns, bad):
    response = client.get(reverse('catalog_guns'), {'min_price': bad, 'max_price': bad})
    assert response.status_code == 200
    assert len(names(response)) == 4
    assert response.context['filters']['min_price'] == ''


def test_sorting_by_price(client, guns):
    url = reverse('catalog_guns')
    ascending = names(client.get(url, {'sort': 'price_asc'}))
    assert ascending == ['Старый привод', 'Штурмовой привод', 'Снайперка', 'Без цены']
    descending = names(client.get(url, {'sort': 'price_desc'}))
    assert descending == ['Снайперка', 'Штурмовой привод', 'Старый привод', 'Без цены']


def test_unknown_sort_is_ignored(client, guns):
    response = client.get(reverse('catalog_guns'), {'sort': 'DROP TABLE'})
    assert response.status_code == 200
    assert response.context['filters']['sort'] == ''


def test_filters_state_and_reset_link(client, guns):
    page = client.get(reverse('catalog_guns'), {'q': 'cyma'})
    assert page.context['filters']['active'] is True
    assert reverse('catalog_guns') in page.content.decode()
    assert client.get(reverse('catalog_guns')).context['filters']['active'] is False


def test_empty_result_message(client, guns):
    page = client.get(reverse('catalog_guns'), {'q': 'нет такого'})
    assert 'Ничего не найдено' in page.content.decode()


def test_other_sections_are_searchable(client):
    GunAccessory.objects.create(name='Коллиматор', type='Прицел')
    AirsoftEquipment.objects.create(name='Каска')
    GunModule.objects.create(name='Рельса')
    assert names(client.get(reverse('catalog_accessories'), {'q': 'Прицел'})) == ['Коллиматор']
    assert names(client.get(reverse('catalog_equipment'), {'q': 'Каск'})) == ['Каска']
    assert names(client.get(reverse('catalog_modules'), {'q': 'Рельс'})) == ['Рельса']


def test_games_filters(client):
    today = timezone.localdate()
    AirsoftGame.objects.create(name='Прошлая игра', date=today - timedelta(days=30), max_players=5, price=100)
    AirsoftGame.objects.create(name='Скорая игра', date=today + timedelta(days=2), max_players=5, price=300)
    AirsoftGame.objects.create(name='Дальняя игра', date=today + timedelta(days=20), max_players=5, price=200,
                               location='Подмосковье')
    url = reverse('catalog_games')
    assert names(client.get(url, {'upcoming': '1'})) == ['Скорая игра', 'Дальняя игра']
    assert names(client.get(url, {'q': 'Подмосков'})) == ['Дальняя игра']
    assert names(client.get(url, {'upcoming': '1', 'sort': 'date_desc'})) == ['Дальняя игра', 'Скорая игра']
    assert names(client.get(url, {'upcoming': '1', 'sort': 'price_asc'})) == ['Дальняя игра', 'Скорая игра']


def test_game_list_shows_confirmed_places(client):
    game = AirsoftGame.objects.create(name='Игра', date=timezone.localdate() + timedelta(days=2), max_players=7)
    AirsoftGame.objects.filter(pk=game.pk).update(registered_players=3)
    assert '3/7' in client.get(reverse('catalog_games')).content.decode().replace(' ', '').replace('\n', '')


# ------------------------------------------------------------------ favorites

def test_toggle_adds_and_removes(client, user, guns):
    client.force_login(user)
    url = reverse('favorite_toggle', args=['gun', guns['mid'].pk])
    assert client.post(url).status_code == 302
    assert FavoriteItem.objects.filter(user=user).count() == 1
    client.post(url)
    assert FavoriteItem.objects.filter(user=user).count() == 0


@pytest.mark.parametrize('kind, model, kwargs', [
    ('gun', Gun, {'name': 'А'}),
    ('accessory', GunAccessory, {'name': 'Б'}),
    ('equipment', AirsoftEquipment, {'name': 'В'}),
    ('module', GunModule, {'name': 'Г'}),
])
def test_every_product_kind_can_be_favorited(client, user, kind, model, kwargs):
    product = model.objects.create(**kwargs)
    client.force_login(user)
    client.post(reverse('favorite_toggle', args=[kind, product.pk]))
    favorite = FavoriteItem.objects.get(user=user)
    assert favorite.item == product
    assert favorite.content_type == ContentType.objects.get_for_model(model)


def test_toggle_requires_login_and_post(client, user, guns):
    url = reverse('favorite_toggle', args=['gun', guns['mid'].pk])
    assert client.post(url).status_code == 302  # login page
    assert not FavoriteItem.objects.exists()
    client.force_login(user)
    assert client.get(url).status_code == 405


def test_toggle_unknown_kind_or_product(client, user, guns):
    client.force_login(user)
    assert client.post(reverse('favorite_toggle', args=['pizza', 1])).status_code == 404
    assert client.post(reverse('favorite_toggle', args=['gun', 99999])).status_code == 404
    assert not FavoriteItem.objects.exists()


def test_toggle_redirects_back_only_to_safe_addresses(client, user, guns):
    client.force_login(user)
    url = reverse('favorite_toggle', args=['gun', guns['mid'].pk])
    response = client.post(url, {'next': '/catalog/guns/?q=cyma'})
    assert response.url == '/catalog/guns/?q=cyma'
    response = client.post(url, {'next': 'https://evil.example/'})
    assert response.url == reverse('favorites')
    response = client.post(url, {'next': '//evil.example/'})
    assert response.url == reverse('favorites')


def test_favorites_are_per_user(client, user, guns):
    other = User.objects.create_user('other', 'o@example.com', 'pass12345')
    client.force_login(other)
    client.post(reverse('favorite_toggle', args=['gun', guns['mid'].pk]))
    client.force_login(user)
    page = client.get(reverse('favorites'))
    assert page.context['total'] == 0


def test_favorites_page_groups_products(client, user, guns):
    accessory = GunAccessory.objects.create(name='Коллиматор')
    client.force_login(user)
    client.post(reverse('favorite_toggle', args=['gun', guns['mid'].pk]))
    client.post(reverse('favorite_toggle', args=['accessory', accessory.pk]))
    page = client.get(reverse('favorites'))
    assert page.context['total'] == 2
    assert [g['kind'] for g in page.context['groups']] == ['gun', 'accessory']
    content = page.content.decode()
    assert 'Штурмовой привод' in content and 'Коллиматор' in content


def test_favorites_page_requires_login(client):
    assert client.get(reverse('favorites')).status_code == 302


def test_empty_favorites_page(client, user):
    client.force_login(user)
    assert 'В избранном пока пусто' in client.get(reverse('favorites')).content.decode()


def test_section_page_marks_favorites(client, user, guns):
    client.force_login(user)
    client.post(reverse('favorite_toggle', args=['gun', guns['mid'].pk]))
    response = client.get(reverse('catalog_guns'))
    assert response.context['favorite_ids'] == {guns['mid'].pk}
    page = response.content.decode()
    assert page.count('bi-heart-fill') == 1
    assert page.count('bi bi-heart"') == 3  # the other three products


def test_anonymous_sees_a_login_heart(client, guns):
    page = client.get(reverse('catalog_guns')).content.decode()
    assert reverse('login') in page
    assert 'favorites/toggle' not in page


def test_games_section_has_no_hearts(client, user):
    client.force_login(user)
    AirsoftGame.objects.create(name='Игра', date=timezone.localdate() + timedelta(days=2), max_players=5)
    assert 'favorites/toggle' not in client.get(reverse('catalog_games')).content.decode()


def test_deleting_a_product_removes_it_from_favorites(client, user, guns):
    client.force_login(user)
    client.post(reverse('favorite_toggle', args=['gun', guns['mid'].pk]))
    guns['mid'].delete()
    assert not FavoriteItem.objects.exists()


def test_duplicates_are_impossible(user, guns):
    from django.db import IntegrityError, transaction

    content_type = ContentType.objects.get_for_model(Gun)
    FavoriteItem.objects.create(user=user, content_type=content_type, object_id=guns['mid'].pk)
    with pytest.raises(IntegrityError), transaction.atomic():
        FavoriteItem.objects.create(user=user, content_type=content_type, object_id=guns['mid'].pk)


def test_header_links_to_favorites(client, user):
    client.force_login(user)
    assert reverse('favorites') in client.get(reverse('home')).content.decode()


def test_favorites_page_is_translated(client, user):
    client.force_login(user)
    page = client.get(reverse('favorites'), headers={'accept-language': 'ja'})
    assert 'お気に入りはまだありません' in page.content.decode()
