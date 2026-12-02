"""Latest frozen M1 prediction browser and durable single-row CLI inference."""

from __future__ import annotations

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.learn.m1_prediction_browser import PredictionBrowser, PredictRequest, create_server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "predict"))
    parser.add_argument("config", type=Path)
    parser.add_argument(
        "output", type=Path, help="new independent session directory; never overwrite"
    )
    parser.add_argument("--port", type=int)
    parser.add_argument("--row", type=int)
    parser.add_argument("--model")
    args = parser.parse_args()
    if args.command == "predict" and (args.row is None or args.model is None):
        parser.error("predict requires --row and --model")
    app = PredictionBrowser(args.config)
    app.reserve(args.output)
    if args.command == "predict":
        print(
            canonical(app.predict(PredictRequest(row_index=args.row, model_id=args.model))).decode()
        )
        return
    server = create_server(app, args.port)
    print(f"ArSpecTwin: http://127.0.0.1:{server.server_port}/", flush=True)
    print(f"Receipts: {app.output}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
