import asyncio
import io

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from starlette.datastructures import Headers

import api.views.files as files_view
from api.main import app
from api.services.s3 import s3_client


@pytest.fixture
def client(monkeypatch):
    async def get_file(path):
        return (b"<svg onload=alert(1)>", "text/html")  # stored type is whatever the uploader claimed

    monkeypatch.setattr(s3_client, "get_file", get_file)
    return TestClient(app)


def test_serves_type_from_extension(client):
    res = client.get("/files/buildings/1/a.png")
    assert res.headers["content-type"] == "image/png"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert "content-disposition" not in res.headers
    assert client.get("/files/buildings/1/a.png?d=1").headers["content-disposition"] == "attachment"


def test_unsafe_types_are_downloaded_or_sandboxed(client):
    for path in ["buildings/1/a.html", "buildings/1/a", "buildings/1/a.docx"]:
        assert client.get(f"/files/{path}").headers["content-disposition"] == "attachment", path
    svg = client.get("/files/buildings/1/a.svg").headers
    assert svg["content-type"] == "image/svg+xml"
    assert "sandbox" in svg["content-security-policy"]


def upload(monkeypatch, name, claimed):
    stored = []

    async def upload_file(file, s3_folder=""):
        stored.append(file.content_type)
        return {}

    monkeypatch.setattr(s3_client, "upload_file", upload_file)
    file = UploadFile(io.BytesIO(b"x"), filename=name, headers=Headers({"content-type": claimed}))
    asyncio.run(files_view.upload_temp_files(files=[file], user=None))
    return stored


def test_upload_stores_type_from_extension(monkeypatch):
    assert upload(monkeypatch, "a.PNG", "text/html") == ["image/png"]


def test_upload_rejects_other_types(monkeypatch):
    for name in ["a.html", "a.svg.html", "noext"]:
        with pytest.raises(HTTPException) as e:
            upload(monkeypatch, name, "image/png")
        assert e.value.status_code == 415
