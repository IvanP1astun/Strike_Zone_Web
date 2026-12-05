from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .notifications import send_admin_email, send_telegram_message

User = get_user_model()


@receiver(post_save, sender=User)
def notify_new_user(sender, instance, created, **kwargs):
    if not created:
        return
    username = instance.username
    email = instance.email or '—'

    def _notify():
        send_admin_email(
            f'Новый пользователь: {username}',
            f'На сайте зарегистрирован новый пользователь.\n\nИмя: {username}\nEmail: {email}\n',
        )
        send_telegram_message(
            f'👤 <b>Новый пользователь!</b>\n\nИмя: {username}\nEmail: {email}'
        )

    transaction.on_commit(_notify)
