"""POS Connector Factory: creates the appropriate connector based on integration provider."""
from app.integrations.base import IPOSConnector
from app.integrations.local_pos import LocalPOSConnector


def create_pos_connector(provider: str, config: dict = None) -> IPOSConnector:
    """Factory method for POS connector creation."""
    connectors = {
        "local_pos": LocalPOSConnector,
    }

    connector_class = connectors.get(provider)
    if not connector_class:
        raise ValueError(f"Unknown POS provider: {provider}. Available: {list(connectors.keys())}")

    return connector_class(config=config or {})
