from .prefix import ensure_ops_api_prefix
from ...exceptions import APIError

MAX_BATCH_APPLY_ACCOUNTS = 50


def _normalize_account_ids(apply_account_ids, apply_account_id=None, limit=None, field="apply_account_ids"):
    """把单个/多个专户参数归一成去重后的字符串列表，并做上限校验。"""
    if apply_account_ids is None:
        apply_account_ids = []
    elif isinstance(apply_account_ids, str):
        apply_account_ids = [apply_account_ids]
    ids = []
    for raw in list(apply_account_ids) + ([apply_account_id] if apply_account_id else []):
        value = str(raw).strip()
        if value and value not in ids:
            ids.append(value)
    if not ids:
        raise ValueError(f"{field} is required for OPS portfolio APIs")
    if limit is not None and len(ids) > limit:
        raise ValueError(f"{field} supports at most {limit} accounts")
    return ids


def _apply_account_fields(payload, sub_account_id, apply_account_id):
    """EAM 允许不传主户（主户只需在 Key 绑定名单内），空值不写进报文。"""
    if sub_account_id is not None and str(sub_account_id).strip():
        payload["subAccountId"] = str(sub_account_id).strip()
    payload["applyAccountId"] = _require_apply_account_id(apply_account_id)
    return payload


def _require_apply_account_id(apply_account_id):
    if apply_account_id is None or not str(apply_account_id).strip():
        raise ValueError("apply_account_id is required for OPS portfolio APIs")
    return str(apply_account_id).strip()


class OpsPortfolioAPI:
    def __init__(self, client):
        self.client = client

    def get_assets_summary(self, sub_account_id=None, apply_account_id=None, client_id=None,
                           currency=None, purchase_type=None):
        """查询资金汇总（单专户实时）；EAM 可不传 sub_account_id。"""
        ensure_ops_api_prefix(self.client)
        payload = _apply_account_fields({}, sub_account_id, apply_account_id)
        if client_id is not None:
            payload["clientId"] = int(client_id)
        if currency is not None:
            payload["currency"] = str(currency)
        if purchase_type is not None:
            payload["purchaseType"] = str(purchase_type)
        return self.client.post("/v1/portfolio/CashSummary", data=payload)

    def get_holdings(
        self,
        sub_account_id=None,
        apply_account_id=None,
        start=0,
        count=100,
        product_types=None,
        currencies=None,
        symbols=None,
        use_us_pre=False,
        use_us_post=False,
        use_us_night=False,
        client_id=None,
        sub_account_class=None,
    ):
        """查询持仓（单专户实时）；EAM 可不传 sub_account_id。"""
        ensure_ops_api_prefix(self.client)
        _pt = product_types if isinstance(product_types, list) else ([product_types] if product_types else [])
        _cc = currencies if isinstance(currencies, list) else ([currencies] if currencies else [])
        _sym = symbols if isinstance(symbols, list) else ([symbols] if symbols else [])
        payload = _apply_account_fields({}, sub_account_id, apply_account_id)
        payload.update({
            "start": int(start),
            "count": int(count),
            "useUsPre": bool(use_us_pre),
            "useUsPost": bool(use_us_post),
            "useUsNight": bool(use_us_night),
            "productTypes": [int(x) for x in _pt],
            "currencies": [str(x) for x in _cc],
            "symbols": [str(x) for x in _sym],
        })
        if client_id is not None:
            payload["clientId"] = int(client_id)
        if sub_account_class is not None:
            payload["subAccountClass"] = int(sub_account_class)
        return self.client.post("/v1/portfolio/Holdings", data=payload)

    def get_holdings_delayed(self, apply_account_ids=None, apply_account_id=None):
        """查询持仓（延时批量）：applyAccountIds 1~50 个，允许跨客户。"""
        ensure_ops_api_prefix(self.client)
        ids = _normalize_account_ids(apply_account_ids, apply_account_id,
                                     limit=MAX_BATCH_APPLY_ACCOUNTS)
        return self.client.post("/v1/portfolio/HoldingsDelayed", data={"applyAccountIds": ids})

    def get_balance_delayed(self, apply_account_ids=None, apply_account_id=None):
        """查询余额（延时批量）：applyAccountIds 1~50 个，允许跨客户。

        balance 是账面余额（含冻结），不是购买力；购买力用 get_assets_summary。
        """
        ensure_ops_api_prefix(self.client)
        ids = _normalize_account_ids(apply_account_ids, apply_account_id,
                                     limit=MAX_BATCH_APPLY_ACCOUNTS)
        return self.client.post("/v1/portfolio/BalanceDelayed", data={"applyAccountIds": ids})

    def get_interest_daily(self, sub_account_id=None, apply_account_id=None, client_id=None,
                           from_date=None, to_date=None, currency=None):
        """查询每日利息（全委）：主账户 + EAM/AM 专户配对；EAM 可不传主户。"""
        ensure_ops_api_prefix(self.client)
        payload = _apply_account_fields({}, sub_account_id, apply_account_id)
        if client_id is not None:
            payload["clientId"] = int(client_id)
        if from_date is not None:
            payload["fromDate"] = str(from_date)
        if to_date is not None:
            payload["toDate"] = str(to_date)
        if currency is not None:
            payload["currency"] = str(currency)
        return self.client.post("/v1/portfolio/InterestDaily", data=payload)

    def get_exchange_rate(self, from_currency=None, to_currency=None):
        """查询柜台当日即期汇率；接口不绑证券账户，两个币种都可选。"""
        ensure_ops_api_prefix(self.client)
        payload = {}
        if from_currency is not None and str(from_currency).strip():
            payload["fromCurrency"] = str(from_currency).strip()
        if to_currency is not None and str(to_currency).strip():
            payload["toCurrency"] = str(to_currency).strip()
        return self.client.post("/v1/portfolio/ExchangeRate", data=payload)

    def list_statements(self, apply_account_ids=None, apply_account_id=None, type=-1,
                        from_date=None, to_date=None, page=None, size=None):
        """查询结单列表（EAM 结单查询）。type：-1 全部 / 2 月结单 / 3 日结单。"""
        ensure_ops_api_prefix(self.client)
        ids = _normalize_account_ids(apply_account_ids, apply_account_id)
        payload = {
            "applyAccountIds": ids,
            "type": int(type),
        }
        if from_date is not None and str(from_date).strip():
            payload["fromDate"] = str(from_date).strip()
        if to_date is not None and str(to_date).strip():
            payload["toDate"] = str(to_date).strip()
        if page is not None:
            payload["page"] = int(page)
        if size is not None:
            payload["size"] = int(size)
        return self.client.post("/v1/portfolio/Statements", data=payload)

    def download_statement(self, apply_account_id, file_id):
        """下载结单 PDF（fileId 来自 list_statements）。

        返回 {"content": bytes, "fileName": str, "contentType": str, "size": int, "lossy": bool}。
        网关 proxy.modifyResponse 会把二进制也包成 JSON 字符串，非 UTF-8 字节会丢失，
        此时 lossy=True；需要完整 PDF 请走不受该包装影响的通道。
        """
        ensure_ops_api_prefix(self.client)
        file_id = str(file_id or "").strip()
        if not file_id:
            raise ValueError("file_id is required")
        payload = {
            "applyAccountId": _require_apply_account_id(apply_account_id),
            "fileId": file_id,
        }
        response = self.client.post_raw("/v1/portfolio/StatementDownload", data=payload)
        status = int(getattr(response, "status_code", 200) or 200)
        content_type = response.headers.get("Content-Type", "")
        filename = _filename_from_headers(response.headers)
        if status < 200 or status >= 300:
            # 非 2xx 必为错误：优先用统一解析抛出 JSON 业务错误，否则按 HTTP 状态抛错，
            # 绝不能把 502/HTML 错误页当作结单文件返回。
            try:
                self.client.parse_response(response)
            except APIError:
                raise
            except Exception:
                pass
            raise APIError(code=status, message=f"Statement download failed: HTTP {status}")
        if "application/json" in content_type.lower():
            try:
                body = response.json()
            except ValueError:
                body = None
            if isinstance(body, dict) and body.get("encrypted"):
                raise ValueError(
                    "StatementDownload response is encrypted in ecdh mode; use an hmac Key to download PDF"
                )
            # 网关 proxy.modifyResponse 会把所有非加密响应包成 JSON；PDF 字节被当字符串
            # 序列化，非 UTF-8 字节会变成 U+FFFD，无法完整还原（平台侧限制）。
            content = body.get("content") if isinstance(body, dict) else None
            if isinstance(content, str) and content.startswith("%PDF"):
                raw = content.encode("utf-8", "replace")
                return {
                    "content": raw,
                    "fileName": filename,
                    "contentType": "application/pdf",
                    "size": len(raw),
                    "lossy": True,
                }
            if isinstance(body, dict) and body.get("code") not in (None, 0):
                return self.client.parse_response(response)
            raise APIError(code=-1, message="Unexpected StatementDownload response")
        if not response.content.startswith(b"%PDF"):
            raise APIError(
                code=status,
                message=f"Unexpected StatementDownload response (Content-Type: {content_type})",
            )
        return {
            "content": response.content,
            "fileName": filename,
            "contentType": content_type,
            "size": len(response.content),
            "lossy": False,
        }


def _filename_from_headers(headers):
    disposition = headers.get("Content-Disposition", "")
    for part in disposition.split(";"):
        part = part.strip()
        if part.lower().startswith("filename="):
            return part.split("=", 1)[1].strip().strip('"')
    return ""
