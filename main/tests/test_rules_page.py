import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db

EYE_RULE = {
    'ru': 'Защита глаз обязательна.',
    'en': 'Eye protection is mandatory.',
    'ja': '目の保護は必須です。',
}


@pytest.mark.parametrize('code', ['ru', 'en', 'ja'])
def test_rules_page_has_safety_rules_in_every_language(client, code):
    response = client.get(reverse('rules'), headers={'accept-language': code})
    assert response.status_code == 200
    assert EYE_RULE[code] in response.content.decode()


def test_rules_page_has_no_leftover_blog_text(client):
    content = client.get(reverse('rules')).content.decode()
    assert 'Блогикум' not in content
