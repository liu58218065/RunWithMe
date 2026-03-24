"""
Local log viewer API and static frontend hosting.
Set LOG_ROOT to the directory containing log files (default: ../logs relative to repo).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

# Max bytes to read into memory for line-based slicing (offset/limit)
MAX_SLICE_BYTES = 5 * 1024 * 1024
# Above this size, full-file reads for offset/limit are rejected unless using tail
MAX_FILE_BYTES = 10 * 1024 * 1024

_BACKEND_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _BACKEND_DIR.parent
_DEFAULT_LOG_ROOT = _REPO_ROOT / "logs"

LOG_ROOT = Path(os.environ.get("LOG_ROOT", str(_DEFAULT_LOG_ROOT))).resolve()
FRONTEND_DIR = _REPO_ROOT / "frontend"

app = Flask(__name__)


def _invalid_name(name: str) -> bool:
    if not name or name in (".", ".."):
        return True
    if "/" in name or "\\" in name:
        return True
    if Path(name).name != name:
        return True
    return False


def _safe_file_path(name: str) -> Path | None:
    if _invalid_name(name):
        return None
    root = LOG_ROOT.resolve()
    candidate = (root / name).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return candidate


def _decode_text(raw: bytes) -> tuple[str, str]:
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8"


def _read_tail_from_file(path: Path, n: int, max_bytes: int = 2 * 1024 * 1024) -> tuple[list[str], str]:
    """Return last n lines (best-effort) and detected encoding label."""
    size = path.stat().st_size
    if size == 0:
        return [], "utf-8"
    to_read = min(size, max_bytes)
    with path.open("rb") as f:
        f.seek(size - to_read)
        raw = f.read()
    text, enc = _decode_text(raw)
    lines = text.splitlines()
    if size > to_read and lines:
        lines = lines[1:]
    if n <= 0:
        return [], enc
    return (lines[-n:] if len(lines) > n else lines), enc


@app.route("/")
def index() -> Response:
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/css/<path:filename>")
def css(filename: str) -> Response:
    return send_from_directory(FRONTEND_DIR / "css", filename)


@app.route("/js/<path:filename>")
def js(filename: str) -> Response:
    return send_from_directory(FRONTEND_DIR / "js", filename)


def _openapi_spec() -> dict:
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Log viewer API",
            "version": "1.0.0",
            "description": "List and read log files under LOG_ROOT.",
        },
        "servers": [{"url": "/", "description": "Current server"}],
        "paths": {
            "/api/files": {
                "get": {
                    "summary": "List log files",
                    "operationId": "listFiles",
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "files": {
                                                "type": "array",
                                                "items": {
                                                    "type": "object",
                                                    "properties": {
                                                        "name": {"type": "string"},
                                                        "size": {"type": "integer"},
                                                        "mtime": {"type": "string"},
                                                    },
                                                },
                                            },
                                            "log_root": {"type": "string"},
                                        },
                                    }
                                }
                            },
                        },
                        "500": {"description": "LOG_ROOT missing or not a directory"},
                    },
                }
            },
            "/api/files/{name}": {
                "get": {
                    "summary": "Read log file (tail or line slice)",
                    "operationId": "getFileContent",
                    "parameters": [
                        {
                            "name": "name",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                            "description": "File name under LOG_ROOT (no subpaths)",
                        },
                        {
                            "name": "tail",
                            "in": "query",
                            "required": False,
                            "schema": {"type": "integer", "minimum": 0},
                            "description": "If set, return only the last N lines",
                        },
                        {
                            "name": "offset",
                            "in": "query",
                            "required": False,
                            "schema": {"type": "integer", "minimum": 0},
                            "description": "Line offset (0-based) when not using tail",
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "required": False,
                            "schema": {"type": "integer", "minimum": 0},
                            "description": "Max lines when not using tail",
                        },
                    ],
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "name": {"type": "string"},
                                            "lines": {
                                                "type": "array",
                                                "items": {"type": "string"},
                                            },
                                            "total_lines": {
                                                "oneOf": [
                                                    {"type": "integer"},
                                                    {"type": "null"},
                                                ]
                                            },
                                            "encoding": {"type": "string"},
                                            "mode": {
                                                "type": "string",
                                                "enum": ["tail", "slice"],
                                            },
                                            "tail": {"type": "integer"},
                                            "offset": {"type": "integer"},
                                            "limit": {"type": "integer"},
                                            "size": {"type": "integer"},
                                        },
                                    }
                                }
                            },
                        },
                        "400": {"description": "Bad query"},
                        "404": {"description": "Not found or invalid name"},
                        "413": {"description": "File too large for requested read mode"},
                    },
                }
            },
        },
    }


@app.route("/api/openapi.json", methods=["GET"])
def openapi_json() -> Response:
    return Response(
        json.dumps(_openapi_spec(), ensure_ascii=False, indent=2),
        mimetype="application/json",
    )


@app.route("/docs", methods=["GET"])
def openapi_docs() -> Response:
    html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>API 文档</title>
  <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css" crossorigin="anonymous" />
  <style>body{margin:0}</style>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js" crossorigin="anonymous"></script>
  <script>
    window.onload = function () {
      window.ui = SwaggerUIBundle({
        url: "/api/openapi.json",
        dom_id: "#swagger-ui",
        deepLinking: true,
        presets: [SwaggerUIBundle.presets.apis],
      });
    };
  </script>
</body>
</html>"""
    return Response(html, mimetype="text/html; charset=utf-8")


@app.route("/api/files", methods=["GET"])
def list_files() -> tuple[Response, int]:
    if not LOG_ROOT.is_dir():
        return jsonify(error=f"LOG_ROOT is not a directory: {LOG_ROOT}"), 500
    items = []
    for p in sorted(LOG_ROOT.iterdir(), key=lambda x: x.name.lower()):
        if not p.is_file():
            continue
        st = p.stat()
        items.append(
            {
                "name": p.name,
                "size": st.st_size,
                "mtime": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
            }
        )
    return jsonify(files=items, log_root=str(LOG_ROOT)), 200


@app.route("/api/files/<name>", methods=["GET"])
def get_file_content(name: str) -> tuple[Response, int]:
    path = _safe_file_path(name)
    if path is None:
        return jsonify(error="file not found or invalid name"), 404

    st = path.stat()
    tail = request.args.get("tail", type=int)
    offset = request.args.get("offset", type=int, default=0)
    limit = request.args.get("limit", type=int)

    if offset < 0:
        return jsonify(error="offset must be >= 0"), 400
    if limit is not None and limit < 0:
        return jsonify(error="limit must be >= 0"), 400

    if tail is not None:
        if tail < 0:
            return jsonify(error="tail must be >= 0"), 400
        lines, encoding = _read_tail_from_file(path, tail)
        return (
            jsonify(
                name=name,
                lines=lines,
                total_lines=None,
                encoding=encoding,
                mode="tail",
                tail=tail,
                size=st.st_size,
            ),
            200,
        )

    if st.st_size > MAX_FILE_BYTES:
        return (
            jsonify(
                error="file too large for full read; use ?tail=N",
                size=st.st_size,
                max_bytes=MAX_FILE_BYTES,
            ),
            413,
        )

    raw = path.read_bytes()
    if st.st_size > MAX_SLICE_BYTES and (offset > 0 or limit is not None):
        return (
            jsonify(
                error="file too large for offset/limit; use ?tail=N or smaller file",
                size=st.st_size,
            ),
            413,
        )

    text, encoding = _decode_text(raw)
    all_lines = text.splitlines()
    total = len(all_lines)
    end = total if limit is None else min(offset + limit, total)
    slice_lines = all_lines[offset:end]

    return (
        jsonify(
            name=name,
            lines=slice_lines,
            total_lines=total,
            encoding=encoding,
            mode="slice",
            offset=offset,
            limit=limit,
            size=st.st_size,
        ),
        200,
    )


def main() -> None:
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")


if __name__ == "__main__":
    main()
