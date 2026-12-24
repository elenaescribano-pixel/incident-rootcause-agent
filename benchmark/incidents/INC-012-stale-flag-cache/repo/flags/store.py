"""Feature flag store with a per-tenant read cache."""

from functools import lru_cache

FLAG_STORE: dict[str, dict[str, bool]] = {}


@lru_cache(maxsize=1024)
def get_feature_flags(tenant_id: str) -> dict[str, bool]:
    return dict(FLAG_STORE.get(tenant_id, {}))


def is_enabled(tenant_id: str, flag: str) -> bool:
    return get_feature_flags(tenant_id).get(flag, False)


def set_feature_flag(tenant_id: str, flag: str, value: bool) -> None:
    FLAG_STORE.setdefault(tenant_id, {})[flag] = value
