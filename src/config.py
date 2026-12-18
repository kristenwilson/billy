"""
config.py - Typed application configuration loader.

This module loads runtime configuration from environment variables (and an optional .env file),
validates required values, and exposes a single, typed Settings object for the application to use.

Supports both ILLiad and Alma transaction systems. Configuration can specify which system(s)
to target for transaction submission.

Notes:
- Provide a single source of truth (Settings) to simplify imports across the codebase.
- Fail fast with ConfigError for missing/invalid configuration so callers can map to exit codes.
- Compute filesystem paths relative to the package to avoid leaking assumptions to callers.

"""

from dataclasses import dataclass
import os
from typing import List, Tuple, Optional
from dotenv import load_dotenv
from exceptions import ConfigError


load_dotenv()

@dataclass(frozen=True)
class Settings:
    """
    Immutable container for application settings.

    Attributes:
        api_base: Base URL for the ILLiad API.
        api_key: API key used to authenticate to the ILLiad API.
        alma_enabled: Whether to enable Alma transaction submission.
        alma_api_base: Base URL for the Alma API (if alma_enabled).
        alma_api_key: API key used to authenticate to the Alma API (if alma_enabled).
        default_system: Default system to target ('illiad', 'alma', or 'both').
        pickup_locations: Allowed pickup locations parsed from PICKUP_LOCATIONS.
        data_files_dir: Absolute path to the data_files directory.
        results_dir: Absolute path to the results directory (test/normal mode).
        test_results_dir: Absolute path to the test results directory (dev mode).
    """

    api_base: str
    api_key: str
    alma_enabled: bool
    alma_api_base: Optional[str]
    alma_api_key: Optional[str]
    default_system: str
    pickup_locations: List[str]
    data_files_dir: str
    results_dir: str
    test_results_dir: str

def _compute_paths() -> Tuple[str, str, str]:
    """
    Compute canonical filesystem paths used by the application.

    Returns:
        Tuple of (data_files_dir, results_dir, test_results_dir), all absolute paths.
    """

    package_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_files_dir = os.path.join(package_root, "data_files")
    results_dir = os.path.join(data_files_dir, "results")
    test_results_dir = os.path.join(package_root, "test", "data", "actual")
    return (data_files_dir, results_dir, test_results_dir)

def _load_settings(env_path: Optional[str] = None) -> Settings:
    """
    Read environment variables, validate them, and return a Settings instance.

    Args:
        env_path: Optional path to a .env file to load (if provided, load_dotenv is called on it).

    Raises:
        ConfigError: If any required configuration is missing or malformed.

    Notes:
        - PICKUP_LOCATIONS is parsed as a comma-separated list and trimmed.
        - Alma configuration is optional; if ALMA_ENABLED is not set, Alma is disabled.
        - DEFAULT_SYSTEM defaults to 'illiad' if not set.
        - This function raises ConfigError so callers can map the error
          to a specific exit code and user-facing message.
    """
    # Allow explicit .env path for testing; otherwise rely on previously loaded env.
    if env_path:
        load_dotenv(env_path)

    # ILLiad configuration (required)
    api_base = (os.getenv("API_BASE") or "").strip()
    api_key = (os.getenv("API_KEY") or "").strip()
    pickup_locations_raw = os.getenv("PICKUP_LOCATIONS", "")
    
    # Alma configuration (optional)
    alma_enabled_str = (os.getenv("ALMA_ENABLED") or "false").strip().lower()
    alma_enabled = alma_enabled_str in ("true", "1", "yes")
    alma_api_base = (os.getenv("ALMA_API_BASE") or "").strip() if alma_enabled else None
    alma_api_key = (os.getenv("ALMA_API_KEY") or "").strip() if alma_enabled else None
    default_system = (os.getenv("DEFAULT_SYSTEM") or "illiad").strip().lower()
    
    # Validate core ILLiad values early to fail fast with a clear domain error.
    if not api_base:
        raise ConfigError("API_BASE not set; add to .env")
    if not api_key:
        raise ConfigError("API_KEY not set; add to .env")
    
    # Validate Alma configuration if enabled
    if alma_enabled:
        if not alma_api_base:
            raise ConfigError("ALMA_ENABLED is true but ALMA_API_BASE not set; add to .env")
        if not alma_api_key:
            raise ConfigError("ALMA_ENABLED is true but ALMA_API_KEY not set; add to .env")
        if default_system not in ("illiad", "alma", "both"):
            raise ConfigError("DEFAULT_SYSTEM must be 'illiad', 'alma', or 'both'")
    
    # Normalize pickup locations into a list, ignoring empty items.
    pickup_locations = [p.strip() for p in pickup_locations_raw.split(",") if p.strip()]
    if not pickup_locations:
        raise ConfigError("PICKUP_LOCATIONS not set or empty; add to .env")
    
    data_files_dir, results_dir, test_results_dir = _compute_paths()
    
    return Settings(
        api_base=api_base,
        api_key=api_key,
        alma_enabled=alma_enabled,
        alma_api_base=alma_api_base,
        alma_api_key=alma_api_key,
        default_system=default_system,
        pickup_locations=pickup_locations,
        data_files_dir=os.path.abspath(data_files_dir),
        results_dir=os.path.abspath(results_dir),
        test_results_dir=os.path.abspath(test_results_dir),
    )


# Single source of truth for application configuration.
# Other modules should import `settings` and reference attributes (e.g., settings.api_key).
settings: Settings = _load_settings()