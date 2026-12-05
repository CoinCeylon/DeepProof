"""Bound request bodies before JSON parsing."""

from starlette.responses import JSONResponse


class MidnightBodyLimitMiddleware:

    def __init__(self, app, max_bytes=4096):
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("Invalid body limit")

        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or not scope["path"].startswith(
                "/api/midnight/requests/"
            )
        ):
            await self.app(scope, receive, send)
            return

        async def reject():
            response = JSONResponse(
                status_code=413,
                content={
                    "detail": {
                        "code": "REQUEST_TOO_LARGE"
                    }
                },
                headers={"Cache-Control": "no-store"},
            )

            await response(scope, receive, send)

        for name, value in scope.get("headers", []):
            if name.lower() == b"content-length":
                try:
                    length = int(value)
                except ValueError:
                    await reject()
                    return

                if length < 0 or length > self.max_bytes:
                    await reject()
                    return

        body = bytearray()

        while True:
            message = await receive()

            if message["type"] == "http.disconnect":
                return

            chunk = message.get("body", b"")

            if len(body) + len(chunk) > self.max_bytes:
                await reject()
                return

            body.extend(chunk)

            if not message.get("more_body", False):
                break

        delivered = False

        async def bounded_receive():
            nonlocal delivered

            if not delivered:
                delivered = True

                return {
                    "type": "http.request",
                    "body": bytes(body),
                    "more_body": False,
                }

            return await receive()

        await self.app(scope, bounded_receive, send)
