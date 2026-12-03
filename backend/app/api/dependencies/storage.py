"""Storage dependencies for FastAPI."""
from backend.app.core.contracts.storage import StorageProviderProtocol
from backend.app.core.storage.provider import CloudflareR2StorageProvider

_storage_provider = CloudflareR2StorageProvider()


def get_storage_provider() -> StorageProviderProtocol:
    """Returns storage service provider instance."""
    return _storage_provider
