"""All the time: answer Claude's questions about the logs. Its service runs this.

  miharu jobs connector

Off until [connector] is in miharu.toml. Set it up with: miharu setup connector
It listens on this server only. The web server in front of it gives it its address and HTTPS.
"""

from __future__ import annotations

import argparse
import sys

from miharu.config import get_settings, load_reading_config
from miharu.exceptions.errors import ConfigError
from miharu.files import data_dir


def main() -> int:
    argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0]).parse_args()
    config = load_reading_config()
    if config.connector is None:
        raise ConfigError("the connector is off. Turn it on with: miharu setup connector")
    try:
        import uvicorn

        from miharu.connector.password import Password
        from miharu.connector.server import make_app
        from miharu.connector.store import Store
    except ImportError as exc:
        raise ConfigError(f'{exc.name} is missing. Install it with: pip install "miharu[connector]"') from None
    folder = data_dir() / "connector"
    password = Password(folder)
    if not password.exists():
        raise ConfigError("there is no password yet. Make one with: miharu setup connector")
    store = Store((get_settings().state_dir or folder) / "signed-in.json")
    app = make_app(config, config.connector, data_dir() / "digest", password, store)
    # no access log: the addresses hold sign-in codes
    uvicorn.run(app, host="127.0.0.1", port=config.connector.port, access_log=False, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
