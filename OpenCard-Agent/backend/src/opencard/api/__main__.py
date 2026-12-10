"""Start the loopback mobile API; authentication does not require model credentials."""

import argparse
import os
from pathlib import Path

import uvicorn

from opencard.agents import DeepSeekClient
from opencard.auth import AuthService
from opencard.auth.storage import directory
from opencard.contracts.internal import ToolchainConfig
from opencard.execution.doctor import inspect_environment

from .app import create_app
from .gateway import UserTaskGateway


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--state-root", "--task-root", dest="state_root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8812)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port")
    root = directory(args.state_root)
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    sdk = Path(os.environ.get("OPENCARD_SDK_ROOT", str(Path.home() / "Library/OpenHarmony/Sdk")))
    contents = Path(
        os.environ.get("OPENCARD_DEVECO_CONTENTS", "/Applications/DevEco-Studio.app/Contents")
    )
    config = ToolchainConfig(contents, sdk)
    configured = bool(
        key and sdk.is_dir() and contents.is_dir() and inspect_environment(config).status == "PASS"
    )
    gateway = UserTaskGateway(
        root,
        args.project_root,
        lambda: DeepSeekClient(key),
        config=config if configured else None,
        enabled=configured,
    )
    app = create_app(AuthService(root / "auth.sqlite3"), gateway)
    uvicorn.run(
        app, host="127.0.0.1", port=args.port, workers=1, access_log=False, proxy_headers=False
    )


if __name__ == "__main__":
    main()
