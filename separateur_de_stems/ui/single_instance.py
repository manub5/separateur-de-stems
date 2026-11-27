"""Per-session Qt local relay for desktop launch requests."""

import hashlib
import json
import os
from pathlib import Path
import stat
import time

from PySide6.QtCore import QLockFile, QStandardPaths, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket

_REQUEST_LIMIT = 64 * 1024
_REPLY_LIMIT = _REQUEST_LIMIT + 1024
_TIMEOUT_MS = 3000


def _encode(payload):
    return json.dumps(payload, separators=(",", ":")).encode("ascii") + b"\n"


def _decode(stream, limit):
    return json.loads(bytes(stream.readLine(limit + 1)))


class SingleInstance:
    """Hold the startup lock until after the primary's local server is closed."""

    def __enter__(self):
        runtime = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
        if not runtime:
            raise RuntimeError("No Qt runtime directory for the desktop application.")
        directory = Path(runtime)
        info = directory.stat()
        if info.st_uid != os.getuid() or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
            raise RuntimeError(f"Qt runtime directory is not private: {directory}")
        # XCB is the default backend. The same display is inherited by apps
        # launched from KDE or a user service, even when logind metadata differs.
        session = (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
                   or os.environ.get("XDG_SESSION_ID") or "default")
        token = hashlib.sha256(os.fsencode(session)).hexdigest()[:20]
        basename = f"stems-{token}"
        self._lock = QLockFile(str(directory / f"{basename}.lock"))
        self._lock.setStaleLockTime(0)
        self._server = None
        self._directory_fd = None
        self._socket_path = directory / f"{basename}.sock"
        self._address = str(self._socket_path)
        if len(os.fsencode(self._address)) >= 108:
            # Linux limits the Unix socket address, even inside a private runtime.
            self._directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            self._address = f"/proc/self/fd/{self._directory_fd}/{basename}.sock"
        return self

    def __exit__(self, *_):
        if self._server is not None:
            self._server.close()
            self._server = None
        if self._lock.isLocked():
            self._lock.unlock()
        if self._directory_fd is not None:
            os.close(self._directory_fd)

    def route(self, paths: list[str]) -> dict | None:
        """Return None for the primary, or send one request and return its reply."""
        deadline = time.monotonic() + _TIMEOUT_MS / 1000
        while time.monotonic() < deadline:
            if self._lock.tryLock(0):
                return None
            if self._lock.error() != QLockFile.LockError.LockFailedError:
                raise RuntimeError("Could not lock the desktop application.")
            client = QLocalSocket()
            client.setReadBufferSize(_REPLY_LIMIT + 1)
            client.connectToServer(self._address)
            if client.waitForConnected(50):
                # After connecting, delivery can be ambiguous; never retry a send.
                return self._exchange(client, paths)
            client.abort()
            time.sleep(0.025)
        raise RuntimeError("Could not reach the existing separator window.")

    @staticmethod
    def _exchange(client, paths):
        request = _encode(paths)
        if len(request) > _REQUEST_LIMIT:
            raise RuntimeError("Too many file paths for one launch request.")
        if client.write(request) != len(request):
            raise RuntimeError("Could not send files to the existing separator window.")
        deadline = time.monotonic() + _TIMEOUT_MS / 1000
        while client.bytesToWrite():
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            if not remaining or not client.waitForBytesWritten(remaining):
                raise RuntimeError("File delivery could not be confirmed.")
        while not client.canReadLine() and client.bytesAvailable() < _REPLY_LIMIT:
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            if not remaining or not client.waitForReadyRead(remaining):
                break
        if client.canReadLine() and client.bytesAvailable() <= _REPLY_LIMIT:
            reply = _decode(client, _REPLY_LIMIT)
            if (isinstance(reply, dict) and reply.get("status") in ("ok", "closing", "invalid")
                    and isinstance(reply.get("rejected"), list)):
                return reply
        raise RuntimeError("File delivery could not be confirmed.")

    def listen(self, receive) -> None:
        if not self._lock.isLocked():
            raise RuntimeError("Only the primary separator may open its server.")
        try:
            mode = self._socket_path.lstat().st_mode
        except FileNotFoundError:
            pass
        else:
            if not stat.S_ISSOCK(mode) or not QLocalServer.removeServer(self._address):
                raise RuntimeError(f"Could not recover the separator socket: {self._socket_path}")
        server = QLocalServer()
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not server.listen(self._address):
            raise RuntimeError(f"Could not open the separator server: {server.errorString()}")
        self._server = server
        server.newConnection.connect(lambda: self._accept(receive))

    def _accept(self, receive):
        while self._server.hasPendingConnections():
            peer = self._server.nextPendingConnection()
            peer.setReadBufferSize(_REQUEST_LIMIT + 1)
            peer.disconnected.connect(peer.deleteLater)
            peer.readyRead.connect(lambda socket=peer: self._respond(socket, receive))
            QTimer.singleShot(_TIMEOUT_MS, peer, peer.abort)
            self._respond(peer, receive)

    @staticmethod
    def _respond(peer, receive):
        if not peer.canReadLine():
            if peer.bytesAvailable() >= _REQUEST_LIMIT:
                peer.abort()
            return
        # Handle at most one request per connection.
        peer.readyRead.disconnect()
        try:
            if peer.bytesAvailable() > _REQUEST_LIMIT:
                raise ValueError("Request too large")
            paths = _decode(peer, _REQUEST_LIMIT)
            if not isinstance(paths, list) or not all(
                isinstance(path, str) and "\0" not in path and os.path.isabs(path)
                for path in paths
            ):
                raise ValueError("Expected absolute file paths")
        except (UnicodeError, ValueError, RecursionError):
            reply = {"status": "invalid", "added": [], "rejected": []}
        else:
            reply = receive(paths)
        peer.write(_encode(reply))
        peer.disconnectFromServer()
