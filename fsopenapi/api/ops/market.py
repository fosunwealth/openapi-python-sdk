"""全委（EAM）产品库接口：/api/ops/v1/market/*。

服务端实现位于 market 服务的 feat/eam 分支，网关按 /api/ops/v1/market/* 通配转发。
公募/私募/票据查询为 GET（query 参数），公募列表为 POST（body）。
"""

from .prefix import ensure_ops_api_prefix


def _require_symbol(symbol, field="symbol"):
    value = str(symbol or "").strip()
    if not value:
        raise ValueError(f"{field} is required")
    return value


def _symbol_or_isin_params(symbol=None, isin=None, currency=None, require_one=True):
    """公募/私募行情共用的 symbol / ISIN / currency 查询参数。"""
    params = {}
    symbol = str(symbol or "").strip()
    isin = str(isin or "").strip()
    currency = str(currency or "").strip()
    if symbol:
        params["symbol"] = symbol
    elif isin and currency:
        params["ISIN"] = isin
        params["currency"] = currency
    elif require_one:
        raise ValueError("symbol is required (or pass both isin and currency)")
    return params


def _put(params, key, value):
    if value is not None and str(value).strip() != "":
        params[key] = str(value).strip()
    return params


def _put_list(params, key, values):
    if values:
        if isinstance(values, str):
            values = [values]
        normalized = []
        for item in values:
            if isinstance(item, str):
                item = item.strip()
                if not item:
                    continue
            normalized.append(item)
        if normalized:
            params[key] = normalized
    return params


def _yn(value, field):
    """票据列表的 Y/N 过滤值：兼容 bool 与 1/0，避免把 True 发成 "True"。"""
    if isinstance(value, bool):
        return "Y" if value else "N"
    if isinstance(value, int):
        if value == 1:
            return "Y"
        if value == 0:
            return "N"
        raise ValueError(f"{field} must be Y/N, true/false or 1/0")
    normalized = str(value).strip().upper()
    if normalized not in ("Y", "N"):
        raise ValueError(f"{field} must be Y/N")
    return normalized


class OpsMarketAPI:
    def __init__(self, client):
        self.client = client

    # ---------------- 公募 ----------------
    def fund_search(self, q=None, size=None, currency=None):
        """公募搜索（GET /v1/market/fund/search）。q 不能为空，空关键字下游会报 70002。"""
        ensure_ops_api_prefix(self.client)
        params = {"q": _require_symbol(q, "q")}
        if size is not None:
            params["size"] = int(size)
        _put(params, "currency", currency)
        return self.client.get("/v1/market/fund/search", params=params)

    def fund_list(self, filter=None, f=None, sort="desc", start=1, count=50,
                  buyable=None, sellable=None):
        """公募基金列表（POST /v1/market/fund/list）。

        filter：[{"type": "fundType", "items": ["stock"]}, ...]，type 支持
        fundType/currency/riskRating/dividend/keyword；服务端会默认补 fundType 与币种筛选。
        """
        ensure_ops_api_prefix(self.client)
        payload = {
            "sort": str(sort or "desc").strip() or "desc",
            "start": int(start),
            "count": int(count),
        }
        if filter:
            normalized = []
            for item in filter:
                if not isinstance(item, dict) or not str(item.get("type") or "").strip():
                    raise ValueError("filter items require type and items")
                entry = {"type": str(item["type"]).strip()}
                if item.get("items") is not None:
                    values = item["items"]
                    if isinstance(values, str):
                        values = [values]
                    entry["items"] = [str(x) for x in values]
                normalized.append(entry)
            payload["filter"] = normalized
        _put(payload, "f", f)
        if buyable is not None:
            payload["buyable"] = int(buyable)
        if sellable is not None:
            payload["sellable"] = int(sellable)
        return self.client.post("/v1/market/fund/list", data=payload)

    def fund_quote(self, symbol=None, isin=None, currency=None):
        """公募行情报价（GET /v1/market/fund/quote）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/fund/quote",
                               params=_symbol_or_isin_params(symbol, isin, currency))

    def fund_brief(self, symbol=None, isin=None, currency=None):
        """公募简介（GET /v1/market/fund/brief）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/fund/brief",
                               params=_symbol_or_isin_params(symbol, isin, currency))

    def fund_perf_trend(self, symbol=None, isin=None, currency=None, period="y1"):
        """公募业绩走势（GET /v1/market/fund/perfTrend），period 如 m3/y1/y3/y5。"""
        ensure_ops_api_prefix(self.client)
        params = _symbol_or_isin_params(symbol, isin, currency)
        _put(params, "period", period)
        return self.client.get("/v1/market/fund/perfTrend", params=params)

    def fund_history_return(self, symbol=None, isin=None, currency=None):
        """公募阶段收益（GET /v1/market/fund/historyReturn）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/fund/historyReturn",
                               params=_symbol_or_isin_params(symbol, isin, currency))

    def fund_history_nav(self, symbol=None, isin=None, currency=None, start=None, count=None):
        """公募历史净值（GET /v1/market/fund/historyNav）。"""
        ensure_ops_api_prefix(self.client)
        params = _symbol_or_isin_params(symbol, isin, currency)
        if start is not None:
            params["start"] = int(start)
        if count is not None:
            params["count"] = int(count)
        return self.client.get("/v1/market/fund/historyNav", params=params)

    def fund_holding(self, symbol=None, isin=None, currency=None):
        """公募主要投资项目（GET /v1/market/fund/holding）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/fund/holding",
                               params=_symbol_or_isin_params(symbol, isin, currency))

    def fund_asset_size(self, symbol=None, isin=None, currency=None):
        """公募基金规模（GET /v1/market/fund/assetSize）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/fund/assetSize",
                               params=_symbol_or_isin_params(symbol, isin, currency))

    def fund_trading_rule(self, symbol=None, isin=None, currency=None):
        """公募交易规则（GET /v1/market/fund/tradingRule）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/fund/tradingRule",
                               params=_symbol_or_isin_params(symbol, isin, currency))

    def fund_compose(self, symbol=None, isin=None, currency=None, type=None):
        """公募资产分布（GET /v1/market/fund/compose）。"""
        ensure_ops_api_prefix(self.client)
        params = _symbol_or_isin_params(symbol, isin, currency)
        _put(params, "type", type)
        return self.client.get("/v1/market/fund/compose", params=params)

    def fund_file(self, symbol=None, isin=None, currency=None):
        """公募销售文件（GET /v1/market/fund/file）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/fund/file",
                               params=_symbol_or_isin_params(symbol, isin, currency))

    # ---------------- 私募 ----------------
    def prifund_list(self, keyword=None, start=1, count=50, apply_account_id=None,
                     f=None, sort=None):
        """私募列表（GET /v1/market/prifund/list）。"""
        ensure_ops_api_prefix(self.client)
        params = {"start": int(start), "count": int(count)}
        _put(params, "keyword", keyword)
        _put(params, "applyAccountId", apply_account_id)
        _put(params, "f", f)
        _put(params, "sort", sort)
        return self.client.get("/v1/market/prifund/list", params=params)

    def prifund_search(self, keyword=None, count=None, apply_account_id=None):
        """私募搜索（GET /v1/market/prifund/search）。"""
        ensure_ops_api_prefix(self.client)
        params = {}
        _put(params, "keyword", keyword)
        if count is not None:
            params["count"] = int(count)
        _put(params, "applyAccountId", apply_account_id)
        return self.client.get("/v1/market/prifund/search", params=params)

    def prifund_detail(self, symbol=None, product_code=None):
        """私募详情（GET /v1/market/prifund/detail）；symbol / product_code 支持逗号批量。"""
        ensure_ops_api_prefix(self.client)
        params = {}
        _put(params, "symbol", symbol)
        _put(params, "product_code", product_code)
        if not params:
            raise ValueError("symbol or product_code is required")
        return self.client.get("/v1/market/prifund/detail", params=params)

    def prifund_file(self, symbol=None, isin=None, currency=None, include_monthly_report=None):
        """私募销售文件（GET /v1/market/prifund/file）。"""
        ensure_ops_api_prefix(self.client)
        params = _symbol_or_isin_params(symbol, isin, currency)
        if include_monthly_report is not None:
            if isinstance(include_monthly_report, bool):
                params["includeMonthlyReport"] = "1" if include_monthly_report else "0"
            else:
                params["includeMonthlyReport"] = str(include_monthly_report).strip()
        return self.client.get("/v1/market/prifund/file", params=params)

    def prifund_perf_trend(self, symbol, period="y1"):
        """私募业绩走势（GET /v1/market/prifund/perfTrend）。"""
        ensure_ops_api_prefix(self.client)
        params = {"symbol": _require_symbol(symbol)}
        _put(params, "period", period)
        return self.client.get("/v1/market/prifund/perfTrend", params=params)

    def prifund_history_return(self, symbol):
        """私募阶段收益（GET /v1/market/prifund/historyReturn）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/prifund/historyReturn",
                               params={"symbol": _require_symbol(symbol)})

    def prifund_history_nav(self, symbol, start=None, count=None):
        """私募历史净值（GET /v1/market/prifund/historyNav）。"""
        ensure_ops_api_prefix(self.client)
        params = {"symbol": _require_symbol(symbol)}
        if start is not None:
            params["start"] = int(start)
        if count is not None:
            params["count"] = int(count)
        return self.client.get("/v1/market/prifund/historyNav", params=params)

    def prifund_trading_rule(self, symbol):
        """私募交易规则（GET /v1/market/prifund/tradingRule）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/prifund/tradingRule",
                               params={"symbol": _require_symbol(symbol)})

    # ---------------- 票据 ----------------
    def note_list(self, keyword=None, start=None, count=None, is_pi=None,
                  is_star_preferred=None, is_eli=None, product_type=None,
                  product_type_list=None, product_period=None, currency_list=None):
        """票据列表（GET /v1/market/note/list）。

        product_type_list / currency_list 会以重复 query 参数下发（如 currencyList=USD&currencyList=HKD）。
        """
        ensure_ops_api_prefix(self.client)
        params = {}
        _put(params, "keyword", keyword)
        if start is not None:
            params["start"] = int(start)
        if count is not None:
            params["count"] = int(count)
        if is_pi is not None:
            params["isPi"] = _yn(is_pi, "is_pi")
        if is_star_preferred is not None:
            params["isStarPreferred"] = _yn(is_star_preferred, "is_star_preferred")
        if is_eli is not None:
            params["isEli"] = _yn(is_eli, "is_eli")
        if product_type is not None:
            params["productType"] = int(product_type)
        _put_list(params, "productTypeList", product_type_list)
        _put(params, "productPeriod", product_period)
        _put_list(params, "currencyList", currency_list)
        return self.client.get("/v1/market/note/list", params=params)

    def note_product_type(self, status=None):
        """票据产品类型列表（GET /v1/market/note/productType）。"""
        ensure_ops_api_prefix(self.client)
        params = {}
        if status is not None:
            params["status"] = int(status)
        return self.client.get("/v1/market/note/productType", params=params)

    def note_detail(self, symbol):
        """票据详情（GET /v1/market/note/detail）。"""
        ensure_ops_api_prefix(self.client)
        return self.client.get("/v1/market/note/detail",
                               params={"symbol": _require_symbol(symbol)})
