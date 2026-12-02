"""Player gear and chronograph measurements."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from main.models import ChronoMeasurement, PlayerGear

pytestmark = pytest.mark.django_db
User = get_user_model()
URL = 'gear'


@pytest.fixture
def owner(db):
    return User.objects.create_user('gearowner', 'g@example.com', 'pass12345')


@pytest.fixture
def logged(client, owner):
    client.force_login(owner)
    return client


def post(client, **data):
    return client.post(reverse(URL), data)


def test_energy_formula():
    measurement = ChronoMeasurement(velocity_ms=Decimal('100'), bb_weight_g=Decimal('0.20'))
    assert measurement.energy_joules == Decimal('1.00')
    measurement = ChronoMeasurement(velocity_ms=Decimal('120.5'), bb_weight_g=Decimal('0.25'))
    assert measurement.energy_joules == Decimal('1.82')


def test_fps_conversion():
    assert ChronoMeasurement(velocity_ms=Decimal('100'), bb_weight_g=Decimal('0.2')).velocity_fps == 328


def test_page_requires_login(client):
    assert client.get(reverse(URL)).status_code == 302


def test_add_and_delete_gear(logged, owner):
    post(logged, action='add_gear', name='  M4A1  ', kind='aeg', notes='тюнинг')
    item = PlayerGear.objects.get()
    assert (item.owner, item.name, item.kind) == (owner, 'M4A1', 'aeg')
    assert 'M4A1' in logged.get(reverse(URL)).content.decode()
    post(logged, action='delete_gear', gear_id=item.id)
    assert not PlayerGear.objects.exists()


@pytest.mark.parametrize('data', [
    {'name': '', 'kind': 'aeg'},
    {'name': '   ', 'kind': 'aeg'},
    {'name': 'X', 'kind': 'laser'},
    {'name': 'X'},
])
def test_invalid_gear_is_refused(logged, data):
    post(logged, action='add_gear', **data)
    assert not PlayerGear.objects.exists()


def test_gear_limit(logged, monkeypatch):
    monkeypatch.setattr('main.views.GEAR_PER_USER', 2)
    for number in range(3):
        post(logged, action='add_gear', name='Gun %d' % number, kind='aeg')
    assert PlayerGear.objects.count() == 2


def test_add_measurement_in_ms(logged, owner):
    item = PlayerGear.objects.create(owner=owner, name='AK')
    post(logged, action='add_measurement', gear_id=item.id, velocity='100,5', unit='ms', weight='0,2')
    measurement = ChronoMeasurement.objects.get()
    assert measurement.velocity_ms == Decimal('100.5')
    assert measurement.bb_weight_g == Decimal('0.20')
    assert measurement.measured_at == timezone.localdate()
    page = logged.get(reverse(URL)).content.decode()
    assert '1,01' in page or '1.01' in page  # decimal separator depends on the locale


def test_add_measurement_in_fps(logged, owner):
    item = PlayerGear.objects.create(owner=owner, name='AK')
    post(logged, action='add_measurement', gear_id=item.id, velocity='328', unit='fps', weight='0.2')
    assert ChronoMeasurement.objects.get().velocity_ms == Decimal('100.0')


@pytest.mark.parametrize('data', [
    {'velocity': '0', 'weight': '0.2'},
    {'velocity': '401', 'weight': '0.2'},
    {'velocity': 'abc', 'weight': '0.2'},
    {'velocity': 'nan', 'weight': '0.2'},
    {'velocity': 'inf', 'weight': '0.2'},
    {'velocity': '100', 'weight': '0'},
    {'velocity': '100', 'weight': '3'},
    {'velocity': '100', 'weight': ''},
    {'velocity': '100', 'weight': '0.2', 'measured_at': 'вчера'},
])
def test_invalid_measurement_is_refused(logged, owner, data):
    item = PlayerGear.objects.create(owner=owner, name='AK')
    post(logged, action='add_measurement', gear_id=item.id, unit='ms', **data)
    assert not ChronoMeasurement.objects.exists()


def test_future_date_is_refused(logged, owner):
    item = PlayerGear.objects.create(owner=owner, name='AK')
    tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
    post(logged, action='add_measurement', gear_id=item.id, velocity='100', weight='0.2',
         unit='ms', measured_at=tomorrow)
    assert not ChronoMeasurement.objects.exists()


def test_latest_measurement_is_shown_first(logged, owner):
    item = PlayerGear.objects.create(owner=owner, name='AK')
    old = timezone.localdate() - timedelta(days=30)
    ChronoMeasurement.objects.create(gear=item, velocity_ms=90, bb_weight_g='0.2', measured_at=old)
    ChronoMeasurement.objects.create(gear=item, velocity_ms=110, bb_weight_g='0.2')
    assert item.last_measurement.velocity_ms == 110
    assert '110' in logged.get(reverse(URL)).content.decode()


def test_cannot_touch_foreign_gear(logged):
    other = User.objects.create_user('other', 'o@example.com', 'pass12345')
    foreign = PlayerGear.objects.create(owner=other, name='Чужой')
    measurement = ChronoMeasurement.objects.create(gear=foreign, velocity_ms=100, bb_weight_g='0.2')
    post(logged, action='delete_gear', gear_id=foreign.id)
    post(logged, action='add_measurement', gear_id=foreign.id, velocity='100', weight='0.2', unit='ms')
    post(logged, action='delete_measurement', measurement_id=measurement.id)
    assert PlayerGear.objects.filter(pk=foreign.pk).exists()
    assert ChronoMeasurement.objects.filter(pk=measurement.pk).count() == 1
    assert 'Чужой' not in logged.get(reverse(URL)).content.decode()


def test_delete_measurement(logged, owner):
    item = PlayerGear.objects.create(owner=owner, name='AK')
    measurement = ChronoMeasurement.objects.create(gear=item, velocity_ms=100, bb_weight_g='0.2')
    post(logged, action='delete_measurement', measurement_id=measurement.id)
    assert not ChronoMeasurement.objects.exists()


def test_deleting_gear_deletes_measurements(logged, owner):
    item = PlayerGear.objects.create(owner=owner, name='AK')
    ChronoMeasurement.objects.create(gear=item, velocity_ms=100, bb_weight_g='0.2')
    post(logged, action='delete_gear', gear_id=item.id)
    assert not ChronoMeasurement.objects.exists()


def test_page_is_translated(logged):
    page = logged.get(reverse(URL), headers={'accept-language': 'ja'})
    assert 'マイ装備' in page.content.decode()
