from collections.abc import Callable
from typing import Any
import uuid
from flask import Flask, Response, request, current_app
from flask_sock import Sock
from simple_websocket import ConnectionClosed, Server
from markupsafe import Markup

_CDN = "https://cdn.jsdelivr.net"
_PKG = "@hotwired/turbo"
_VER = "8.0.23"


class Turbo:
    def __init__(self, app: Flask | None = None):
        self.user_id(self.default_user_id)
        self.sock: Sock | None = None
        self.clients: dict[str, list[Server]] = {}
        if app:
            self.init_app(app)

    def init_app(self, app: Flask) -> None:
        ws_route = app.config.setdefault("TURBO_WEBSOCKET_ROUTE", "/turbo-stream")
        if ws_route:
            self.sock = Sock()

            @self.sock.route(ws_route)
            def turbo_stream(ws: Server) -> None:  # pragma: no cover
                user_id = self.user_id_callback()
                if user_id not in self.clients:
                    self.clients[user_id] = []
                self.clients[user_id].append(ws)
                try:
                    while True:
                        ws.receive(timeout=10)
                except (BrokenPipeError, ConnectionClosed):
                    self.clients[user_id].remove(ws)
                    if not self.clients[user_id]:
                        del self.clients[user_id]

            self.sock.init_app(app)
        app.context_processor(self.context_processor)

    def turbo(self, version: str = _VER, url: str | None = None) -> Markup:
        """Add turbo.js to the page.

        This method is accessible in template files as ``turbo``. You must add
        ``{{ turbo() }}`` in the ``<head>`` section of your main template to
        activate turbo.js.

        :param version: the version of turbo.js to load.
        :param url: The URL for the turbo.js library, or ``None`` to use the
                    default version and CDN.
        """
        if url is None:
            v = ""
            if version is not None:
                v = f"@{version}"
            url = f"{_CDN}/npm/{_PKG}{v}/dist/turbo.es2017-umd.js"
        ws_route = current_app.config.get("TURBO_WEBSOCKET_ROUTE", "/turbo-stream")
        if ws_route:
            return Markup(f"""<script src="{url}"></script>
<script>Turbo.connectStreamSource(new WebSocket(`ws${{location.protocol.substring(4)}}//${{location.host}}{ws_route}`));</script>
""")  # noqa: E501
        else:
            return Markup(f'<script type="module" src="{url}"></script>')

    def user_id(self, f: Callable[..., Any]) -> Callable[..., Any]:
        """Configure an application-specific user id generator, to allow the
        application to push updates over WebSocket to individual clients.

        Example::

            @turbo.user_id
            def get_user_id():
                return current_user.id
        """
        self.user_id_callback = f
        return f

    def default_user_id(self) -> str:  # pragma: no cover
        """Default user id generator. An application-specific function can be
        configured with the ``@user_id`` decorator."""
        return uuid.uuid4().hex

    def context_processor(self) -> dict[str, Any]:
        return {"turbo": self.turbo}

    def requested_frame(self) -> str | None:
        """Returns the target frame the client expects, or ``None``."""
        return request.headers.get("Turbo-Frame")

    def can_stream(self) -> bool:
        """Returns ``True`` if the client accepts turbo stream responses."""
        stream_mimetype = "text/vnd.turbo-stream.html"
        best = request.accept_mimetypes.best_match([stream_mimetype, "text/html"])
        return best == stream_mimetype

    def can_push(self, to: str | None = None) -> bool:
        """Returns ``True`` if the client accepts turbo stream updates over
        WebSocket.

        :param to: the id of the client. If not given then the answer
                   is ``True`` if there is at least one client listening to
                   updates over WebSocket.
        """
        if to is None:
            return self.clients != {}
        return to in self.clients

    def _make_stream(
        self, action: str, content: str, target: str, multiple: bool
    ) -> str:
        return (
            f'<turbo-stream action="{action}" '
            f'{"targets" if multiple else "target"}="{target}">'
            f"<template>{content}</template></turbo-stream>"
        )

    def append(self, content: str, target: str, multiple: bool = False) -> str:
        """Create an append stream.

        :param content: the HTML content to include in the stream.
        :param target: the target ID or CSS query selector for this change.
        :param multiple: set to ``True`` when ``target`` references multiple
                         elements.
        """
        return self._make_stream("append", content, target, multiple)

    def prepend(self, content: str, target: str, multiple: bool = False) -> str:
        """Create a prepend stream.

        :param content: the HTML content to include in the stream.
        :param target: the target ID or CSS query selector for this change.
        :param multiple: set to ``True`` when ``target`` references multiple
                         elements.
        """
        return self._make_stream("prepend", content, target, multiple)

    def replace(self, content: str, target: str, multiple: bool = False) -> str:
        """Create a replace stream.

        :param content: the HTML content to include in the stream.
        :param target: the target ID or CSS query selector for this change.
        :param multiple: set to ``True`` when ``target`` references multiple
                         elements.
        """
        return self._make_stream("replace", content, target, multiple)

    def update(self, content: str, target: str, multiple: bool = False) -> str:
        """Create an update stream.

        :param content: the HTML content to include in the stream.
        :param target: the target ID or CSS query selector for this change.
        :param multiple: set to ``True`` when ``target`` references multiple
                         elements.
        """
        return self._make_stream("update", content, target, multiple)

    def remove(self, target: str, multiple: bool = False) -> str:
        """Create a remove stream.

        :param target: the target ID or CSS query selector for this change.
        :param multiple: set to ``True`` when ``target`` references multiple
                         elements.
        """
        return self._make_stream("remove", "", target, multiple)

    def after(self, content: str, target: str, multiple: bool = False) -> str:
        """Create an after stream.

        :param content: the HTML content to include in the stream.
        :param target: the target ID or CSS query selector for this change.
        :param multiple: set to ``True`` when ``target`` references multiple
                         elements.
        """
        return self._make_stream("after", content, target, multiple)

    def before(self, content: str, target: str, multiple: bool = False) -> str:
        """Create an before stream.

        :param content: the HTML content to include in the stream.
        :param target: the target ID or CSS query selector for this change.
        :param multiple: set to ``True`` when ``target`` references multiple
                         elements.
        """
        return self._make_stream("before", content, target, multiple)

    def stream(self, stream: str | list[str]) -> Response:
        """Create a turbo stream response.

        :param stream: one or a list of streamed responses generated by the
                       ``append()``, ``prepend()``, ``replace()``, ``update()``
                       and ``remove()`` methods.
        """
        return current_app.response_class(stream, mimetype="text/vnd.turbo-stream.html")

    def push(self, stream: str | list[str], to: str | list[str] | None = None) -> None:
        """Push a turbo stream update over WebSocket to one or more clients.

        :param stream: one or a list of stream updates generated by the
                       ``append()``, ``prepend()``, ``replace()``, ``update()``
                       and ``remove()`` methods.
        :param to: the id of the target client. Set to ``None`` to send to all
                   connected clients, or to a list of ids to target multiple
                   clients.
        """
        tos: list[str]
        if to is None:
            tos = list(self.clients.keys())
        elif not hasattr(to, "__len__") or isinstance(to, str):
            tos = [to]  # type: ignore[list-item]
        else:
            tos = to
        streams: str
        if hasattr(stream, "__len__") and not isinstance(stream, str):
            streams = "".join(stream)
        else:
            streams = stream  # type: ignore[assignment]
        for recipient in tos:
            for ws in self.clients[recipient]:
                try:
                    ws.send(streams)
                except (BrokenPipeError, ConnectionClosed):  # pragma: no cover
                    pass
