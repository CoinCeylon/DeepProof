from unittest.mock import Mock
from contextlib import closing
import pytest
from app import database
from main import create_integrated_app
from decisions.corroboration_service import AuthoritativeCorroborationService
from api.request_integration import accepted_corroborations_lookup, unavailable_device_eligibility
from request_management.app.services.request_creation_dependencies import CreationDependencyError
from request_management.app.services.request_api_dependencies import get_authenticated_user_id, get_request_query_dependencies


def test_consolidated_routes_and_repository(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DATABASE_PATH', tmp_path / 'combined.db')
    app = create_integrated_app(policy_service=Mock(), cardano_client=Mock())
    assert isinstance(app.state.services.corroboration_service, AuthoritativeCorroborationService)
    paths = app.openapi()['paths']
    assert '/api/challenges/inbox' in paths
    assert '/api/requests/{requestId}/status' in paths
    assert '/api/challenges/{challengeId}/decision' in paths
    assert get_authenticated_user_id in app.dependency_overrides
    assert get_request_query_dependencies in app.dependency_overrides
    with closing(database.get_connection()) as conn:
        conn.execute('PRAGMA query_only = ON')
        conn.execute('BEGIN')
        assert accepted_corroborations_lookup(request_id='req_550e8400-e29b-41d4-a716-446655440000', connection=conn) == []
        assert conn.in_transaction
        assert conn.total_changes == 0


def test_missing_policy_fails_closed():
    with pytest.raises(CreationDependencyError):
        unavailable_device_eligibility()
