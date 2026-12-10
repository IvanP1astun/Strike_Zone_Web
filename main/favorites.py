"""Favorites: which catalog models can be favorited and small helpers."""
from django.contrib.contenttypes.models import ContentType
from django.utils.translation import gettext_lazy as _

from .models import AirsoftEquipment, FavoriteItem, Gun, GunAccessory, GunModule

# URL slug -> (model, section title, icon)
FAVORITE_KINDS = {
    'gun': (Gun, _('Страйкбольные приводы'), '🔫'),
    'accessory': (GunAccessory, _('Аксессуары для приводов'), '🧩'),
    'equipment': (AirsoftEquipment, _('Страйкбольное оборудование'), '🛡️'),
    'module': (GunModule, _('Аксессуары 3D-печати'), '🖨️'),
}


def favorite_ids(user, kind):
    """Primary keys of the products of this kind that the user has favorited."""
    if not user.is_authenticated or kind not in FAVORITE_KINDS:
        return set()
    model = FAVORITE_KINDS[kind][0]
    return set(
        FavoriteItem.objects.filter(
            user=user, content_type=ContentType.objects.get_for_model(model)
        ).values_list('object_id', flat=True)
    )


def toggle_favorite(user, kind, pk):
    """Add the product to favorites or remove it. Returns True if it is now a favorite."""
    model = FAVORITE_KINDS[kind][0]
    content_type = ContentType.objects.get_for_model(model)
    favorite, created = FavoriteItem.objects.get_or_create(
        user=user, content_type=content_type, object_id=pk
    )
    if not created:
        favorite.delete()
    return created
