from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import (
    News,
    Tag,
    Favorite,
    FavoriteItem,
    GameTeam,
    GameComment,
    GameRating,
    GamePhoto,
    PlayerGear,
    ChronoMeasurement,
    Gun,
    Catalog,
    AirsoftGame,
    GunAccessory,
    GunModule,
    AirsoftEquipment,
    Profile,  # ← ДОБАВЛЯЕМ
    GameRegistration,  # ← ДОБАВЛЯЕМ (если есть)
)


admin.site.empty_value_display = _('Не задано')


@admin.register(News)
class NewsAdmin(admin.ModelAdmin):
    list_display = ['title', 'author', 'created_at', 'is_published']
    list_filter = ['is_published', 'created_at', 'author']
    search_fields = ['title', 'content']
    date_hierarchy = 'created_at'
    list_editable = ['is_published']

    def save_model(self, request, obj, form, change):
        if not obj.author_id:
            obj.author = request.user
        super().save_model(request, obj, form, change)


class BaseAdmin(admin.ModelAdmin):
    """Общий интерфейс админ-панели блог."""

    list_editable = ('is_published',)
    list_display = ('id', 'title', 'is_published')
    list_display_links = ('id', 'title')


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'name',
        'slug'
    )
    search_fields = (
        'name',
        'slug',
    )


@admin.register(Gun)
class GunAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'name',
    )
    search_fields = (
        'name',
    )


@admin.register(Catalog)
class CatalogAdmin(admin.ModelAdmin):
    list_display = ['name', 'get_tags']
    list_filter = ['tags']
    search_fields = ['name', 'description']
    filter_horizontal = [
        'tags',
        'guns',
        'airsoft_equipment',
        'airsoft_games',
        'guns_accessories',
        'guns_modules'
    ]

    def get_tags(self, obj):
        """Метод должен быть внутри класса CatalogAdmin"""
        return ", ".join([tag.name for tag in obj.tags.all()])
    get_tags.short_description = _('Теги')


@admin.register(AirsoftGame)
class AirsoftGameAdmin(admin.ModelAdmin):
    list_display = ['name', 'date', 'status', 'is_active', 'created_by']
    list_filter = ['status', 'is_active', 'date']
    search_fields = ['name', 'description', 'location']
    date_hierarchy = 'date'
    # The counter is maintained automatically (confirmed places only).
    readonly_fields = ['registered_players']


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'user',
        'airsoft_gun',
    )
    search_fields = (
        'user__username',
        'user__email',
        'airsoft_gun__name',
    )


@admin.register(AirsoftEquipment)
class AirsoftEquipmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'price', 'in_stock']
    search_fields = ['name']


@admin.register(GunAccessory)
class GunAccessoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'price', 'in_stock']
    search_fields = ['name']


@admin.register(GunModule)
class GunModuleAdmin(admin.ModelAdmin):
    list_display = ['name', 'price', 'in_stock', 'material']
    search_fields = ['name']


# ===== ДОБАВЛЯЕМ РЕГИСТРАЦИЮ PROFILE =====

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'role', 'callsign', 'phone_number', 'birth_date']
    list_filter = ['role']
    search_fields = ['user__username', 'user__first_name', 'user__last_name', 'callsign', 'phone_number']
    readonly_fields = ['created_at', 'updated_at']
    list_editable = ['role']
    fieldsets = (
        (_('Пользователь'), {
            'fields': ('user',)
        }),
        (_('Личная информация'), {
            'fields': ('avatar', 'phone_number', 'birth_date', 'callsign')
        }),
        (_('Права и роли'), {
            'fields': ('role',)
        }),
        (_('Уведомления'), {
            'fields': (
                'notify_email', 'notify_telegram', 'notify_news',
                'notification_language', 'telegram_chat_id',
            )
        }),
        (_('Дополнительно'), {
            'fields': ('bio', 'created_at', 'updated_at')
        }),
    )


# ===== ДОБАВЛЯЕМ РЕГИСТРАЦИЮ GAME REGISTRATION =====

@admin.register(GameRegistration)
class GameRegistrationAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'game', 'participation_status', 'attended', 'is_waitlisted', 'has_car', 'registered_at']
    list_filter = ['participation_status', 'attended', 'is_waitlisted', 'has_car', 'has_equipment']
    search_fields = ['first_name', 'last_name', 'phone_number', 'callsign', 'game__name']
    readonly_fields = ['registered_at', 'updated_at']


@admin.register(FavoriteItem)
class FavoriteItemAdmin(admin.ModelAdmin):
    list_display = ['user', 'item', 'content_type', 'created_at']
    list_filter = ['content_type']
    search_fields = ['user__username']


@admin.register(GameTeam)
class GameTeamAdmin(admin.ModelAdmin):
    list_display = ['name', 'game', 'color']
    list_filter = ['color']
    search_fields = ['name', 'game__name']


@admin.register(GameComment)
class GameCommentAdmin(admin.ModelAdmin):
    list_display = ['game', 'user', 'created_at']
    search_fields = ['text', 'user__username', 'game__name']


@admin.register(GameRating)
class GameRatingAdmin(admin.ModelAdmin):
    list_display = ['game', 'user', 'value']
    list_filter = ['value']


@admin.register(GamePhoto)
class GamePhotoAdmin(admin.ModelAdmin):
    list_display = ['game', 'uploaded_by', 'caption', 'created_at']
    search_fields = ['caption', 'game__name', 'uploaded_by__username']


class ChronoMeasurementInline(admin.TabularInline):
    model = ChronoMeasurement
    extra = 0


@admin.register(PlayerGear)
class PlayerGearAdmin(admin.ModelAdmin):
    list_display = ['name', 'owner', 'kind']
    list_filter = ['kind']
    search_fields = ['name', 'owner__username']
    inlines = [ChronoMeasurementInline]


# ===== PROFILE ПРЯМО В КАРТОЧКЕ ПОЛЬЗОВАТЕЛЯ =====

class ProfileInline(admin.StackedInline):
    """Позывной, роль и каналы уведомлений редактируются вместе с пользователем."""

    model = Profile
    can_delete = False
    max_num = 1
    extra = 1
    exclude = ['telegram_link_token']
    readonly_fields = ['created_at', 'updated_at']


User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = [ProfileInline]
    list_display = BaseUserAdmin.list_display + ('callsign',)
    list_select_related = ('profile',)

    @admin.display(description=_('Позывной'))
    def callsign(self, obj):
        profile = getattr(obj, 'profile', None)
        return profile.callsign if profile else ''
