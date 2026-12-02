from django.urls import path
from . import views


urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("health/", views.health, name="health"),
    path("manifest.webmanifest", views.pwa_manifest, name="pwa_manifest"),
    path("sw.js", views.service_worker, name="service_worker"),
    path("offline/", views.offline, name="offline"),
    # ===== АВТОРИЗАЦИЯ =====
    path("register/", views.register, name="register"),
    path("login/", views.CustomLoginView.as_view(), name="login"),
    path("logout/", views.CustomLogoutView.as_view(), name="logout"),
    path("profile/", views.profile, name="profile"),
    # ===== КАТАЛОГ =====
    path("catalog/", views.catalog, name="catalog"),
    path("catalog/<int:pk>/", views.catalog_detail, name="catalog_detail"),
    # Разделы каталога
    path("catalog/games/", views.catalog_games, name="catalog_games"),
    path('catalog/games/create/', views.game_create, name='game_create'),
    path("catalog/games/<int:game_id>/", views.game_detail, name="game_detail"),
    path("catalog/games/<int:game_id>/ics/", views.game_ics, name="game_ics"),
    path("catalog/games/<int:game_id>/attendance/", views.game_attendance, name="game_attendance"),
    path("catalog/games/<int:game_id>/teams/", views.game_teams, name="game_teams"),
    path("catalog/games/<int:game_id>/report/", views.game_report, name="game_report"),
    path("catalog/games/<int:game_id>/comment/", views.game_comment_add, name="game_comment_add"),
    path("catalog/comments/<int:comment_id>/delete/", views.game_comment_delete, name="game_comment_delete"),
    path("catalog/games/<int:game_id>/rate/", views.game_rate, name="game_rate"),
    path("catalog/games/<int:game_id>/photos/", views.game_photo_add, name="game_photo_add"),
    path("catalog/photos/<int:photo_id>/delete/", views.game_photo_delete, name="game_photo_delete"),
    path("calendar/", views.games_calendar, name="games_calendar"),
    path("favorites/", views.favorites, name="favorites"),
    path("gear/", views.gear, name="gear"),
    path("favorites/toggle/<str:kind>/<int:pk>/", views.favorite_toggle, name="favorite_toggle"),
    path("profile/notifications/", views.notification_settings, name="notification_settings"),
    path("profile/telegram/connect/", views.telegram_connect, name="telegram_connect"),
    path("profile/telegram/disconnect/", views.telegram_disconnect, name="telegram_disconnect"),
    path("telegram/webhook/", views.telegram_webhook, name="telegram_webhook"),
    path("calendar.ics", views.games_ics_feed, name="games_ics_feed"),
    path(
        "catalog/games/cancel/<int:registration_id>/",
        views.cancel_registration,
        name="cancel_registration",
    ),
    path("catalog/modules/", views.catalog_modules, name="catalog_modules"),
    path("catalog/guns/", views.catalog_guns, name="catalog_guns"),
    path("catalog/accessories/", views.catalog_accessories, name="catalog_accessories"),
    path("catalog/equipment/", views.catalog_equipment, name="catalog_equipment"),
    path("rules/", views.rules, name="rules"),
    path("news/create/", views.NewsCreateView.as_view(), name="news_create"),
]
