import warnings
from getpass import GetPassWarning
from unittest.mock import Mock

import pytest

import main


@pytest.fixture
def prompt(monkeypatch):
    monkeypatch.setattr(main, 'load_dotenv', lambda: None)
    monkeypatch.setattr(main.sys.stdin, 'isatty', lambda: True)
    monkeypatch.setenv('MYWHOOSH_EMAIL', 'rider@example.com')
    monkeypatch.setenv('GARMIN_USERNAME', 'rider@example.com')
    monkeypatch.setenv('MYWHOOSH_PASSWORD', 'configured')
    monkeypatch.setenv('GARMIN_PASSWORD', 'configured')
    getpass = Mock(return_value='entered')
    monkeypatch.setattr(main, 'getpass', getpass)
    return getpass


@pytest.mark.parametrize(
    'variable, configured_value, label',
    [
        ('MYWHOOSH_PASSWORD', None, 'MyWhoosh password'),
        ('GARMIN_PASSWORD', '', 'Garmin Connect password'),
    ],
)
def test_load_config_prompts_only_for_missing_password(
    monkeypatch, prompt, variable, configured_value, label
):
    if configured_value is None:
        monkeypatch.delenv(variable)
    else:
        monkeypatch.setenv(variable, configured_value)

    config = main.load_config()

    prompt.assert_called_once_with(f'{label}: ')
    assert config[variable.lower()] == 'entered'
    other = 'garmin_password' if variable == 'MYWHOOSH_PASSWORD' else 'mywhoosh_password'
    assert config[other] == 'configured'


def test_noninteractive_run_reports_missing_password_without_prompt(monkeypatch, prompt):
    monkeypatch.delenv('GARMIN_PASSWORD')
    monkeypatch.setattr(main.sys.stdin, 'isatty', lambda: False)

    with pytest.raises(ValueError, match='Missing required configuration: GARMIN_PASSWORD'):
        main.load_config()

    prompt.assert_not_called()


def test_password_prompt_refuses_echo_fallback(monkeypatch, prompt):
    monkeypatch.delenv('GARMIN_PASSWORD')
    prompt.side_effect = lambda _: warnings.warn('Would echo input', GetPassWarning)

    with pytest.raises(ValueError, match='Could not securely read Garmin Connect password'):
        main.load_config()
