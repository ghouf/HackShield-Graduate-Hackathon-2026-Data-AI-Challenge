"""Local browser UI. Run with python -m vericlaim.ui."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from typing import BinaryIO
from urllib.parse import urlsplit

from .demo import benchmark_photo, evaluation, rejected_example, vision_benchmark
from .orchestrator import DATA, PACK, run
from .vision import OllamaVision


WEB = Path(__file__).with_name("web")
DEMO = DATA / "CLM-SYN-057"
ASSETS = {
    "/": (WEB / "index.html", "text/html; charset=utf-8"),
    "/style.css": (WEB / "style.css", "text/css; charset=utf-8"),
    "/app.js": (WEB / "app.js", "text/javascript; charset=utf-8"),
    "/demo.js": (WEB / "demo.js", "text/javascript; charset=utf-8"),
    "/showcase.js": (WEB / "showcase.js", "text/javascript; charset=utf-8"),
    "/demo.css": (WEB / "demo.css", "text/css; charset=utf-8"),
    "/shield.svg": (WEB / "shield.svg", "image/svg+xml"),
    "/overview.png": (DEMO / "photos/left-rear-overview.png", "image/png"),
    "/detail.png": (DEMO / "photos/left-rear-detail.png", "image/png"),
}
MAX_BYTES = 64 * 1024 * 1024
MAX_FILES = 150
MAX_MANIFEST = 128 * 1024
UPLOAD_TYPE = "application/vnd.vericlaim.folder"


def save_folder(stream: BinaryIO, length: int, root: Path) -> None:
    """Read a one-line JSON manifest followed by the original file bytes in order."""
    header = stream.readline(min(length, MAX_MANIFEST))
    if not header.endswith(b"\n"):
        raise ValueError("Invalid or oversized file list.")
    entries = json.loads(header)
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_FILES:
        raise ValueError(f"Choose a folder with 1 to {MAX_FILES} files.")

    remaining = length - len(header)
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("Invalid file entry.")
        name, size = item.get("path"), item.get("size")
        if not isinstance(name, str) or type(size) is not int or not 0 <= size <= remaining:
            raise ValueError("Invalid file name or size.")
        parts = name.split("/")
        if (
            len(parts) > 32
            or any(
                not part or part.startswith(".") or part.endswith((".", " "))
                or any(c in part for c in '\\:*?"<>|\0')
                or PureWindowsPath(part).is_reserved()
                for part in parts
            )
        ):
            raise ValueError("Use relative file paths inside a single claim folder.")
        target = root.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            remaining -= size
            while size:
                chunk = stream.read(min(size, 1024 * 1024))
                if not chunk:
                    raise ValueError(f"Incomplete upload for {name}. Try selecting the folder again.")
                output.write(chunk)
                size -= len(chunk)
    if remaining:
        raise ValueError("The upload size does not match the file list.")


class ClaimServer(ThreadingHTTPServer):
    vision = OllamaVision()


class ClaimHandler(BaseHTTPRequestHandler):
    timeout = 45

    def analyze(self, folder: Path, *, trace=False) -> list[dict]:
        return run(folder, vision=getattr(self.server, "vision", None), trace=trace)

    def local_request(self) -> bool:
        port = self.server.server_port
        host = self.headers.get("Host", "")
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"} and self.headers.get(
            "Origin", f"http://{host}"
        ) == f"http://{host}"

    def send_body(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; "
            "base-uri 'none'; object-src 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, value, status=200) -> None:
        self.send_body(status, json.dumps(value, allow_nan=False).encode(), "application/json")

    def do_GET(self) -> None:
        if not self.local_request():
            self.send_json({"error": "Use the local VeriClaim address."}, 403)
            return
        try:
            url = urlsplit(self.path)
            if url.path in ASSETS:
                path, content_type = ASSETS[url.path]
                self.send_body(200, path.read_bytes(), content_type)
            elif url.path in {"/api/demo", "/api/cases"}:
                self.send_json(self.analyze(DEMO if url.path == "/api/demo" else PACK, trace=url.query == "trace=1"))
            elif url.path == "/api/evaluation":
                self.send_json(evaluation())
            elif url.path == "/api/vision-benchmark":
                self.send_json(vision_benchmark())
            elif url.path.startswith("/benchmark-photo/"):
                path = benchmark_photo(url.path.removeprefix("/benchmark-photo/"))
                if path and path.is_file():
                    self.send_body(200, path.read_bytes(), "image/jpeg")
                else:
                    self.send_json({"error": "Local benchmark photo unavailable."}, 404)
            elif url.path == "/api/error":
                self.send_json(rejected_example())
            else:
                self.send_json({"error": "Unknown resource."}, 404)
        except (ValueError, OSError) as exc:
            self.send_json({"error": f"Could not load this sample. {exc}"}, 400)

    def do_POST(self) -> None:
        if not self.local_request():
            self.send_json({"error": "Use the local VeriClaim address."}, 403)
            return
        url = urlsplit(self.path)
        if url.path != "/api/analyze":
            self.send_json({"error": "Unknown resource."}, 404)
            return
        if self.headers.get("Content-Type") != UPLOAD_TYPE:
            self.send_json({"error": "Select a claim folder in the inspector."}, 415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BYTES:
                self.send_json({"error": "Choose a nonempty folder under 64 MB."}, 413)
                return
            with TemporaryDirectory(prefix="vericlaim-") as temp:
                folder = Path(temp)
                save_folder(self.rfile, length, folder)
                rows = self.analyze(folder, trace=url.query == "trace=1")
            self.send_json(rows)
        except json.JSONDecodeError as exc:
            self.send_json({"error": f"Invalid JSON at line {exc.lineno}, column {exc.colno}."}, 400)
        except (OSError, ValueError, RecursionError) as exc:
            message = str(exc)
            if message.startswith("No JSON claim form"):
                message = "No claim form found. Include a JSON file with claim_id and incident."
            elif isinstance(exc, OSError):
                message = "Could not read the folder. Check for duplicate paths or unreadable files."
            self.send_json({"error": message}, 400)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="Open the inspector in your browser")
    args = parser.parse_args()
    with ClaimServer(("127.0.0.1", args.port), ClaimHandler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"VeriClaim is running at {url}\nPress Ctrl+C to stop.", flush=True)
        if args.open:
            import webbrowser

            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
