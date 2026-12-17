from unittest.mock import Mock

from services.garmin_service import GarminService


def test_garmin_service_init():
    svc = GarminService(username='user', password='pass')
    assert svc.username == 'user'
    assert svc.password == 'pass'


def test_garmin_login_can_request_verification_code(monkeypatch):
    monkeypatch.delenv('GARMINTOKENS', raising=False)
    prompt = Mock(return_value='123456')
    svc = GarminService(username='user', password='pass', prompt_mfa=prompt)

    def login(*args, prompt_mfa, **kwargs):
        assert prompt_mfa() == '123456'
        return 'oauth1', 'oauth2'

    monkeypatch.setattr(svc.client.garth, 'login', login)
    monkeypatch.setattr(svc.client.garth, 'connectapi', lambda path: {'userData': {}})

    svc.authenticate()

    prompt.assert_called_once_with()
    assert svc.is_authenticated()
