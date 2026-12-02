"""Photos of a game."""
import io
from datetime import timedelta
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from main.models import AirsoftGame, GamePhoto, GameRegistration

pytestmark = pytest.mark.django_db
User = get_user_model()
_numbers = count(1)


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / 'media'


def make_user():
    number = next(_numbers)
    return User.objects.create_user('ph%d' % number, 'ph%d@example.com' % number, 'pass12345')


def make_game():
    return AirsoftGame.objects.create(
        name='Фото %d' % next(_numbers),
        date=timezone.localdate() - timedelta(days=1), max_players=30,
    )


def register(game, user, attended=True):
    number = next(_numbers)
    return GameRegistration.objects.create(
        game=game, user=user, first_name='Имя%d' % number, last_name='Фам%d' % number,
        phone_number='+7922%07d' % number, participation_status='yes', attended=attended,
    )


def image_file(fmt='PNG', size=(40, 30), name='pic'):
    buffer = io.BytesIO()
    Image.new('RGB', size, 'red').save(buffer, format=fmt)
    return SimpleUploadedFile(
        '%s.%s' % (name, fmt.lower()), buffer.getvalue(), content_type='image/%s' % fmt.lower()
    )


@pytest.fixture
def organizer(db):
    return User.objects.create_superuser('phboss', 'phboss@example.com', 'pass12345')


@pytest.fixture
def game(db):
    return make_game()


def upload(client, game, file, caption=''):
    return client.post(reverse('game_photo_add', args=[game.id]), {'image': file, 'caption': caption})


def test_attended_player_uploads_a_photo(client, game):
    user = make_user()
    register(game, user)
    client.force_login(user)
    upload(client, game, image_file(), caption='  Штурм  ')
    photo = GamePhoto.objects.get()
    assert (photo.uploaded_by, photo.caption) == (user, 'Штурм')
    assert photo.image.name.startswith('game_photos/')
    page = client.get(reverse('game_detail', args=[game.id])).content.decode()
    assert photo.image.url in page and 'Штурм' in page


def test_organizer_uploads_without_registration(client, organizer, game):
    client.force_login(organizer)
    upload(client, game, image_file('JPEG'))
    assert GamePhoto.objects.count() == 1


def test_others_cannot_upload(client, game):
    absent, stranger = make_user(), make_user()
    register(game, absent, attended=False)
    for user in (absent, stranger):
        client.force_login(user)
        assert upload(client, game, image_file()).status_code == 403
    client.logout()
    assert upload(client, game, image_file()).status_code == 302
    assert not GamePhoto.objects.exists()


def test_big_image_is_downscaled(client, organizer, game):
    client.force_login(organizer)
    upload(client, game, image_file('JPEG', size=(3200, 2400)))
    photo = GamePhoto.objects.get()
    with Image.open(photo.image.path) as saved:
        assert max(saved.size) == 1600


def test_exif_is_stripped(client, organizer, game):
    buffer = io.BytesIO()
    image = Image.new('RGB', (50, 50), 'blue')
    exif = Image.Exif()
    exif[0x010F] = 'SecretCamera'
    image.save(buffer, format='JPEG', exif=exif)
    client.force_login(organizer)
    upload(client, game, SimpleUploadedFile('a.jpg', buffer.getvalue(), content_type='image/jpeg'))
    with Image.open(GamePhoto.objects.get().image.path) as saved:
        assert 0x010F not in saved.getexif()


@pytest.mark.parametrize('make_file', [
    lambda: SimpleUploadedFile('a.png', b'not an image', content_type='image/png'),
    lambda: SimpleUploadedFile('a.jpg', b'', content_type='image/jpeg'),
    lambda: image_file('GIF'),
    lambda: image_file('BMP'),
])
def test_bad_files_are_refused(client, organizer, game, make_file):
    client.force_login(organizer)
    upload(client, game, make_file())
    assert not GamePhoto.objects.exists()


def test_missing_file_is_refused(client, organizer, game):
    client.force_login(organizer)
    client.post(reverse('game_photo_add', args=[game.id]), {'caption': 'x'})
    assert not GamePhoto.objects.exists()


def test_too_large_file_is_refused(client, organizer, game, monkeypatch):
    monkeypatch.setattr('main.views.PHOTO_MAX_BYTES', 10)
    client.force_login(organizer)
    upload(client, game, image_file())
    assert not GamePhoto.objects.exists()


def test_per_user_limit(client, organizer, game, monkeypatch):
    monkeypatch.setattr('main.views.PHOTOS_PER_USER', 2)
    client.force_login(organizer)
    for _ in range(3):
        upload(client, game, image_file())
    assert GamePhoto.objects.count() == 2


def test_delete_rules_and_file_removal(client, organizer, game):
    author, stranger = make_user(), make_user()
    register(game, author)
    client.force_login(author)
    upload(client, game, image_file())
    photo = GamePhoto.objects.get()
    path = photo.image.path
    url = reverse('game_photo_delete', args=[photo.id])

    client.force_login(stranger)
    assert client.post(url).status_code == 403
    client.force_login(author)
    assert client.get(url).status_code == 405
    client.post(url)
    assert not GamePhoto.objects.exists()
    import os
    assert not os.path.exists(path)


def test_organizer_deletes_any_photo(client, organizer, game):
    user = make_user()
    register(game, user)
    client.force_login(user)
    upload(client, game, image_file())
    client.force_login(organizer)
    client.post(reverse('game_photo_delete', args=[GamePhoto.objects.get().id]))
    assert not GamePhoto.objects.exists()


def test_upload_form_visibility(client, game):
    user = make_user()
    url = reverse('game_photo_add', args=[game.id])
    assert url not in client.get(reverse('game_detail', args=[game.id])).content.decode()
    register(game, user)
    client.force_login(user)
    assert url in client.get(reverse('game_detail', args=[game.id])).content.decode()
