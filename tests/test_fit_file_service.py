import pytest
from fit_tool.fit_file import FitFile
from fit_tool.fit_file_builder import FitFileBuilder
from fit_tool.profile.messages.device_info_message import DeviceInfoMessage
from fit_tool.profile.messages.file_id_message import FileIdMessage
from fit_tool.profile.messages.record_message import RecordMessage
from fit_tool.profile.profile_type import FileType

from services.fit_file_service import FitFileService

MYWHOOSH_MANUFACTURER = 331


def make_fit(path):
    """Write a minimal FIT file attributed to a non-Garmin device."""
    builder = FitFileBuilder(auto_define=True)
    file_id = FileIdMessage()
    file_id.type = FileType.ACTIVITY
    file_id.manufacturer = MYWHOOSH_MANUFACTURER
    file_id.product = 1
    file_id.time_created = 1766000000000
    builder.add(file_id)
    device = DeviceInfoMessage()
    device.manufacturer = MYWHOOSH_MANUFACTURER
    device.product = 1
    device.software_version = 1.0
    device.timestamp = 1766000000000
    builder.add(device)
    builder.build().to_file(str(path))
    return path


def device_messages(path):
    return [
        r.message for r in FitFile.from_file(str(path)).records
        if isinstance(r.message, (FileIdMessage, DeviceInfoMessage))
    ]


def test_fit_file_service_init():
    fs = FitFileService()
    assert isinstance(fs, FitFileService)


def test_modify_device_info_writes_edge_840_to_output_path(tmp_path):
    original = make_fit(tmp_path / 'ride.fit')
    before = original.read_bytes()
    output = tmp_path / 'out.fit'

    result = FitFileService().modify_device_info(str(original), output_path=str(output))

    assert result == str(output)
    messages = device_messages(output)
    assert len(messages) == 2
    assert all((m.manufacturer, m.product) == (1, 4024) for m in messages)
    assert original.read_bytes() == before


@pytest.mark.parametrize('missing', [
    ('software_version',),
    ('manufacturer', 'product', 'software_version'),
])
def test_modify_device_info_adds_missing_device_fields(tmp_path, missing):
    builder = FitFileBuilder(auto_define=True)
    file_id = FileIdMessage()
    file_id.type = FileType.ACTIVITY
    file_id.time_created = 1766000000000
    if 'product' not in missing:
        file_id.manufacturer = MYWHOOSH_MANUFACTURER
        file_id.product = 1
    builder.add(file_id)
    for i in range(3):
        device = DeviceInfoMessage()
        device.timestamp = 1766000000000 + i * 1000
        device.serial_number = 1000 + i
        if 'product' not in missing:
            device.manufacturer = MYWHOOSH_MANUFACTURER
            device.product = 1
        builder.add(device)
        record = RecordMessage()
        record.timestamp = 1766000000000 + i * 1000
        record.power = 200 + i
        builder.add(record)
    original = tmp_path / 'ride.fit'
    builder.build().to_file(str(original))
    output = tmp_path / 'out.fit'

    FitFileService().modify_device_info(str(original), output_path=str(output))

    messages = device_messages(output)
    assert len(messages) == 4
    assert all((m.manufacturer, m.product) == (1, 4024) for m in messages)
    devices = [m for m in messages if isinstance(m, DeviceInfoMessage)]
    assert [d.software_version for d in devices] == [20.19] * 3
    assert [d.serial_number for d in devices] == [1000, 1001, 1002]
    records = [
        r.message for r in FitFile.from_file(str(output)).records
        if isinstance(r.message, RecordMessage)
    ]
    assert [r.power for r in records] == [200, 201, 202]


def test_modify_device_info_rejects_non_fit_file(tmp_path):
    bogus = tmp_path / 'notes.fit'
    bogus.write_text('not a fit file')

    with pytest.raises(RuntimeError, match='Failed to modify FIT file'):
        FitFileService().modify_device_info(str(bogus), output_path=str(tmp_path / 'out.fit'))
