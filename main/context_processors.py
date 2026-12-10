from django.conf import settings


def site_contacts(request):
    """Contacts shown in the footer (CONTACT_EMAIL / CONTACT_TELEGRAM in .env)."""
    telegram = (settings.CONTACT_TELEGRAM or '').lstrip('@')
    return {
        'contact_email': settings.CONTACT_EMAIL,
        'contact_telegram': telegram,
    }
