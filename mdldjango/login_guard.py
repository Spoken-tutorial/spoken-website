"""Wrong passwords on the participant login: a small sum after 3 of them, 30 minutes of rest after 10.

The accounts and passwords are those of the online test site (Moodle), which locks an account after 10 wrong passwords, too.
Without a limit here the passwords could be guessed on this page instead.

The numbers are kept in memcached for 30 minutes. When it does not run, the login works without sum and limit.
"""
import hashlib
import random

from django.core.cache import cache
from pymemcache.exceptions import MemcacheError

from .models import MdlUser

PERIOD = 30 * 60                # seconds, counted from the first wrong password
SUM_AFTER = 3                   # wrong passwords for one account
REST_AFTER = 10
SUM_AFTER_FROM_ADDRESS = 150    # wrong passwords from one address: somebody tries many accounts. A college has one address for all (up to 92 on 29 Dec 2026).


def _account_key(email):
    """The database finds an account also with capital letters, accents or spaces at the end. They must not count anew."""
    account = MdlUser.objects.filter(email=email).values_list('id', flat=True).first()
    return 'login:account:%s' % (account or hashlib.sha256(email.strip().lower().encode()).hexdigest())


def _address_key(request):
    return 'login:address:%s' % request.META.get('REMOTE_ADDR', '')


def _count(key):
    cache.add(key, 0, PERIOD)
    try:
        cache.incr(key)
    except (ValueError, MemcacheError, OSError):
        pass


def wrong_password(request, email):
    account = _account_key(email)
    _count(account)
    _count(_address_key(request))
    if cache.get(account, 0) >= REST_AFTER:
        cache.set(account + ':rest', 1, PERIOD)


def forget(email):
    """After a login, and when the account got a new password"""
    account = _account_key(email)
    cache.delete(account)
    cache.delete(account + ':rest')


def must_rest(email):
    return bool(cache.get(_account_key(email) + ':rest'))


def needs_sum(request, email):
    return (bool(email) and cache.get(_account_key(email), 0) >= SUM_AFTER) or cache.get(_address_key(request), 0) >= SUM_AFTER_FROM_ADDRESS


def sum_text(request):
    """The sum for the page. It stays the same until it is answered, so that a second tab or the back button does no harm."""
    if 'login_sum' not in request.session:
        a, b = sorted((random.randint(2, 15), random.randint(2, 9)), reverse=True)
        request.session['login_sum'] = [a, random.choice('+-') if a > b else '+', b]
    return '%d %s %d' % tuple(request.session['login_sum'])


def sum_is_right(request):
    """Every sum can be answered once."""
    a, sign, b = request.session.pop('login_sum', (0, '', 0))
    return bool(sign) and request.POST.get('sum', '').strip() == str(a + b if sign == '+' else a - b)
