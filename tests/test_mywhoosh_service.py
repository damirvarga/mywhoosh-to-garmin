import logging
from unittest.mock import MagicMock, patch

import pytest
import requests

from services.activity_processor import ActivityProcessor
from services.mywhoosh_service import MyWhooshAuthError, MyWhooshService

def test_mywhoosh_service_init():
    svc = MyWhooshService(email='test@example.com', password='secret')
    assert svc.email == 'test@example.com'
    assert svc.password == 'secret'



def _login_response(body):
    resp = MagicMock()
    resp.json.return_value = body
    resp.raise_for_status.return_value = None
    return resp


def test_authenticate_success_sets_tokens():
    svc = MyWhooshService(email='test@example.com', password='secret')
    body = {"Success": True, "AccessToken": "tok", "WhooshId": "wid", "RefreshToken": "ref"}
    with patch('services.mywhoosh_service.requests.post', return_value=_login_response(body)):
        svc.authenticate()
    assert (svc.access_token, svc.whoosh_id, svc.refresh_token) == ("tok", "wid", "ref")


def test_authenticate_already_logged_in_raises_once_with_hint():
    svc = MyWhooshService(email='test@example.com', password='secret')
    body = {"Success": False, "Message": "You are already logged in from another device."}
    with patch('services.mywhoosh_service.requests.post', return_value=_login_response(body)):
        with pytest.raises(MyWhooshAuthError) as exc:
            svc.authenticate()
    msg = str(exc.value)
    assert msg.count("login failed") == 1
    assert "already logged in from another device" in msg
    assert "other devices" in msg
    assert exc.value.__cause__ is None


def test_authenticate_network_error_raises_auth_error():
    svc = MyWhooshService(email='test@example.com', password='secret')
    with patch('services.mywhoosh_service.requests.post',
               side_effect=requests.ConnectionError("boom")):
        with pytest.raises(MyWhooshAuthError, match="network error"):
            svc.authenticate()


def test_processor_logs_auth_error_without_traceback(caplog):
    mywhoosh = MagicMock()
    mywhoosh.authenticate.side_effect = MyWhooshAuthError("MyWhoosh login failed: nope")
    processor = ActivityProcessor(mywhoosh, MagicMock(), MagicMock())
    with caplog.at_level(logging.ERROR):
        assert processor.process_latest_activity() is False
        stats = processor.process_multiple_activities(limit=2)
    assert stats['synced'] == 0
    errors = [r for r in caplog.records if "MyWhoosh login failed: nope" in r.getMessage()]
    assert len(errors) == 2
    assert all(r.exc_info is None for r in errors)
