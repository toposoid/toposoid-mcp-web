import json
from typing import Any

from ToposoidCommon.model import TransversalState
from ToposoidCommon.InMemoryDbUtils import InMemoryDbUtils
from ToposoidCommon.LogUtils import LogUtils


LOG = LogUtils(__name__)
IN_MEMORY_DB_UTILS = InMemoryDbUtils()


class ApiTokenMiddleware:
    def __init__(self, app: Any):
        self.app = app

    async def __call__(
        self,
        scope: dict,
        receive: Any,
        send: Any,
    ) -> None:
        # HTTP以外（lifespanなど）はそのまま通す
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower():
                value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }

        header_value = (
            headers.get("x_toposoid_transversal_state")
            or headers.get("x-toposoid-transversal-state")
        )
        
        if not header_value:
            await self._send_error(
                send,
                status_code=401,
                message="TransversalState header is required",
            )
            return

        try:
            transversal_state = (
                TransversalState.model_validate_json(header_value)
            )
        except Exception as error:
            LOG.error(
                f"Invalid TransversalState: {error}",
                self._anonymous_state(),
            )

            await self._send_error(
                send,
                status_code=401,
                message="Invalid TransversalState format",
            )
            return

        try:
            token_is_valid = (
                IN_MEMORY_DB_UTILS.checkAPIToken(
                    transversal_state
                )
            )
        except Exception as error:
            LOG.error(error, transversal_state)

            await self._send_error(
                send,
                status_code=503,
                message="Authentication service unavailable",
            )
            return

        if not token_is_valid:
            LOG.error(
                "Invalid API token",
                transversal_state,
            )

            await self._send_error(
                send,
                status_code=401,
                message="Invalid API token",
            )
            return

        # 必要なら後続処理から認証情報を参照できる
        scope.setdefault("state", {})
        scope["state"]["transversal_state"] = transversal_state

        # 認証成功後、FastMCPへ処理を渡す
        await self.app(scope, receive, send)

    async def _send_error(
        self,
        send: Any,
        status_code: int,
        message: str,
    ) -> None:
        body = json.dumps(
            {
                "status": "ERROR",
                "message": message,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )

        await send(
            {
                "type": "http.response.body",
                "body": body,
            }
        )

    def _anonymous_state(self) -> TransversalState:
        return TransversalState(
            userId="ambiguous",
            username="",
            roleId=0,
            csrfToken="",
        )