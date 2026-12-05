import pytest
from django.contrib.auth import get_user_model
from django.core import mail

User = get_user_model()


@pytest.mark.django_db
def test_new_user_emails_administrators(settings, django_capture_on_commit_callbacks):
    settings.ADMIN_NOTIFY_EMAILS = ['owner@example.com', 'second@example.com']
    settings.TELEGRAM_BOT_TOKEN = ''
    settings.TELEGRAM_CHAT_ID = ''
    with django_capture_on_commit_callbacks(execute=True):
        User.objects.create_user('newbie', 'newbie@example.com', 'pw-12345-xyz')
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ['owner@example.com', 'second@example.com']
    assert 'newbie' in message.subject
    assert 'newbie@example.com' in message.body


@pytest.mark.django_db
def test_no_email_without_recipients(settings, django_capture_on_commit_callbacks):
    settings.ADMIN_NOTIFY_EMAILS = []
    settings.TELEGRAM_BOT_TOKEN = ''
    settings.TELEGRAM_CHAT_ID = ''
    with django_capture_on_commit_callbacks(execute=True):
        User.objects.create_user('quiet', 'quiet@example.com', 'pw-12345-xyz')
    assert mail.outbox == []


@pytest.mark.django_db
def test_only_creation_triggers_email(settings, django_capture_on_commit_callbacks):
    settings.ADMIN_NOTIFY_EMAILS = ['owner@example.com']
    settings.TELEGRAM_BOT_TOKEN = ''
    settings.TELEGRAM_CHAT_ID = ''
    with django_capture_on_commit_callbacks(execute=True):
        user = User.objects.create_user('once', 'once@example.com', 'pw-12345-xyz')
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        user.first_name = 'Changed'
        user.save()
    assert mail.outbox == []


@pytest.mark.django_db
def test_smtp_failure_does_not_break_registration(settings, monkeypatch,
                                                  django_capture_on_commit_callbacks):
    settings.ADMIN_NOTIFY_EMAILS = ['owner@example.com']
    settings.TELEGRAM_BOT_TOKEN = ''
    settings.TELEGRAM_CHAT_ID = ''

    def boom(*args, **kwargs):
        raise OSError('smtp down')

    monkeypatch.setattr('main.notifications.send_mail', boom)
    with django_capture_on_commit_callbacks(execute=True):
        User.objects.create_user('safe', 'safe@example.com', 'pw-12345-xyz')
    assert User.objects.filter(username='safe').exists()
