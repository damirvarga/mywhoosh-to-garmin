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


@pytest.fixture
def file_mode(monkeypatch, tmp_path):
    from tests.test_fit_file_service import make_fit
    monkeypatch.chdir(tmp_path)  # keep the log file out of the repo
    monkeypatch.setattr(main, 'load_dotenv', lambda: None)
    for name in ('MYWHOOSH_EMAIL', 'MYWHOOSH_PASSWORD', 'GARMIN_USERNAME', 'GARMIN_PASSWORD'):
        monkeypatch.delenv(name, raising=False)
    getpass = Mock(side_effect=AssertionError('file mode must not prompt'))
    monkeypatch.setattr(main, 'getpass', getpass)
    return make_fit(tmp_path / 'ride.fit')


def run_main(monkeypatch, *args):
    monkeypatch.setattr(main.sys, 'argv', ['main.py', *args])
    return main.main()


def test_file_mode_converts_next_to_original_without_credentials(monkeypatch, file_mode):
    from tests.test_fit_file_service import device_messages

    assert run_main(monkeypatch, '--file', str(file_mode)) == 0

    converted = file_mode.with_name('ride_edge840.fit')
    assert all(m.product == 4024 for m in device_messages(converted))


def test_file_mode_honours_output_path(monkeypatch, file_mode, tmp_path):
    output = tmp_path / 'sub' / 'garmin.fit'
    output.parent.mkdir()

    assert run_main(monkeypatch, '--file', str(file_mode), '--output', str(output)) == 0
    assert output.exists()


def test_file_mode_refuses_to_overwrite_original(monkeypatch, file_mode):
    before = file_mode.read_bytes()

    assert run_main(monkeypatch, '--file', str(file_mode), '--output', str(file_mode)) == 2
    assert file_mode.read_bytes() == before


def test_file_mode_missing_file(monkeypatch, file_mode):
    assert run_main(monkeypatch, '--file', str(file_mode.with_name('nope.fit'))) == 2


@pytest.mark.parametrize('extra', [['--batch', '3'], ['--no-duplicates']])
def test_file_mode_rejects_sync_options(monkeypatch, file_mode, extra):
    with pytest.raises(SystemExit) as exc:
        run_main(monkeypatch, '--file', str(file_mode), *extra)
    assert exc.value.code == 2


def test_output_requires_file(monkeypatch, file_mode):
    with pytest.raises(SystemExit):
        run_main(monkeypatch, '--output', 'x.fit')
