import pytest
from fastapi import HTTPException

from api.services.buildings import BuildingService
from api.services.s3 import s3_client
from api.utils.files import is_plain_file_name, parse_file_path


def test_parse_file_path():
    prefix = s3_client.path_prefix
    assert parse_file_path("tmp/123/a.jpg") == ("tmp", None)
    assert parse_file_path(f"{prefix}tmp/123/a b.jpg") == ("tmp", None)
    assert parse_file_path(f"{prefix}buildings/12/1-a.jpg") == ("buildings", 12)
    assert parse_file_path("building-materials/3/x.pdf") == ("building-materials", 3)
    for bad in ["tmp", "tmp/../buildings/1/a.jpg", "buildings/abc/a.jpg", "buildings/1", "snapshots/x.zip", "/tmp/x"]:
        with pytest.raises(HTTPException):
            parse_file_path(bad)


def test_is_plain_file_name():
    assert is_plain_file_name("1-a b.jpg")
    for bad in [None, "", ".", "..", "../x.py", "a/b.jpg", "..\\x.py", "/etc/passwd"]:
        assert not is_plain_file_name(bad), bad


def ref(name, path, **alt):
    return {"ref": {"name": name, "path": path, "size": 1, **alt}}


def test_check_files():
    service = BuildingService(session=None)
    prefix = s3_client.path_prefix
    ok = [
        ref("a.jpg", "tmp/123/a.jpg"),
        ref("1-a b.jpg", f"{prefix}buildings/12/1-a%20b.jpg", alt_name="1-a.webp", alt_path="buildings/12/1-a.webp"),
        {"url": "https://example.org/x.pdf"},
    ]
    service.check_files(ok, 12)
    service.check_files(None)
    service.check_files([ok[0]])  # create: tmp only
    bad = [
        ref("../../../app/api/main.py", "tmp/123/a.jpg"),
        ref("a.jpg", "buildings/13/a.jpg"),  # another building's file
        ref("a.jpg", "professionals/12/a.jpg"),  # another entity type
        ref("a.jpg", "snapshots/1/x.zip"),
        ref("a.jpg", "tmp/%2E%2E/buildings/13/a.jpg"),
        ref("a.jpg", "tmp/1/a.jpg", alt_name="..", alt_path="tmp/1/b.jpg"),
        {"ref": "tmp/1/a.jpg"},
        {"ref": {"name": "a.jpg"}},
    ]
    for item in bad:
        with pytest.raises(HTTPException) as e:
            service.check_files([item], 12)
        assert e.value.status_code == 400, item
    with pytest.raises(HTTPException):
        service.check_files([ok[1]])  # create: no entity folder yet
