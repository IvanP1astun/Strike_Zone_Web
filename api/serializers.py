from typing import Optional

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from main.models import (
    AirsoftEquipment,
    AirsoftGame,
    Gun,
    GunAccessory,
    GunModule,
    GameTeam,
    News,
)


class NewsSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source='author.username', read_only=True, allow_null=True)

    class Meta:
        model = News
        fields = ['id', 'title', 'content', 'author', 'image', 'created_at', 'updated_at']


class GameListSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    places_left = serializers.IntegerField(read_only=True)
    is_full = serializers.BooleanField(read_only=True)
    rating_average = serializers.SerializerMethodField()
    rating_count = serializers.SerializerMethodField()

    class Meta:
        model = AirsoftGame
        fields = [
            'id', 'name', 'date', 'location', 'latitude', 'longitude', 'price',
            'status', 'status_display', 'max_players', 'registered_players',
            'places_left', 'is_full', 'image', 'rating_average', 'rating_count',
        ]

    def get_rating_average(self, game) -> Optional[float]:
        value = getattr(game, 'rating_avg', None)
        return round(value, 1) if value is not None else None

    def get_rating_count(self, game) -> int:
        return getattr(game, 'rating_total', 0)


class TeamSerializer(serializers.ModelSerializer):
    members = serializers.SerializerMethodField()

    class Meta:
        model = GameTeam
        fields = ['id', 'name', 'color', 'members']

    def get_members(self, team) -> list[str]:
        # Only a call sign (or the first name): the API does not expose phone numbers or surnames.
        return [
            member.callsign or member.first_name
            for member in team.members.all()
            if member.participation_status == 'yes' and not member.is_waitlisted
        ]


class PhotoSerializer(serializers.Serializer):
    """Shape of a photo in the game detail (used for the API documentation)."""

    url = serializers.URLField()
    caption = serializers.CharField()


class GameDetailSerializer(GameListSerializer):
    teams = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()

    class Meta(GameListSerializer.Meta):
        fields = GameListSerializer.Meta.fields + ['description', 'report', 'teams', 'photos']

    @extend_schema_field(TeamSerializer(many=True))
    def get_teams(self, game):
        """Teams are shown only after the organizer has published them."""
        if not game.teams_published:
            return []
        teams = [team for team in game.teams.all() if team.members.all()]
        return TeamSerializer(teams, many=True, context=self.context).data

    @extend_schema_field(PhotoSerializer(many=True))
    def get_photos(self, game):
        request = self.context.get('request')
        photos = []
        for photo in game.photos.all():
            url = photo.image.url
            photos.append({
                'url': request.build_absolute_uri(url) if request else url,
                'caption': photo.caption,
            })
        return photos


class ProductSerializer(serializers.ModelSerializer):
    """Common fields of every catalog item."""

    class Meta:
        fields = ['id', 'name', 'description', 'price', 'in_stock', 'image']


class GunSerializer(ProductSerializer):
    class Meta(ProductSerializer.Meta):
        model = Gun
        fields = ProductSerializer.Meta.fields + ['model', 'brand']


class EquipmentSerializer(ProductSerializer):
    class Meta(ProductSerializer.Meta):
        model = AirsoftEquipment
        fields = ProductSerializer.Meta.fields + ['category']


class AccessorySerializer(ProductSerializer):
    class Meta(ProductSerializer.Meta):
        model = GunAccessory
        fields = ProductSerializer.Meta.fields + ['type']


class ModuleSerializer(ProductSerializer):
    class Meta(ProductSerializer.Meta):
        model = GunModule
        fields = ProductSerializer.Meta.fields + ['material', 'file_url']
