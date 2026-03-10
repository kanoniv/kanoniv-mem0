"""Tests for kanoniv-mem0 integration.

Uses mocks for both mem0 and Kanoniv to test the resolution logic
without requiring API keys or running services.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_kanoniv_memory(**kwargs):
    """Create a KanonivMemory with mocked dependencies."""
    with patch("kanoniv_mem0.memory.KanonivClient") as mock_client_cls, \
         patch("mem0.Memory") as mock_mem0_cls:

        mock_kanoniv = MagicMock()
        mock_client_cls.return_value = mock_kanoniv

        mock_mem0 = MagicMock()
        mock_mem0_cls.return_value = mock_mem0

        from kanoniv_mem0.memory import KanonivMemory
        m = KanonivMemory(kanoniv_api_key="kn_test_123", **kwargs)

        # Replace internals with our mocks
        m._kanoniv = mock_kanoniv
        m._mem0 = mock_mem0

        return m, mock_kanoniv, mock_mem0


def _setup_resolve(mock_kanoniv, mapping: dict[str, str]):
    """Configure the mock Kanoniv client to resolve user_ids to entity_ids."""
    def resolve_side_effect(source_name, external_id, data):
        entity_id = mapping.get(external_id, f"entity_{external_id}")
        return {"entity_id": entity_id}
    mock_kanoniv.resolve_rt.realtime.side_effect = resolve_side_effect


# ---------------------------------------------------------------------------
# Tests: resolve logic
# ---------------------------------------------------------------------------


class TestResolve:
    def test_resolve_returns_entity_id(self):
        m, mock_kn, _ = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        result = m.resolve("bill@acme.com")
        assert result == "ENT_7f82"

    def test_resolve_caches_result(self):
        m, mock_kn, _ = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.resolve("bill@acme.com")
        m.resolve("bill@acme.com")

        # Should only call Kanoniv once (second call hits cache)
        assert mock_kn.resolve_rt.realtime.call_count == 1

    def test_resolve_none_returns_none(self):
        m, _, _ = _make_kanoniv_memory()
        assert m.resolve(None) is None

    def test_resolve_empty_returns_empty(self):
        m, _, _ = _make_kanoniv_memory()
        assert m.resolve("") == ""

    def test_resolve_falls_back_on_error(self):
        m, mock_kn, _ = _make_kanoniv_memory()
        mock_kn.resolve_rt.realtime.side_effect = Exception("Connection refused")

        # Should return raw user_id, not crash
        result = m.resolve("bill@acme.com")
        assert result == "bill@acme.com"

    def test_resolve_cache_disabled(self):
        m, mock_kn, _ = _make_kanoniv_memory(cache_resolves=False)
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.resolve("bill@acme.com")
        m.resolve("bill@acme.com")

        # Should call Kanoniv twice (no cache)
        assert mock_kn.resolve_rt.realtime.call_count == 2

    def test_clear_cache(self):
        m, mock_kn, _ = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.resolve("bill@acme.com")
        m.clear_cache()
        m.resolve("bill@acme.com")

        # Should call Kanoniv twice (cache was cleared)
        assert mock_kn.resolve_rt.realtime.call_count == 2


# ---------------------------------------------------------------------------
# Tests: identity unification
# ---------------------------------------------------------------------------


class TestIdentityUnification:
    def test_same_person_different_ids_resolve_to_same_entity(self):
        m, mock_kn, _ = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {
            "bill@acme.com": "ENT_7f82",
            "william.smith@acme.com": "ENT_7f82",
            "+1-555-0142": "ENT_7f82",
        })

        assert m.resolve("bill@acme.com") == "ENT_7f82"
        assert m.resolve("william.smith@acme.com") == "ENT_7f82"
        assert m.resolve("+1-555-0142") == "ENT_7f82"

    def test_different_people_resolve_to_different_entities(self):
        m, mock_kn, _ = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {
            "bill@acme.com": "ENT_7f82",
            "jane@other.com": "ENT_9a31",
        })

        assert m.resolve("bill@acme.com") != m.resolve("jane@other.com")


# ---------------------------------------------------------------------------
# Tests: mem0 method delegation
# ---------------------------------------------------------------------------


class TestMethodDelegation:
    def test_add_resolves_user_id(self):
        m, mock_kn, mock_mem0 = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.add("Test message", user_id="bill@acme.com")

        # mem0.add should receive the resolved entity_id
        mock_mem0.add.assert_called_once()
        call_kwargs = mock_mem0.add.call_args
        assert call_kwargs.kwargs["user_id"] == "ENT_7f82"

    def test_add_stores_original_user_id_in_metadata(self):
        m, mock_kn, mock_mem0 = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.add("Test", user_id="bill@acme.com")

        call_kwargs = mock_mem0.add.call_args.kwargs
        assert call_kwargs["metadata"]["original_user_id"] == "bill@acme.com"
        assert call_kwargs["metadata"]["kanoniv_entity_id"] == "ENT_7f82"

    def test_add_without_user_id_passes_none(self):
        m, _, mock_mem0 = _make_kanoniv_memory()

        m.add("Test", agent_id="agent-1")

        call_kwargs = mock_mem0.add.call_args.kwargs
        assert call_kwargs["user_id"] is None

    def test_search_resolves_user_id(self):
        m, mock_kn, mock_mem0 = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.search("billing", user_id="bill@acme.com")

        call_kwargs = mock_mem0.search.call_args.kwargs
        assert call_kwargs["user_id"] == "ENT_7f82"

    def test_get_all_resolves_user_id(self):
        m, mock_kn, mock_mem0 = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.get_all(user_id="bill@acme.com")

        call_kwargs = mock_mem0.get_all.call_args.kwargs
        assert call_kwargs["user_id"] == "ENT_7f82"

    def test_delete_all_resolves_user_id(self):
        m, mock_kn, mock_mem0 = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.delete_all(user_id="bill@acme.com")

        call_kwargs = mock_mem0.delete_all.call_args.kwargs
        assert call_kwargs["user_id"] == "ENT_7f82"

    def test_get_delegates_directly(self):
        m, _, mock_mem0 = _make_kanoniv_memory()
        m.get("mem-123")
        mock_mem0.get.assert_called_once_with("mem-123")

    def test_delete_delegates_directly(self):
        m, _, mock_mem0 = _make_kanoniv_memory()
        m.delete("mem-123")
        mock_mem0.delete.assert_called_once_with("mem-123")

    def test_agent_id_and_run_id_pass_through(self):
        m, mock_kn, mock_mem0 = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.add("Test", user_id="bill@acme.com", agent_id="agent-1", run_id="run-42")

        call_kwargs = mock_mem0.add.call_args.kwargs
        assert call_kwargs["agent_id"] == "agent-1"
        assert call_kwargs["run_id"] == "run-42"


# ---------------------------------------------------------------------------
# Tests: _infer_data_fields
# ---------------------------------------------------------------------------


class TestInferDataFields:
    def test_email_detection(self):
        from kanoniv_mem0.memory import _infer_data_fields
        assert _infer_data_fields("bill@acme.com") == {"email": "bill@acme.com"}

    def test_phone_detection(self):
        from kanoniv_mem0.memory import _infer_data_fields
        assert _infer_data_fields("+1-555-0142") == {"phone": "+1-555-0142"}

    def test_short_number_not_phone(self):
        from kanoniv_mem0.memory import _infer_data_fields
        # Less than 7 digits - not a phone
        assert _infer_data_fields("12345") == {"external_id": "12345"}

    def test_plain_id_fallback(self):
        from kanoniv_mem0.memory import _infer_data_fields
        assert _infer_data_fields("user-abc-123") == {"external_id": "user-abc-123"}

    def test_phone_with_parens(self):
        from kanoniv_mem0.memory import _infer_data_fields
        assert _infer_data_fields("(555) 012-3456") == {"phone": "(555) 012-3456"}


# ---------------------------------------------------------------------------
# Tests: repr and utility
# ---------------------------------------------------------------------------


class TestUtility:
    def test_repr(self):
        m, _, _ = _make_kanoniv_memory()
        assert "KanonivMemory" in repr(m)
        assert "mem0" in repr(m)

    def test_get_entity_id(self):
        m, mock_kn, _ = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})
        assert m.get_entity_id("bill@acme.com") == "ENT_7f82"

    def test_reset_clears_cache(self):
        m, mock_kn, mock_mem0 = _make_kanoniv_memory()
        _setup_resolve(mock_kn, {"bill@acme.com": "ENT_7f82"})

        m.resolve("bill@acme.com")
        assert len(m._cache) == 1

        m.reset()
        assert len(m._cache) == 0
        mock_mem0.reset.assert_called_once()
