"""mem0 + Kanoniv identity resolution.

Subclasses mem0's Memory to resolve user_ids to canonical entity IDs
before storage and retrieval. This means:

- bill@acme.com and william.smith@acme.com resolve to the same entity
- Memories from both identifiers are unified automatically
- Any agent searching by either ID gets the full context

The resolve call adds ~5ms (sub-ms if cached in Kanoniv's Redis layer).
Results are also cached locally per session to avoid redundant API calls.
"""

from __future__ import annotations

import logging
from threading import Lock
from typing import Any, Optional

from kanoniv import Client as KanonivClient

logger = logging.getLogger(__name__)


def _infer_data_fields(user_id: str) -> dict[str, str]:
    """Infer identity fields from a user_id string.

    Kanoniv's resolve endpoint accepts structured data fields (email, phone,
    name) which it uses for matching. We infer the field type from the string
    format so the caller doesn't have to specify it.
    """
    if "@" in user_id:
        return {"email": user_id}
    stripped = user_id.replace("+", "").replace("-", "").replace(" ", "").replace("(", "").replace(")", "")
    if stripped.isdigit() and len(stripped) >= 7:
        return {"phone": user_id}
    return {"external_id": user_id}


class KanonivMemory:
    """Drop-in replacement for mem0's Memory with identity resolution.

    Wraps a mem0 Memory instance and resolves user_ids to canonical
    entity IDs via Kanoniv before every storage and retrieval operation.

    Args:
        config: mem0 MemoryConfig or dict. Passed through to mem0.Memory().
        kanoniv_api_key: Kanoniv API key. Get one free at https://app.kanoniv.com
        kanoniv_base_url: Kanoniv API base URL. Defaults to production.
        source_name: Source name for Kanoniv resolve calls. Identifies where
            records come from in the identity graph. Defaults to "mem0".
        cache_resolves: Whether to cache resolve results for the session.
            Avoids redundant API calls. Defaults to True.

    Usage::

        from kanoniv_mem0 import KanonivMemory

        m = KanonivMemory(kanoniv_api_key="kn_live_...")

        # Both resolve to the same canonical entity
        m.add("Prefers annual billing", user_id="bill@acme.com")
        m.add("Needs 50 seat quote", user_id="william.smith@acme.com")

        # Finds memories from both identifiers
        m.search("billing", user_id="bill@acme.com")
    """

    def __init__(
        self,
        config: Any = None,
        *,
        kanoniv_api_key: str | None = None,
        kanoniv_base_url: str = "https://api.kanoniv.com",
        source_name: str = "mem0",
        cache_resolves: bool = True,
    ) -> None:
        # Lazy import mem0 so the package can be imported without mem0 installed
        # (useful for type checking, docs generation, etc.)
        from mem0 import Memory

        if config is None:
            self._mem0 = Memory()
        else:
            self._mem0 = Memory.from_config(config) if isinstance(config, dict) else Memory(config)

        self._kanoniv = KanonivClient(
            api_key=kanoniv_api_key,
            base_url=kanoniv_base_url,
        )
        self._source = source_name
        self._cache_enabled = cache_resolves
        self._cache: dict[str, str] = {}
        self._lock = Lock()

    def resolve(self, user_id: str) -> str:
        """Resolve a user_id to its canonical entity_id via Kanoniv.

        This is the core operation. It calls Kanoniv's real-time resolve
        endpoint which:
        1. Ingests the record into the identity graph
        2. Matches it against existing records (email, phone, name)
        3. Returns the canonical entity_id

        If two different user_ids match the same real-world person,
        they return the same entity_id.

        Args:
            user_id: Any user identifier (email, phone, ID string).

        Returns:
            The canonical entity_id from Kanoniv's identity graph.
        """
        if not user_id:
            return user_id

        # Check cache first
        if self._cache_enabled:
            with self._lock:
                cached = self._cache.get(user_id)
            if cached is not None:
                return cached

        # Resolve via Kanoniv
        try:
            data = _infer_data_fields(user_id)
            result = self._kanoniv.resolve_rt.realtime(
                source_name=self._source,
                external_id=user_id,
                data=data,
            )
            entity_id = result.get("entity_id") or result.get("kanoniv_id") or user_id
            logger.debug("Resolved %s -> %s", user_id, entity_id)
        except Exception:
            # If Kanoniv is down, fall back to raw user_id.
            # Memory still works, just without cross-ID unification.
            logger.warning("Kanoniv resolve failed for %s, using raw user_id", user_id, exc_info=True)
            entity_id = user_id

        # Cache the result
        if self._cache_enabled:
            with self._lock:
                self._cache[user_id] = entity_id

        return entity_id

    # -- mem0 API wrappers (resolve user_id before delegating) ----------------

    def add(
        self,
        messages: str | list[dict[str, str]],
        *,
        user_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        run_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
        **kwargs: Any,
    ) -> dict:
        """Add memories from messages. Resolves user_id to canonical entity first.

        Accepts the same arguments as mem0's Memory.add().
        """
        resolved = self.resolve(user_id) if user_id else None
        # Store the original user_id in metadata for traceability
        meta = dict(metadata or {})
        if user_id and resolved != user_id:
            meta["original_user_id"] = user_id
            meta["kanoniv_entity_id"] = resolved
        return self._mem0.add(
            messages,
            user_id=resolved,
            agent_id=agent_id,
            run_id=run_id,
            metadata=meta or None,
            **kwargs,
        )

    def search(
        self,
        query: str,
        *,
        user_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        run_id: Optional[str] = None,
        **kwargs: Any,
    ) -> list[dict]:
        """Search memories. Resolves user_id to canonical entity first.

        Because different user_ids resolve to the same entity_id,
        searching by any alias returns memories from all of them.
        """
        resolved = self.resolve(user_id) if user_id else None
        return self._mem0.search(
            query,
            user_id=resolved,
            agent_id=agent_id,
            run_id=run_id,
            **kwargs,
        )

    def get_all(
        self,
        *,
        user_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        run_id: Optional[str] = None,
        **kwargs: Any,
    ) -> list[dict]:
        """Get all memories. Resolves user_id to canonical entity first."""
        resolved = self.resolve(user_id) if user_id else None
        return self._mem0.get_all(
            user_id=resolved,
            agent_id=agent_id,
            run_id=run_id,
            **kwargs,
        )

    def get(self, memory_id: str) -> dict:
        """Get a specific memory by ID. No resolution needed."""
        return self._mem0.get(memory_id)

    def update(self, memory_id: str, data: str, **kwargs: Any) -> dict:
        """Update a specific memory by ID."""
        return self._mem0.update(memory_id, data, **kwargs)

    def delete(self, memory_id: str) -> dict:
        """Delete a specific memory by ID."""
        return self._mem0.delete(memory_id)

    def delete_all(
        self,
        *,
        user_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        run_id: Optional[str] = None,
        **kwargs: Any,
    ) -> dict:
        """Delete all memories. Resolves user_id to canonical entity first."""
        resolved = self.resolve(user_id) if user_id else None
        return self._mem0.delete_all(
            user_id=resolved,
            agent_id=agent_id,
            run_id=run_id,
            **kwargs,
        )

    def history(self, memory_id: str, **kwargs: Any) -> list[dict]:
        """Get history of changes for a memory."""
        return self._mem0.history(memory_id, **kwargs)

    def reset(self) -> None:
        """Reset all memories."""
        self._mem0.reset()
        with self._lock:
            self._cache.clear()

    # -- Utility methods ------------------------------------------------------

    def clear_cache(self) -> None:
        """Clear the local resolve cache."""
        with self._lock:
            self._cache.clear()

    def get_entity_id(self, user_id: str) -> str:
        """Look up the canonical entity_id for a user_id without storing anything.

        Useful for debugging or checking how IDs resolve.
        """
        return self.resolve(user_id)

    def __repr__(self) -> str:
        cached = len(self._cache)
        return f"KanonivMemory(source={self._source!r}, cached_resolves={cached})"
