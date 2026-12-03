from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.include_root_view = False
router.register('games', views.GameViewSet, basename='api-game')
router.register('news', views.NewsViewSet, basename='api-news')
router.register('guns', views.GunViewSet, basename='api-gun')
router.register('equipment', views.EquipmentViewSet, basename='api-equipment')
router.register('accessories', views.AccessoryViewSet, basename='api-accessory')
router.register('modules', views.ModuleViewSet, basename='api-module')

urlpatterns = [
    path('schema/', SpectacularAPIView.as_view(), name='api-schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='api-schema'), name='api-docs'),
    path('', include(router.urls)),
]
