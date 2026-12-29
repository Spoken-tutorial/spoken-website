"""The user log (positions in the videos) in MongoDB. One client for each process, opened with the first use: a new one for every request
was never closed. Without MongoDB the site works; a request that needs it gives up after 5 seconds instead of 30."""
import threading

import pymongo

from spoken.config import MONGO_DB, MONGO_HOST, MONGO_PASS, MONGO_PORT, MONGO_USER

_client = None
_lock = threading.Lock()


def user_log():
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                _client = pymongo.MongoClient('mongodb://%s:%s@%s:%s/?authSource=%s' % (MONGO_USER, MONGO_PASS, MONGO_HOST, MONGO_PORT, MONGO_DB), serverSelectionTimeoutMS=5000, maxPoolSize=10)
    return _client[MONGO_DB]
