"""Search, filters and sorting for the catalog sections (GET parameters)."""
from decimal import Decimal, InvalidOperation
from functools import reduce
from operator import or_

from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

MAX_QUERY_LENGTH = 100
MAX_PRICE = Decimal('99999999')  # fits DecimalField(max_digits=10, decimal_places=2)

# sort key -> (label, ordering)
PRODUCT_SORTS = {
    'name': (_('По названию'), ['name']),
    'price_asc': (_('Сначала дешевле'), [F('price').asc(nulls_last=True), 'name']),
    'price_desc': (_('Сначала дороже'), [F('price').desc(nulls_last=True), 'name']),
}
GAME_SORTS = {
    'date': (_('Ближайшие'), ['date', 'name']),
    'date_desc': (_('Сначала поздние'), ['-date', 'name']),
    'price_asc': (_('Сначала дешевле'), [F('price').asc(nulls_last=True), 'date']),
    'price_desc': (_('Сначала дороже'), [F('price').desc(nulls_last=True), 'date']),
}


def _price(value):
    """A non-negative price from a GET parameter, or None if it is not usable."""
    try:
        number = Decimal((value or '').strip().replace(',', '.'))
    except InvalidOperation:
        return None
    if not number.is_finite() or number < 0 or number > MAX_PRICE:
        return None
    return number


def filter_section(queryset, params, search_fields, sorts, has_stock=False, is_games=False):
    """Apply the filters from `params` (request.GET) to a section queryset.

    Returns (queryset, state) where state holds the cleaned values for the form.
    Unknown or broken values are ignored instead of raising errors.
    """
    query = (params.get('q') or '').strip()[:MAX_QUERY_LENGTH]
    if query:
        queryset = queryset.filter(
            reduce(or_, (Q(**{field + '__icontains': query}) for field in search_fields))
        )

    in_stock = has_stock and params.get('in_stock') == '1'
    if in_stock:
        queryset = queryset.filter(in_stock=True)

    upcoming = is_games and params.get('upcoming') == '1'
    if upcoming:
        queryset = queryset.filter(date__gte=timezone.localdate())

    min_price, max_price = _price(params.get('min_price')), _price(params.get('max_price'))
    if min_price is not None:
        queryset = queryset.filter(price__gte=min_price)
    if max_price is not None:
        queryset = queryset.filter(price__lte=max_price)

    sort = params.get('sort') if params.get('sort') in sorts else ''
    if sort:
        queryset = queryset.order_by(*sorts[sort][1])

    state = {
        'q': query,
        'in_stock': in_stock,
        'upcoming': upcoming,
        'min_price': params.get('min_price', '') if min_price is not None else '',
        'max_price': params.get('max_price', '') if max_price is not None else '',
        'sort': sort,
    }
    state['active'] = any(
        [query, in_stock, upcoming, min_price is not None, max_price is not None, sort]
    )
    return queryset, state
