"""Store files, send links that expire and administer noglobe object storage."""
from ._connection import NoglobeError
from .admin import NoglobeAdmin
from .client import NoglobeClient, ObjectEntry, ObjectInfo, UploadResult

__all__ = ["NoglobeAdmin", "NoglobeClient", "NoglobeError", "ObjectEntry", "ObjectInfo", "UploadResult"]
