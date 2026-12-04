from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView, RetrieveUpdateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from main import user_notifications
from main.forms import GameRegistrationEditForm, GameRegistrationForm
from main.models import AirsoftGame, ChronoMeasurement, GameRegistration, PlayerGear, Profile
from main.views import GEAR_PER_USER

from .account_serializers import (
    GearSerializer,
    MeasurementSerializer,
    MeSerializer,
    RegisterInputSerializer,
    RegisterUpdateSerializer,
    RegistrationSerializer,
)

CLOSED_GAME_STATUSES = ('finished', 'archived')


# --------------------------------------------------------------------- token

class TokenView(ObtainAuthToken):
    """Exchange a username and password for an API token."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    @extend_schema(
        summary='Get an API token',
        description='Send `Authorization: Token <token>` with the requests that need a login. '
                    'The same token is returned on every login until it is revoked.',
        responses=inline_serializer('TokenResponse', {'token': serializers.CharField()}),
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class TokenRevokeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary='Revoke the API token', request=None,
                   responses={204: OpenApiResponse(description='The token was deleted')})
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------------ me

@extend_schema_view(
    get=extend_schema(summary='My profile and statistics'),
    patch=extend_schema(summary='Change my profile and notification settings'),
)
class MeView(RetrieveUpdateAPIView):
    serializer_class = MeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'patch', 'head', 'options']

    def get_object(self):
        profile, _created = Profile.objects.select_related('user').get_or_create(user=self.request.user)
        return profile


@extend_schema(summary='My registrations', description='Newest games first.')
class MyRegistrationsView(ListAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            GameRegistration.objects.filter(user=self.request.user)
            .select_related('game', 'team').order_by('-game__date', '-id')
        )


# -------------------------------------------------------------- registration

def _errors(form):
    return {field: [str(error) for error in errors] for field, errors in form.errors.items()}


class GameRegistrationView(APIView):
    """Register for a game, change or cancel the registration (the site's rules)."""

    permission_classes = [IsAuthenticated]

    def _game(self, pk):
        return get_object_or_404(AirsoftGame, pk=pk, is_active=True)

    def _registration(self, game):
        return GameRegistration.objects.filter(game=game, user=self.request.user).select_related('game', 'team').first()

    @extend_schema(summary='My registration for this game', responses=RegistrationSerializer)
    def get(self, request, pk):
        registration = self._registration(self._game(pk))
        if registration is None:
            return Response({'detail': 'You are not registered for this game.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(RegistrationSerializer(registration).data)

    @extend_schema(
        summary='Register for a game',
        description='When there are no free places the registration goes to the waiting list '
                    '(`is_waitlisted`, `waitlist_position`) and a place is given automatically '
                    'when one is freed. Missing name, phone and call sign are taken from the profile.',
        request=RegisterInputSerializer,
        responses={201: RegistrationSerializer},
    )
    def post(self, request, pk):
        game = self._game(pk)
        if game.status in CLOSED_GAME_STATUSES:
            return Response({'detail': 'This game is already over.'}, status=status.HTTP_409_CONFLICT)
        if self._registration(game) is not None:
            return Response({'detail': 'You are already registered for this game.'}, status=status.HTTP_409_CONFLICT)

        data = RegisterInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        profile = getattr(request.user, 'profile', None)
        defaults = {
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
            'phone_number': getattr(profile, 'phone_number', ''),
            'callsign': getattr(profile, 'callsign', ''),
        }
        for field, default in defaults.items():
            if not values.get(field):
                values[field] = default
        if not values['phone_number']:
            raise ValidationError({'phone_number': ['A phone number is required (or fill it in the profile).']})

        form = GameRegistrationForm(values, user=request.user, game=game)
        if not form.is_valid():
            raise ValidationError(_errors(form))
        registration = form.save(commit=False)
        registration.game = game
        registration.user = request.user
        registration.save()
        transaction.on_commit(lambda: user_notifications.notify_registration(registration))
        registration.refresh_from_db()
        return Response(RegistrationSerializer(registration).data, status=status.HTTP_201_CREATED)

    @extend_schema(summary='Change my registration', request=RegisterUpdateSerializer,
                   responses=RegistrationSerializer)
    def patch(self, request, pk):
        game = self._game(pk)
        registration = self._registration(game)
        if registration is None:
            return Response({'detail': 'You are not registered for this game.'}, status=status.HTTP_404_NOT_FOUND)
        data = RegisterUpdateSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        values = {
            'participation_status': registration.participation_status,
            'has_car': registration.has_car,
            'has_equipment': registration.has_equipment,
            'comment': registration.comment,
        }
        values.update(data.validated_data)
        previous_status = registration.participation_status
        form = GameRegistrationEditForm(values, instance=registration)
        if not form.is_valid():
            raise ValidationError(_errors(form))
        registration = form.save()
        if registration.participation_status != previous_status:
            transaction.on_commit(lambda: user_notifications.notify_registration(registration))
        registration.refresh_from_db()
        return Response(RegistrationSerializer(registration).data)

    @extend_schema(summary='Cancel my registration',
                   responses={204: OpenApiResponse(description='Cancelled; the first person '
                                                   'on the waiting list gets the place')})
    def delete(self, request, pk):
        game = self._game(pk)
        registration = self._registration(game)
        if registration is None:
            return Response({'detail': 'You are not registered for this game.'}, status=status.HTTP_404_NOT_FOUND)
        if game.status in CLOSED_GAME_STATUSES:
            return Response({'detail': 'This game is already over.'}, status=status.HTTP_409_CONFLICT)
        registration.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------- gear

@extend_schema_view(
    list=extend_schema(summary='My weapons'),
    create=extend_schema(summary='Add a weapon'),
    retrieve=extend_schema(summary='One weapon'),
    partial_update=extend_schema(summary='Change a weapon'),
    update=extend_schema(exclude=True),
    destroy=extend_schema(summary='Delete a weapon with its measurements'),
)
class GearViewSet(viewsets.ModelViewSet):
    serializer_class = GearSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):  # building the API schema, no user
            return PlayerGear.objects.none()
        return PlayerGear.objects.filter(owner=self.request.user).prefetch_related('measurements')

    def perform_create(self, serializer):
        if self.get_queryset().count() >= GEAR_PER_USER:
            raise ValidationError({'detail': 'The gear limit (%d) is reached.' % GEAR_PER_USER})
        serializer.save(owner=self.request.user)

    @extend_schema(
        methods=['GET'], summary='Chronograph measurements of a weapon',
        responses=MeasurementSerializer(many=True),
    )
    @extend_schema(
        methods=['POST'], summary='Add a chronograph measurement',
        description='Energy in joules is calculated: E = m·v²/2.',
        request=MeasurementSerializer, responses={201: MeasurementSerializer},
    )
    @action(detail=True, methods=['get', 'post'], url_path='measurements', pagination_class=None)
    def measurements(self, request, pk=None):
        gear = self.get_object()
        if request.method == 'POST':
            serializer = MeasurementSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            serializer.save(gear=gear)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(MeasurementSerializer(gear.measurements.all(), many=True).data)


@extend_schema_view(destroy=extend_schema(summary='Delete a chronograph measurement'))
class MeasurementViewSet(mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = MeasurementSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):  # building the API schema, no user
            return ChronoMeasurement.objects.none()
        return ChronoMeasurement.objects.filter(gear__owner=self.request.user)
