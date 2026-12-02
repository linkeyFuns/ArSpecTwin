"""HTTP routing test for the additive status asset, not a browser GUI check."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, RLock, Thread
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from arspectwin.learn.m1_frozen_predictor import pin
from arspectwin.platform.m1_native_status_assets import JS
from arspectwin.platform.m1_native_status_runtime import NativeStatusPlatformRuntime


def test_overlay_route_and_source_gate_without_scientific_startup(tmp_path):
    runtime = object.__new__(NativeStatusPlatformRuntime)
    runtime.gate, runtime.stop_event, runtime.servers = RLock(), Event(), {}
    source = tmp_path / "software.txt"
    source.write_text("software only", "utf-8")
    runtime.sources = [pin(source)]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(404)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), runtime.gated_handler(Handler))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/native/app.js"
        with urlopen(url, timeout=5) as response:
            assert response.read().decode("utf-8") == JS
        source.write_text("source drift", "utf-8")
        with pytest.raises(HTTPError) as error:
            urlopen(url, timeout=5)
        assert error.value.code == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
