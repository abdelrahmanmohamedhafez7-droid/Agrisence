
from typing import Dict, Any, Callable, List
import logging

logger = logging.getLogger(__name__)


class APIManager:
    """
    Central manager for multiple external API providers.

    Each provider must be a callable that returns a dictionary
    containing its available data.
    """

    def __init__(self):
        self.providers: Dict[str, Callable] = {}

    def register_provider(
        self,
        name: str,
        provider: Callable
    ) -> None:
        """Register a new API provider."""

        if name in self.providers:
            raise ValueError(
                f"Provider '{name}' is already registered."
            )

        self.providers[name] = provider
        logger.info("Registered API provider: %s", name)

    def remove_provider(self, name: str) -> None:
        """Remove a registered provider."""

        if name not in self.providers:
            raise KeyError(f"Provider '{name}' not found.")

        del self.providers[name]

    def fetch_provider_data(self, name: str) -> Dict[str, Any]:
        """Fetch data from one provider."""

        if name not in self.providers:
            raise KeyError(f"Provider '{name}' not found.")

        try:
            data = self.providers[name]()

            if not isinstance(data, dict):
                raise TypeError(
                    "API provider must return a dictionary."
                )

            return data

        except Exception:
            logger.exception(
                "Failed to fetch data from provider: %s",
                name
            )
            raise

    def fetch_all(self) -> Dict[str, Dict[str, Any]]:
        """
        Fetch data from all registered providers.

        Returns each provider's data separately to avoid
        accidental overwriting of duplicate fields.
        """

        results = {}

        for name in self.providers:
            try:
                results[name] = self.fetch_provider_data(name)

            except Exception as error:
                results[name] = {
                    "error": str(error)
                }

        return results

    def get_registered_providers(self) -> List[str]:
        """Return registered provider names."""

        return list(self.providers.keys())
