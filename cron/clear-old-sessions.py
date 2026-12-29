"""Deletes expired logins from the table django_session, in small steps: "manage.py clearsessions" would do it all at once and hold up
the database and its copy on the other server."""
import os
import sys
import time

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DJANGO_SETTINGS_MODULE"] = "spoken.settings"
import django
django.setup()

from django.db import connection
from django.utils import timezone

STEP = 2000
now = timezone.now()
total = 0
with connection.cursor() as cursor:
    while True:
        cursor.execute("SELECT session_key FROM django_session WHERE expire_date < %s ORDER BY expire_date LIMIT %s", [now, STEP])
        keys = [row[0] for row in cursor.fetchall()]
        if not keys:
            break
        cursor.execute("DELETE FROM django_session WHERE session_key IN (%s)" % ",".join(["%s"] * len(keys)), keys)
        total += len(keys)
        time.sleep(0.2)
print("%s expired logins deleted: %d" % (time.strftime("%Y-%m-%d %H:%M"), total))
