from django.db.models import Avg, Count, Prefetch
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets

from main.catalog_filters import GAME_SORTS, PRODUCT_SORTS, filter_section
from main.models import (
    AirsoftEquipment,
    AirsoftGame,
    GameRegistration,
    Gun,
    GunAccessory,
    GunModule,
    News,
)

from .serializers import (
    AccessorySerializer,
    EquipmentSerializer,
    GameDetailSerializer,
    GameListSerializer,
    GunSerializer,
    ModuleSerializer,
    NewsSerializer,
)

FILTER_PARAMETERS = [
    OpenApiParameter('q', OpenApiTypes.STR, description='Search text'),
    OpenApiParameter('min_price', OpenApiTypes.NUMBER, description='Minimum price'),
    OpenApiParameter('max_price', OpenApiTypes.NUMBER, description='Maximum price'),
]
PRODUCT_PARAMETERS = FILTER_PARAMETERS + [
    OpenApiParameter('in_stock', OpenApiTypes.STR, enum=['1'], description='1 = only items in stock'),
    OpenApiParameter('sort', OpenApiTypes.STR, enum=list(PRODUCT_SORTS), description='Sort order'),
]
GAME_PARAMETERS = FILTER_PARAMETERS + [
    OpenApiParameter('upcoming', OpenApiTypes.STR, enum=['1'], description='1 = games from today on'),
    OpenApiParameter('sort', OpenApiTypes.STR, enum=list(GAME_SORTS), description='Sort order'),
]


class CatalogFilterMixin:
    """List filtering with the same rules (and parameter names) as the site catalog."""

    search_fields = ['name']
    sorts = PRODUCT_SORTS
    has_stock = True
    is_games = False

    def filter_queryset(self, queryset):
        if self.action != 'list':
            return queryset
        queryset, _state = filter_section(
            queryset, self.request.query_params, self.search_fields, self.sorts,
            has_stock=self.has_stock, is_games=self.is_games,
        )
        return queryset


@extend_schema_view(
    list=extend_schema(summary='News', description='Published news, newest first.'),
    retrieve=extend_schema(summary='One news item'),
)
class NewsViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NewsSerializer

    def get_queryset(self):
        return News.objects.filter(is_published=True).select_related('author')


@extend_schema_view(
    list=extend_schema(summary='Games', parameters=GAME_PARAMETERS,
                       description='Active games with free places and the average rating.'),
    retrieve=extend_schema(summary='One game',
                           description='Adds the description, the report, photos and, once the '
                                       'organizer has published them, the teams.'),
)
class GameViewSet(CatalogFilterMixin, viewsets.ReadOnlyModelViewSet):
    search_fields = ['name', 'location', 'description']
    sorts = GAME_SORTS
    has_stock = False
    is_games = True

    def get_serializer_class(self):
        return GameDetailSerializer if self.action == 'retrieve' else GameListSerializer

    def get_queryset(self):
        queryset = AirsoftGame.objects.filter(is_active=True).annotate(
            rating_avg=Avg('ratings__value'), rating_total=Count('ratings', distinct=True),
        ).order_by('date', 'name', 'id')  # explicit: aggregation drops the model ordering
        if self.action == 'retrieve':
            members = GameRegistration.objects.filter(
                participation_status='yes', is_waitlisted=False
            ).order_by('last_name', 'first_name')
            queryset = queryset.prefetch_related(
                'photos', Prefetch('teams__members', queryset=members)
            )
        return queryset


class ProductViewSet(CatalogFilterMixin, viewsets.ReadOnlyModelViewSet):
    search_fields = ['name', 'description']


@extend_schema_view(
    list=extend_schema(summary='Guns', parameters=PRODUCT_PARAMETERS),
    retrieve=extend_schema(summary='One gun'),
)
class GunViewSet(ProductViewSet):
    queryset = Gun.objects.order_by('name', 'id')
    serializer_class = GunSerializer
    search_fields = ['name', 'model', 'brand', 'description']


@extend_schema_view(
    list=extend_schema(summary='Airsoft equipment', parameters=PRODUCT_PARAMETERS),
    retrieve=extend_schema(summary='One equipment item'),
)
class EquipmentViewSet(ProductViewSet):
    queryset = AirsoftEquipment.objects.order_by('name', 'id')
    serializer_class = EquipmentSerializer


@extend_schema_view(
    list=extend_schema(summary='Gun accessories', parameters=PRODUCT_PARAMETERS),
    retrieve=extend_schema(summary='One accessory'),
)
class AccessoryViewSet(ProductViewSet):
    queryset = GunAccessory.objects.order_by('name', 'id')
    serializer_class = AccessorySerializer


@extend_schema_view(
    list=extend_schema(summary='3D-printed modules', parameters=PRODUCT_PARAMETERS),
    retrieve=extend_schema(summary='One module'),
)
class ModuleViewSet(ProductViewSet):
    queryset = GunModule.objects.order_by('name', 'id')
    serializer_class = ModuleSerializer
