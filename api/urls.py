from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from . import account_views, views

router = DefaultRouter()
router.include_root_view = False
router.register('games', views.GameViewSet, basename='api-game')
router.register('news', views.NewsViewSet, basename='api-news')
router.register('guns', views.GunViewSet, basename='api-gun')
router.register('equipment', views.EquipmentViewSet, basename='api-equipment')
router.register('accessories', views.AccessoryViewSet, basename='api-accessory')
router.register('modules', views.ModuleViewSet, basename='api-module')
router.register('me/gear', account_views.GearViewSet, basename='api-gear')
router.register('me/measurements', account_views.MeasurementViewSet, basename='api-measurement')

urlpatterns = [
    path('schema/', SpectacularAPIView.as_view(), name='api-schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='api-schema'), name='api-docs'),
    path('auth/token/', account_views.TokenView.as_view(), name='api-token'),
    path('auth/token/revoke/', account_views.TokenRevokeView.as_view(), name='api-token-revoke'),
    path('me/', account_views.MeView.as_view(), name='api-me'),
    path('me/registrations/', account_views.MyRegistrationsView.as_view(), name='api-my-registrations'),
    path('games/<int:pk>/register/', account_views.GameRegistrationView.as_view(), name='api-game-register'),
    path('', include(router.urls)),
]
