import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_footer_links_and_contacts(client, settings):
    settings.CONTACT_EMAIL = 'hello@example.com'
    settings.CONTACT_TELEGRAM = '@sz_team'
    html = client.get(reverse('home')).content.decode()
    assert reverse('games_calendar') in html
    assert reverse('about') in html
    assert reverse('register') in html
    assert 'href="mailto:hello@example.com"' in html
    assert 'href="https://t.me/sz_team"' in html


@pytest.mark.django_db
def test_footer_hides_empty_contacts(client, settings):
    settings.CONTACT_EMAIL = ''
    settings.CONTACT_TELEGRAM = ''
    html = client.get(reverse('home')).content.decode()
    assert 'mailto:' not in html
    assert 't.me/' not in html


def test_no_known_typos_left_in_sources():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    bad = ('Страйбольн', 'страйбольн', 'Страйкбольные привода', 'Cамовыражение',
           'Собираемся играем', 'Так же планируется')
    for path in list(root.glob('main/*.py')) + list(root.glob('main/templates/**/*.html')):
        text = path.read_text(encoding='utf8')
        for word in bad:
            assert word not in text, f'{word!r} found in {path.name}'
