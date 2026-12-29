from redis import Redis

import config

# Initialize redis client (the address can be changed in config.py)
REDIS_CLIENT = Redis(
    host=getattr(config, 'REDIS_HOST', '127.0.0.1'),
    port=getattr(config, 'REDIS_PORT', 6379),
    db=getattr(config, 'REDIS_DB', 0)
)

from rq import Retry, Queue

DEFAULT_QUEUE = Queue('default_queue', connection=REDIS_CLIENT, failure_ttl='72h')
TOPPER_QUEUE = Queue('topper_queue', connection=REDIS_CLIENT, failure_ttl='72h')
