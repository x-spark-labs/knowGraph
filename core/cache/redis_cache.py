from typing import Any, Optional

from .query_cache import QueryCache


class RedisCache(QueryCache):
    def __init__(self, client: Any = None):
        super().__init__()
        self.client = client

    def get(self, key: str) -> Optional[Any]:
        if self.client is None:
            return super().get(key)
        return self.client.get(key)

    def set(self, key: str, value: Any) -> None:
        if self.client is None:
            super().set(key, value)
            return
        self.client.set(key, value)
