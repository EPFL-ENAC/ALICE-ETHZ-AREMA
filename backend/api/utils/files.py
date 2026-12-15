import urllib.parse
from logging import debug

from enacit4r_files.utils.files import FileChecker
from fastapi import HTTPException

from api.models.domain import FileItem
from api.services.s3 import s3_client

# 200 MB in binary
DEFAULT_MAX_FILE_SIZE = 200 * 1024 * 1024

file_checker = FileChecker(max_size=DEFAULT_MAX_FILE_SIZE)


def parse_file_path(file_path: str) -> tuple[str, int | None]:
    """Split a file path (with or without the S3 prefix) into ("tmp", None) or (folder, entity id).
    Raise 403 for anything else."""
    if file_path.startswith(s3_client.path_prefix):
        file_path = file_path[len(s3_client.path_prefix) :]
    parts = file_path.split("/")
    if ".." not in parts and "" not in parts:
        if parts[0] == "tmp" and len(parts) > 1:
            return ("tmp", None)
        if len(parts) > 2 and parts[1].isdigit():
            return (parts[0], int(parts[1]))
    raise HTTPException(status_code=403, detail="Operation not allowed")


def is_plain_file_name(name: str | None) -> bool:
    """A file name that cannot escape the folder it is written to"""
    return bool(name) and "/" not in name and "\\" not in name and name not in (".", "..")


async def moveTempFile(item: FileItem, i: int, s3_folder: str) -> FileItem:
    """Move a file from /tmp/ to a folder and ensure the file name is unique"""
    if "/tmp/" in item.ref.path:
        try:
            new_name = f"{i + 1}-{item.ref.name}"
            file_path = f"{s3_folder}/{new_name}"
            new_key = await s3_client.move_file(item.ref.path, file_path)
            item.ref.name = new_name
            item.ref.path = urllib.parse.quote(new_key)
            if item.ref.alt_path is not None:
                new_name = f"{i + 1}-{item.ref.alt_name}"
                new_key = await s3_client.move_file(item.ref.alt_path, f"{s3_folder}/{new_name}")
                item.ref.alt_name = new_name
                item.ref.alt_path = urllib.parse.quote(new_key)
        except Exception as e:
            debug(f"Error moving file {item.ref.path}: {e}")
    return item
