from typing import Optional

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from main.models import (
    ChronoMeasurement,
    GameRegistration,
    PlayerGear,
    Profile,
)
from main.stats import player_stats


class StatsSerializer(serializers.Serializer):
    """Shape of the player statistics (documentation only)."""

    played = serializers.IntegerField()
    missed = serializers.IntegerField()
    attendance_rate = serializers.IntegerField(allow_null=True)
    upcoming = serializers.IntegerField()
    first_game = serializers.DateField(allow_null=True)
    last_game = serializers.DateField(allow_null=True)
    badges = serializers.ListField(child=serializers.DictField())
    next_badge = serializers.DictField(allow_null=True)


class MeSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    first_name = serializers.CharField(source='user.first_name', required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(source='user.last_name', required=False, allow_blank=True, max_length=150)
    notification_language = serializers.ChoiceField(choices=[code for code, _name in settings.LANGUAGES])
    stats = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            'username', 'email', 'first_name', 'last_name', 'callsign', 'phone_number',
            'role', 'notify_email', 'notify_telegram', 'notify_news',
            'notification_language', 'stats',
        ]
        read_only_fields = ['role']

    @extend_schema_field(StatsSerializer)
    def get_stats(self, profile):
        return StatsSerializer(player_stats(profile.user)).data

    def update(self, profile, validated_data):
        user_data = validated_data.pop('user', {})
        if user_data:
            for field, value in user_data.items():
                setattr(profile.user, field, value)
            profile.user.save(update_fields=list(user_data))
        return super().update(profile, validated_data)


class RegistrationSerializer(serializers.ModelSerializer):
    game_id = serializers.IntegerField(read_only=True)
    game_name = serializers.CharField(source='game.name', read_only=True)
    game_date = serializers.DateField(source='game.date', read_only=True)
    waitlist_position = serializers.SerializerMethodField()
    team = serializers.SerializerMethodField()

    class Meta:
        model = GameRegistration
        fields = [
            'id', 'game_id', 'game_name', 'game_date', 'participation_status',
            'is_waitlisted', 'waitlist_position', 'team', 'attended',
            'has_car', 'has_equipment', 'callsign', 'comment', 'registered_at',
        ]

    def get_waitlist_position(self, registration) -> Optional[int]:
        return registration.waitlist_position

    def get_team(self, registration) -> Optional[str]:
        """The team is shown only after the organizer has published the teams."""
        team = registration.team
        if team is not None and registration.game.teams_published:
            return team.name
        return None


class RegisterInputSerializer(serializers.Serializer):
    """Fields accepted when registering for a game (the same rules as the site form)."""

    participation_status = serializers.ChoiceField(
        choices=[value for value, _label in GameRegistration.STATUS_CHOICES], default='yes',
    )
    has_car = serializers.BooleanField(default=False)
    has_equipment = serializers.ChoiceField(
        choices=[value for value, _label in GameRegistration.EQUIPMENT_CHOICES], default='no',
    )
    comment = serializers.CharField(allow_blank=True, default='')
    phone_number = serializers.CharField(max_length=20, required=False, allow_blank=True)
    callsign = serializers.CharField(max_length=100, required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True)


class RegisterUpdateSerializer(serializers.Serializer):
    """Fields that can be changed in an existing registration."""

    participation_status = serializers.ChoiceField(
        choices=[value for value, _label in GameRegistration.STATUS_CHOICES], required=False,
    )
    has_car = serializers.BooleanField(required=False)
    has_equipment = serializers.ChoiceField(
        choices=[value for value, _label in GameRegistration.EQUIPMENT_CHOICES], required=False,
    )
    comment = serializers.CharField(allow_blank=True, required=False)


class MeasurementSerializer(serializers.ModelSerializer):
    energy_joules = serializers.DecimalField(max_digits=6, decimal_places=2, read_only=True)
    velocity_fps = serializers.IntegerField(read_only=True)

    class Meta:
        model = ChronoMeasurement
        fields = [
            'id', 'velocity_ms', 'bb_weight_g', 'measured_at', 'note',
            'energy_joules', 'velocity_fps',
        ]

    def validate_measured_at(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError('The measurement date cannot be in the future.')
        return value


class GearSerializer(serializers.ModelSerializer):
    last_measurement = serializers.SerializerMethodField()

    class Meta:
        model = PlayerGear
        fields = ['id', 'name', 'kind', 'notes', 'created_at', 'last_measurement']
        read_only_fields = ['created_at']

    @extend_schema_field(MeasurementSerializer(allow_null=True))
    def get_last_measurement(self, gear):
        last = gear.measurements.all()[0] if gear.measurements.all() else None
        return MeasurementSerializer(last).data if last else None
