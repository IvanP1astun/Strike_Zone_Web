"""News subscription: notifications when a news item is published."""
import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse

from main.models import News, Profile

pytestmark = pytest.mark.django_db
User = get_user_model()


def make_user(name, notify_news=True, **profile):
    user = User.objects.create_user(name, '%s@example.com' % name, 'pass12345')
    Profile.objects.update_or_create(user=user, defaults={'notify_news': notify_news, **profile})
    return user


@pytest.fixture
def author(db):
    return make_user('editor', notify_news=True, notify_email=True)


def publish(author, capture, **extra):
    with capture(execute=True):
        return News.objects.create(
            title=extra.pop('title', 'Новый сезон'),
            content=extra.pop('content', 'Открываем сезон 2027'), author=author, **extra,
        )


def test_subscribers_get_the_news(author, django_capture_on_commit_callbacks):
    subscriber = make_user('fan')
    make_user('quiet', notify_news=False)
    publish(author, django_capture_on_commit_callbacks)
    assert [m.to for m in mail.outbox] == [[subscriber.email]]
    assert 'Новый сезон' in mail.outbox[0].subject
    assert 'Открываем сезон 2027' in mail.outbox[0].body


def test_author_is_not_notified_about_own_news(author, django_capture_on_commit_callbacks):
    publish(author, django_capture_on_commit_callbacks)
    assert mail.outbox == []


def test_subscriber_with_email_disabled_is_skipped(author, django_capture_on_commit_callbacks):
    make_user('nomail', notify_email=False, notify_telegram=False)
    publish(author, django_capture_on_commit_callbacks)
    assert mail.outbox == []


def test_draft_is_not_sent_until_published(author, django_capture_on_commit_callbacks):
    make_user('fan')
    news = publish(author, django_capture_on_commit_callbacks, is_published=False)
    assert mail.outbox == []
    news.is_published = True
    with django_capture_on_commit_callbacks(execute=True):
        news.save()
    assert len(mail.outbox) == 1


def test_news_is_announced_only_once(author, django_capture_on_commit_callbacks):
    make_user('fan')
    news = publish(author, django_capture_on_commit_callbacks)
    news.is_published = False
    news.save()
    news.is_published = True
    with django_capture_on_commit_callbacks(execute=True):
        news.title = 'Правка'
        news.save()
    assert len(mail.outbox) == 1


def test_long_text_is_shortened(author, django_capture_on_commit_callbacks):
    make_user('fan')
    publish(author, django_capture_on_commit_callbacks, content='слово ' * 200)
    assert mail.outbox[0].body.count('слово') < 40
    assert '…' in mail.outbox[0].body


def test_inactive_users_are_skipped(author, django_capture_on_commit_callbacks):
    fan = make_user('gone')
    fan.is_active = False
    fan.save()
    publish(author, django_capture_on_commit_callbacks)
    assert mail.outbox == []


def test_unknown_news_id_is_harmless():
    from main import user_notifications
    assert user_notifications.notify_news_published(999999) == 0


def test_subscription_is_off_by_default(db):
    user = User.objects.create_user('fresh', 'f@example.com', 'pass12345')
    profile, _ = Profile.objects.get_or_create(user=user)
    assert profile.notify_news is False


def test_user_subscribes_in_profile(client, db):
    user = User.objects.create_user('sub', 's@example.com', 'pass12345')
    client.force_login(user)
    client.post(reverse('notification_settings'), {
        'notify_email': 'on', 'notify_news': 'on', 'notification_language': 'ru',
    })
    assert Profile.objects.get(user=user).notify_news is True
    client.post(reverse('notification_settings'), {
        'notify_email': 'on', 'notification_language': 'ru',
    })
    assert Profile.objects.get(user=user).notify_news is False
    assert 'notify_news' in client.get(reverse('profile')).content.decode()
