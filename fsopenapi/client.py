import os

import json
import logging
import time
import uuid
from urllib.parse import urlparse

import requests
from .auth import SessionManager, validate_request_timeout
from .crypto import CryptoManager
from .exceptions import APIError
from .lang import build_lang_header, resolve_lang_from_env, resolve_ssl_verify
from .logging_utils import get_sdk_logger, log_event, sanitize_payload


def _build_hmac_query_string(params):
    """构造规范串的 query 行（与网关 buildSortedQueryString 对齐）。

    保留全部同名参数的真实值，先按参数名 ASCII 升序、同名再按参数值 ASCII 升序
    排列后拼接（如 currencyList=["USD","HKD"] -> currencyList=HKD&currencyList=USD）。
    """
    if not params:
        return ""
    pairs = []
    for key, value in params.items():
        if value is None:
            continue
        key = str(key)
        if isinstance(value, (list, tuple)):
            values = [str(item) for item in value if item is not None]
        else:
            values = [str(value)]
        for item in values:
            pairs.append((key, item))
    pairs.sort(key=lambda pair: (pair[0], pair[1]))
    return "&".join(f"{key}={value}" for key, value in pairs)


class OpenAPIClient:
    def __init__(
        self,
        base_url=None,
        api_key=None,
        logger=None,
        logging_enable=False,
        log_body=False,
        ssl_verify=None,
        api_prefix=None,
        auth_mode=None,
        secret=None,
        channel=None,
        request_timeout=(5, 30),
    ):
        resolved_base_url = base_url or os.getenv("FSOPENAPI_BASE_URL")
        resolved_api_key = api_key or os.getenv("FSOPENAPI_API_KEY")

        if not resolved_base_url:
            raise ValueError("base_url is required. Please pass it explicitly or set FSOPENAPI_BASE_URL")
        if not resolved_api_key:
            raise ValueError("api_key is required. Please pass it explicitly or set FSOPENAPI_API_KEY")

        self.base_url = resolved_base_url.rstrip('/')
        self.api_key = resolved_api_key
        self.request_timeout = validate_request_timeout(request_timeout)
        self.logger = get_sdk_logger(logger)
        self.logging_enable = logging_enable
        self.log_body = log_body
        self.lang = resolve_lang_from_env()
        self.ssl_verify = resolve_ssl_verify(ssl_verify)

        # 鉴权模式：ecdh（默认，会话+请求体加密）或 hmac（EAM 机构全委，无会话、无请求体加密）。
        resolved_auth_mode = (auth_mode or os.getenv("FSOPENAPI_AUTH_MODE") or "ecdh").strip().lower()
        if resolved_auth_mode not in ("ecdh", "hmac"):
            raise ValueError("auth_mode must be 'ecdh' or 'hmac'")
        self.auth_mode = resolved_auth_mode
        self.secret = (secret or os.getenv("FSOPENAPI_SECRET") or "").strip()
        self.channel = (channel or os.getenv("FSOPENAPI_CHANNEL") or "").strip()
        if self.auth_mode == "hmac":
            if not self.secret:
                raise ValueError("secret is required for hmac auth (or set FSOPENAPI_SECRET)")
            if not self.channel:
                raise ValueError("channel is required for hmac auth (or set FSOPENAPI_CHANNEL)")

        if api_prefix is None:
            if self.auth_mode == "hmac":
                # HMAC Key 只能访问 /api/ops/v1。
                api_prefix = "/api/ops"
            else:
                sdk_type = os.getenv("SDK_TYPE", "").strip().lower()
                api_prefix = "/api/ops" if sdk_type == "ops" else "/api"
        self.api_prefix = api_prefix.rstrip("/") if api_prefix else "/api"
        if self.auth_mode == "hmac" and self.api_prefix != "/api/ops":
            raise ValueError("hmac auth only supports /api/ops; set SDK_TYPE=ops or api_prefix='/api/ops'")

        self.auth_manager = None
        if self.auth_mode == "ecdh":
            self.auth_manager = SessionManager(
                self.base_url,
                resolved_api_key,
                lang=self.lang,
                logger=self.logger,
                logging_enable=logging_enable,
                ssl_verify=self.ssl_verify,
                api_prefix=self.api_prefix,
                request_timeout=self.request_timeout,
            )
        self._http_session = requests.Session()
        self._http_session.verify = self.ssl_verify

        parsed_url = urlparse(self.base_url)
        self.host = parsed_url.netloc
        self.base_path = parsed_url.path.rstrip('/')

    def _log(self, level, event, **fields):
        if not self.logging_enable:
            return
        log_event(self.logger, level, event, **fields)

    def _build_request_log_fields(self, data=None, params=None):
        fields = {}
        if self.log_body:
            if data is not None:
                fields["request_body"] = sanitize_payload(data)
            if params:
                fields["query_params"] = sanitize_payload(params)
        return fields

    def _build_response_log_fields(self, data=None, response_text=None):
        fields = {}
        if not self.log_body:
            return fields

        if data is not None:
            fields["response_body"] = sanitize_payload(data)
        elif response_text is not None:
            fields["response_text"] = response_text
        return fields

    def _build_common_headers(self) -> dict:
        return build_lang_header(self.lang)

    def _request(self, method, path, data=None, params=None, raw=False):
        if not path:
            raise ValueError("path is required")
        if self.auth_mode == "hmac":
            return self._request_hmac(method, path, data=data, params=params, raw=raw)
        return self._request_ecdh(method, path, data=data, params=params, raw=raw)

    def _request_ecdh(self, method, path, data=None, params=None, raw=False):
        """发送带 ECDH 会话签名与请求体加密的请求"""
        if not path:
            raise ValueError("path is required")

        start_time = time.time()
        request_path = f"{self.api_prefix}{path if path.startswith('/') else f'/{path}'}"

        url = f"{self.base_url}{request_path}"

        session_id, signing_key, encryption_key = self.auth_manager.get_valid_session()

        timestamp = str(int(time.time() * 1000))
        request_id = str(uuid.uuid4())
        nonce = str(uuid.uuid4().hex)

        # ECDH 与 HMAC 共用网关 buildSortedQueryString 的规范串规则（保留同名多值，按名、值排序）。
        query_str = _build_hmac_query_string(params)

        full_sign_path = f"{self.base_path}{request_path}"

        is_market_path = request_path == "/market/" or "/optmarket/" in request_path  
        is_encrypted = data is not None and not is_market_path

        # 构造统一的请求 Payload
        req_payload = {
            "encrypted": False,
            "content": data if data is not None else {}
        }

        if is_encrypted:
            plaintext_bytes = json.dumps(data, separators=(',', ':')).encode('utf-8')
            aad_str = CryptoManager.build_response_aad(session_id, timestamp, nonce)

            iv_b64, ciphertext_b64, tag_b64 = CryptoManager.encrypt_body(
                encryption_key, plaintext_bytes, aad_str.encode('utf-8')
            )

            req_payload = {
                "encrypted": True,
                "iv": iv_b64,
                "tag": tag_b64,
                "content": ciphertext_b64,
            }

        final_body_bytes = json.dumps(req_payload, separators=(',', ':')).encode('utf-8')

        signature = CryptoManager.sign(
            session_key=signing_key,
            method=method,
            path=full_sign_path,
            query=query_str,
            timestamp=timestamp,
            nonce=nonce,
            body_bytes=final_body_bytes,
        )

        headers = {
            **self._build_common_headers(),
            "Content-Type": "application/json",
            "X-API-Key": self.api_key,
            "X-session": session_id,
            "X-Request-Id": request_id,
            "X-Request-Client": "openapi-python-sdk",
            "X-Timestamp": timestamp,
            "X-Nonce": nonce,
            "X-Signature": signature,
        }

        self._log(
            logging.INFO,
            "request_start",
            method=method,
            path=request_path,
            request_id=request_id,
            encrypted=is_encrypted,
            is_market=is_market_path,
            **self._build_request_log_fields(data=data, params=params),
        )

        try:
            response = self._http_session.request(
                method,url, data=final_body_bytes, params=params, headers=headers, timeout=self.request_timeout
            )
        except requests.RequestException:
            self._log(
                logging.ERROR,
                "request_http_error",
                method=method,
                path=request_path,
                request_id=request_id,
                encrypted=is_encrypted,
                is_market=is_market_path,
                cost_ms=round((time.time() - start_time) * 1000, 3),
                exc_info=True,
                **self._build_request_log_fields(data=data, params=params),
            )
            raise

        request_meta = {
            "method": method,
            "path": request_path,
            "request_id": request_id,
            "encrypted": is_encrypted,
            "is_market": is_market_path,
            "start_time": start_time,
            "request_fields": self._build_request_log_fields(data=data, params=params),
        }
        if raw:
            return response
        return self._handle_response(response, encryption_key, session_id, timestamp, nonce, request_meta)

    def _request_hmac(self, method, path, data=None, params=None, raw=False):
        """发送 HMAC 签名请求：无会话、无请求体加密，Secret 直接作为 HMAC key。"""
        start_time = time.time()
        request_path = f"{self.api_prefix}{path if path.startswith('/') else f'/{path}'}"
        url = f"{self.base_url}{request_path}"

        timestamp = str(int(time.time() * 1000))
        request_id = str(uuid.uuid4())
        nonce = str(uuid.uuid4().hex)

        query_str = _build_hmac_query_string(params)
        body_bytes = b""
        if data is not None:
            # 与 EAM 机构通道约定一致：业务参数包在 {encrypted:false, content:{...}} 信封里，
            # 签名对实际发送的信封原文计算。
            body_bytes = json.dumps(
                {"encrypted": False, "content": data},
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")

        full_sign_path = f"{self.base_path}{request_path}"
        signature = CryptoManager.sign(
            session_key=self.secret.encode("utf-8"),
            method=method,
            path=full_sign_path,
            query=query_str,
            timestamp=timestamp,
            nonce=nonce,
            body_bytes=body_bytes,
        )

        headers = {
            **self._build_common_headers(),
            "Content-Type": "application/json",
            "X-API-Key": self.api_key,
            "X-Request-Id": request_id,
            "X-Request-Client": "openapi-python-sdk",
            "X-Timestamp": timestamp,
            "X-Nonce": nonce,
            "X-Signature": signature,
            "X-Channel": self.channel,
        }

        self._log(
            logging.INFO,
            "request_start",
            method=method,
            path=request_path,
            request_id=request_id,
            encrypted=False,
            is_market=False,
            auth_mode="hmac",
            **self._build_request_log_fields(data=data, params=params),
        )

        try:
            response = self._http_session.request(
                method, url, data=body_bytes or None, params=params, headers=headers,
                timeout=self.request_timeout
            )
        except requests.RequestException:
            self._log(
                logging.ERROR,
                "request_http_error",
                method=method,
                path=request_path,
                request_id=request_id,
                encrypted=False,
                is_market=False,
                auth_mode="hmac",
                cost_ms=round((time.time() - start_time) * 1000, 3),
                exc_info=True,
                **self._build_request_log_fields(data=data, params=params),
            )
            raise

        if raw:
            return response
        request_meta = {
            "method": method,
            "path": request_path,
            "request_id": request_id,
            "encrypted": False,
            "is_market": False,
            "start_time": start_time,
            "request_fields": self._build_request_log_fields(data=data, params=params),
        }
        return self._handle_response(response, None, None, None, None, request_meta)

    def _handle_response(self, response, encryption_key, session_id, timestamp, nonce, request_meta):
        """统一处理响应（支持 JSON 封装格式的响应解密）"""
        cost_ms = round((time.time() - request_meta["start_time"]) * 1000, 3)
        try:
            resp_payload = response.json()
        except ValueError:
            try:
                response.raise_for_status()
            except requests.RequestException:
                self._log(
                    logging.ERROR,
                    "request_http_error",
                    method=request_meta["method"],
                    path=request_meta["path"],
                    request_id=request_meta["request_id"],
                    status_code=response.status_code,
                    encrypted=request_meta["encrypted"],
                    is_market=request_meta["is_market"],
                    cost_ms=cost_ms,
                    exc_info=True,
                    **request_meta["request_fields"],
                )
                raise
            self._log(
                logging.WARNING,
                "response_non_json",
                method=request_meta["method"],
                path=request_meta["path"],
                request_id=request_meta["request_id"],
                status_code=response.status_code,
                encrypted=request_meta["encrypted"],
                is_market=request_meta["is_market"],
                cost_ms=cost_ms,
                **request_meta["request_fields"],
                **self._build_response_log_fields(response_text=response.text),
            )
            return response.text

        if "encrypted" not in resp_payload:
            data = resp_payload
        else:
            is_encrypted = resp_payload.get("encrypted", False)
            content_obj = resp_payload.get("content")

            if is_encrypted:
                iv_b64 = resp_payload.get("iv")
                tag_b64 = resp_payload.get("tag")
                aad_str = CryptoManager.build_response_aad(session_id, timestamp, nonce)

                try:
                    decrypted_bytes = CryptoManager.decrypt_body(
                        encryption_key, iv_b64, content_obj, tag_b64, aad_str.encode('utf-8')
                    )
                except Exception as e:
                    self._log(
                        logging.ERROR,
                        "response_decrypt_failed",
                        method=request_meta["method"],
                        path=request_meta["path"],
                        request_id=request_meta["request_id"],
                        status_code=response.status_code,
                        encrypted=request_meta["encrypted"],
                        is_market=request_meta["is_market"],
                        cost_ms=cost_ms,
                        error_message=str(e),
                        exc_info=True,
                        **request_meta["request_fields"],
                    )
                    raise APIError(code=-1, message=f"Response decryption failed: {str(e)}")

                try:
                    data = json.loads(decrypted_bytes)
                except Exception as e:
                    self._log(
                        logging.ERROR,
                        "response_parse_failed",
                        method=request_meta["method"],
                        path=request_meta["path"],
                        request_id=request_meta["request_id"],
                        status_code=response.status_code,
                        encrypted=request_meta["encrypted"],
                        is_market=request_meta["is_market"],
                        cost_ms=cost_ms,
                        error_message=str(e),
                        exc_info=True,
                        **request_meta["request_fields"],
                    )
                    raise APIError(code=-1, message=f"Failed to parse decrypted JSON: {str(e)}")
            else:
                data = content_obj

        if not isinstance(data, dict):
            self._log(
                logging.INFO,
                "request_success",
                method=request_meta["method"],
                path=request_meta["path"],
                request_id=request_meta["request_id"],
                status_code=response.status_code,
                encrypted=request_meta["encrypted"],
                is_market=request_meta["is_market"],
                cost_ms=cost_ms,
                **request_meta["request_fields"],
                **self._build_response_log_fields(data=data),
            )
            return data

        if data.get("code") != 0:
            self._log(
                logging.WARNING,
                "response_business_error",
                method=request_meta["method"],
                path=request_meta["path"],
                request_id=request_meta["request_id"],
                status_code=response.status_code,
                code=data.get("code"),
                error_message=data.get("message"),
                encrypted=request_meta["encrypted"],
                is_market=request_meta["is_market"],
                cost_ms=cost_ms,
                **request_meta["request_fields"],
                **self._build_response_log_fields(data=data),
            )
            raise APIError(
                code=data.get("code"),
                message=data.get("message"),
                request_id=data.get("requestId"),
                data=data.get("data"),
            )

        self._log(
            logging.INFO,
            "request_success",
            method=request_meta["method"],
            path=request_meta["path"],
            request_id=request_meta["request_id"],
            status_code=response.status_code,
            code=data.get("code"),
            encrypted=request_meta["encrypted"],
            is_market=request_meta["is_market"],
            cost_ms=cost_ms,
            **request_meta["request_fields"],
            **self._build_response_log_fields(data=data),
        )
        return data

    def post(self, path, data=None):
        return self._request("POST", path, data=data)

    def get(self, path, params=None):
        return self._request("GET", path, params=params)

    def post_raw(self, path, data=None):
        """发送 POST 并返回原始 requests.Response（用于结单 PDF 等二进制下载）。"""
        return self._request("POST", path, data=data, raw=True)

    def get_raw(self, path, params=None):
        """发送 GET 并返回原始 requests.Response。"""
        return self._request("GET", path, params=params, raw=True)

    def parse_response(self, response):
        """按统一规则解析一个已获得的 requests.Response（JSON 业务错误会抛 APIError）。"""
        request_meta = {
            "method": getattr(response.request, "method", ""),
            "path": getattr(response.request, "path_url", ""),
            "request_id": response.headers.get("X-Request-Id", ""),
            "encrypted": False,
            "is_market": False,
            "start_time": time.time(),
            "request_fields": {},
        }
        return self._handle_response(response, None, None, None, None, request_meta)

    def dump_session(self, password):
        """将当前会话导出为使用密码加密私钥的快照。"""
        if self.auth_mode != "ecdh":
            raise ValueError("dump_session is only available in ecdh auth mode")
        return self.auth_manager.dump_session(password=password)

    def restore_session(self, dumped: dict, password) -> bool:
        """从加密的会话快照恢复完整会话。"""
        if self.auth_mode != "ecdh":
            raise ValueError("restore_session is only available in ecdh auth mode")
        return self.auth_manager.restore_session(dumped, password=password)
