from .prefix import ensure_ops_api_prefix
from ..wealth import WealthAPI


def _require_apply_account_id(apply_account_id):
    if apply_account_id is None:
        raise ValueError("apply_account_id is required")
    normalized = str(apply_account_id).strip()
    if not normalized:
        raise ValueError("apply_account_id is required")
    return normalized


def _optional_sub_account_id(sub_account_id):
    """EAM 全委请求可不传主户（主户只需在 Key 绑定名单内），留空就不写进报文。"""
    if sub_account_id is None:
        return None
    normalized = str(sub_account_id).strip()
    return normalized or None


def _require_operator(operator_id, operator_name):
    """ops 申购/赎回/撤单在服务端强制 operatorId + operatorName（仅留痕）。"""
    for field, value in (("operator_id", operator_id), ("operator_name", operator_name)):
        if value is None or not str(value).strip():
            raise ValueError(f"{field} is required for ops wealth orders")


def _require_org_id(org_id, product_type=None):
    """公募(1)/私募(2) 的 inner v2 强制 orgId；EAM 必须与平台登记一致。"""
    if org_id is None or not str(org_id).strip():
        label = f" (product_type={product_type})" if product_type is not None else ""
        raise ValueError(f"org_id is required{label}")


def _normalize_apply_account_ids(apply_account_ids, limit=None):
    if not apply_account_ids:
        raise ValueError("apply_account_ids is required")
    if isinstance(apply_account_ids, str):
        apply_account_ids = [apply_account_ids]
    ids = []
    for raw in apply_account_ids:
        value = str(raw).strip()
        if value and value not in ids:
            ids.append(value)
    if not ids:
        raise ValueError("apply_account_ids is required")
    if limit is not None and len(ids) > limit:
        raise ValueError(f"apply_account_ids supports at most {limit} accounts")
    return ids


def _normalize_mgmt_fee_product_type(product_type):
    value = int(product_type)
    if value not in (1, 2, 4):
        raise ValueError("product_type must be 1 (fund), 2 (private fund) or 4 (note)")
    return value


def _normalize_mgmt_fee_action(action):
    value = str(action or "").strip().upper()
    if value not in ("SET", "CLEAR"):
        raise ValueError("action must be SET or CLEAR")
    return value


def _normalize_mgmt_fee_rate_items(items, require_rate):
    if not items:
        raise ValueError("items is required (1~4 items)")
    if len(items) > 4:
        raise ValueError("items supports at most 4 items")
    normalized = []
    seen = set()
    for item in items:
        product_type = _normalize_mgmt_fee_product_type(item.get("productType"))
        if product_type in seen:
            raise ValueError("items[].productType must be unique")
        seen.add(product_type)
        entry = {"productType": product_type}
        rate = item.get("annualRate")
        if require_rate:
            if rate is None or str(rate).strip() == "":
                raise ValueError("items[].annualRate is required when action=SET")
            entry["annualRate"] = str(rate).strip()
        elif rate is not None and str(rate).strip() != "":
            entry["annualRate"] = str(rate).strip()
        normalized.append(entry)
    return normalized


class OpsWealthAPI:
    """全委理财入口：须 SDK_TYPE=ops（api_prefix=/api/ops）。

    applyAccountId 必填（网关主户+70/71 配对校验）；主户 subAccountId 可不传，
    但主户必须已在 Key 绑定名单内。个人场景请用 client.wealth。

    下单/赎回/撤单/订单详情在 /api/ops/v1 上强制 operatorId + operatorName（仅留痕），
    公募与私募申购的 inner v2 还强制 orgId。
    """

    def __init__(self, client):
        self.client = client
        self._wealth = WealthAPI(client)

    def product_agreement(
        self,
        product_symbol,
        client_id,
        sub_account_id=None,
        apply_account_id=None,
        product_type=17,
        org_id=None,
    ):
        ensure_ops_api_prefix(self.client)
        return self._wealth.product_agreement(
            product_symbol=product_symbol,
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            product_type=product_type,
            apply_account_id=_require_apply_account_id(apply_account_id),
            org_id=org_id,
        )

    def instruction_create(self, client_id, sub_account_id=None, apply_account_id=None,
                           product_type=17, org_id=None):
        ensure_ops_api_prefix(self.client)
        return self._wealth.instruction_create(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            product_type=product_type,
            apply_account_id=_require_apply_account_id(apply_account_id),
            org_id=org_id,
        )

    def rwa_note_subscribe(
        self,
        client_id,
        symbol,
        instruction_id,
        apply_amount,
        confirmed_agreement,
        agreement_ticket,
        sub_account_id=None,
        apply_account_id=None,
        wallet_address=None,
        pay_type=None,
        product_type=17,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        ensure_ops_api_prefix(self.client)
        _require_operator(operator_id, operator_name)
        return self._wealth.rwa_note_subscribe(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            symbol=symbol,
            instruction_id=instruction_id,
            apply_amount=apply_amount,
            confirmed_agreement=confirmed_agreement,
            agreement_ticket=agreement_ticket,
            wallet_address=wallet_address,
            pay_type=pay_type,
            product_type=product_type,
            apply_account_id=_require_apply_account_id(apply_account_id),
            operator_id=operator_id,
            operator_name=operator_name,
            org_id=org_id,
        )

    def fund_subscribe(
        self,
        client_id,
        symbol,
        instruction_id,
        apply_amount,
        confirmed_agreement,
        agreement_ticket,
        sub_account_id=None,
        apply_account_id=None,
        apply_currency=None,
        pay_type=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """公募申购（productType=1）。inner v2 强制 orgId，EAM 必须传。

        公募 inner v2 不接收 applyFeeAmount/applyGrossAmount，费用由服务端计算。
        """
        ensure_ops_api_prefix(self.client)
        _require_operator(operator_id, operator_name)
        _require_org_id(org_id, 1)
        return self._wealth.fund_subscribe(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            symbol=symbol,
            instruction_id=instruction_id,
            apply_amount=apply_amount,
            confirmed_agreement=confirmed_agreement,
            agreement_ticket=agreement_ticket,
            apply_currency=apply_currency,
            pay_type=pay_type,
            apply_account_id=_require_apply_account_id(apply_account_id),
            operator_id=operator_id,
            operator_name=operator_name,
            org_id=org_id,
        )

    def private_fund_subscribe(
        self,
        client_id,
        symbol,
        instruction_id,
        apply_amount,
        confirmed_agreement,
        agreement_ticket,
        sub_account_id=None,
        apply_account_id=None,
        pay_type=None,
        apply_currency=None,
        apply_fee_amount=None,
        apply_gross_amount=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """私募申购（productType=2）。inner v2 强制 orgId，EAM 必须传。

        apply_fee_amount/apply_gross_amount 可按 UserFeeDiscount 结果传入；
        不传时服务端按产品基础买入费率计算。
        """
        ensure_ops_api_prefix(self.client)
        _require_operator(operator_id, operator_name)
        _require_org_id(org_id, 2)
        return self._wealth.private_fund_subscribe(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            symbol=symbol,
            instruction_id=instruction_id,
            apply_amount=apply_amount,
            confirmed_agreement=confirmed_agreement,
            agreement_ticket=agreement_ticket,
            pay_type=pay_type,
            apply_currency=apply_currency,
            apply_fee_amount=apply_fee_amount,
            apply_gross_amount=apply_gross_amount,
            apply_account_id=_require_apply_account_id(apply_account_id),
            operator_id=operator_id,
            operator_name=operator_name,
            org_id=org_id,
        )

    def note_subscribe(
        self,
        client_id,
        symbol,
        instruction_id,
        amount,
        confirmed_agreement,
        agreement_ticket,
        sub_account_id=None,
        apply_account_id=None,
        currency=None,
        price=None,
        par_value=None,
        buy_type=None,
        order_market_price_type=None,
        confirm_info=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """普通票据申购（productType=4）。金额单位是 amount（不是 applyAmount）。"""
        ensure_ops_api_prefix(self.client)
        _require_operator(operator_id, operator_name)
        return self._wealth.note_subscribe(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            symbol=symbol,
            instruction_id=instruction_id,
            amount=amount,
            confirmed_agreement=confirmed_agreement,
            agreement_ticket=agreement_ticket,
            currency=currency,
            price=price,
            par_value=par_value,
            buy_type=buy_type,
            order_market_price_type=order_market_price_type,
            confirm_info=confirm_info,
            apply_account_id=_require_apply_account_id(apply_account_id),
            operator_id=operator_id,
            operator_name=operator_name,
            org_id=org_id,
        )

    def fund_redeem(
        self,
        client_id,
        symbol,
        instruction_id,
        mode,
        confirmed_agreement,
        sub_account_id=None,
        apply_account_id=None,
        amount=None,
        quantity=None,
        agreement_ticket=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """公募赎回（productType=1）。mode=1 按金额（amount + quantity），mode=2 按份额。"""
        ensure_ops_api_prefix(self.client)
        _require_operator(operator_id, operator_name)
        _require_org_id(org_id, 1)
        return self._wealth.fund_redeem(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            symbol=symbol,
            instruction_id=instruction_id,
            mode=mode,
            confirmed_agreement=confirmed_agreement,
            agreement_ticket=agreement_ticket,
            amount=amount,
            quantity=quantity,
            apply_account_id=_require_apply_account_id(apply_account_id),
            operator_id=operator_id,
            operator_name=operator_name,
            org_id=org_id,
        )

    def rwa_note_redeem(
        self,
        client_id,
        symbol,
        instruction_id,
        apply_quantity,
        wallet_address,
        confirmed_agreement,
        agreement_ticket,
        sub_account_id=None,
        apply_account_id=None,
        product_type=17,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        ensure_ops_api_prefix(self.client)
        _require_operator(operator_id, operator_name)
        return self._wealth.rwa_note_redeem(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            symbol=symbol,
            instruction_id=instruction_id,
            apply_quantity=apply_quantity,
            wallet_address=wallet_address,
            confirmed_agreement=confirmed_agreement,
            agreement_ticket=agreement_ticket,
            product_type=product_type,
            apply_account_id=_require_apply_account_id(apply_account_id),
            operator_id=operator_id,
            operator_name=operator_name,
            org_id=org_id,
        )

    def order_cancel(
        self,
        client_id,
        order_number,
        sub_account_id=None,
        apply_account_id=None,
        product_type=17,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """全委撤单只支持 orderNumber；财富域撤单接口不解析 clientOrderId。"""
        ensure_ops_api_prefix(self.client)
        if not str(order_number or "").strip():
            raise ValueError("order_number is required for ops order cancel")
        _require_operator(operator_id, operator_name)
        return self._wealth.order_cancel(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            order_number=order_number,
            product_type=product_type,
            apply_account_id=_require_apply_account_id(apply_account_id),
            operator_id=operator_id,
            operator_name=operator_name,
            org_id=org_id,
        )

    def order_detail(
        self,
        client_id,
        order_number,
        sub_account_id=None,
        apply_account_id=None,
        product_type=17,
    ):
        """全委订单详情：按 orderNumber 查询。

        该接口没有 operatorId/operatorName/orgId 留痕字段，也不支持 clientOrderId 定位，
        订单号是唯一查询键（后端缺 orderNumber 会直接返回 40012 参数无效）。
        """
        ensure_ops_api_prefix(self.client)
        return self._wealth.order_detail(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            order_number=order_number,
            product_type=product_type,
            apply_account_id=_require_apply_account_id(apply_account_id),
        )

    def order_list(
        self,
        client_id=None,
        sub_account_id=None,
        apply_account_id=None,
        apply_account_ids=None,
        start=0,
        count=20,
        within_24_hours=False,
        from_date=None,
        to_date=None,
        product_types=None,
        order_direction=None,
        order_status=None,
        symbol=None,
        account=None,
        order_numbers=None,
        create_time_gte=None,
        update_time_gte=None,
        last_order_id=None,
    ):
        """订单列表。单专户按 client_id 做 UC 归属校验；跨客户批量用 apply_account_ids（≤50）。

        apply_account_ids 只有 1 个时，服务端仍按单专户校验，必须同时传 client_id；
        真正跨客户的批量才可省略 client_id，且不下发 X-Uin。
        create_time_gte/update_time_gte + last_order_id 用于增量拉单。
        """
        ensure_ops_api_prefix(self.client)
        normalized_apply_ids = None
        if apply_account_ids:
            normalized_apply_ids = _normalize_apply_account_ids(apply_account_ids, limit=50)
            if len(normalized_apply_ids) == 1 and (client_id is None or int(client_id) <= 0):
                raise ValueError(
                    "client_id is required when apply_account_ids contains exactly one account"
                )
        else:
            _require_apply_account_id(apply_account_id)
        return self._wealth.order_list(
            client_id=client_id,
            sub_account_id=_optional_sub_account_id(sub_account_id),
            start=start,
            count=count,
            within_24_hours=within_24_hours,
            from_date=from_date,
            to_date=to_date,
            product_types=product_types,
            order_direction=order_direction,
            order_status=order_status,
            symbol=symbol,
            account=account,
            order_numbers=order_numbers,
            create_time_gte=create_time_gte,
            update_time_gte=update_time_gte,
            last_order_id=last_order_id,
            apply_account_id=apply_account_id,
            apply_account_ids=normalized_apply_ids,
        )

    def user_fee_discount(
        self,
        client_id,
        apply_account_id,
        product_symbol=None,
        product_code=None,
        product_isin=None,
        apply_amount=None,
        sub_account_id=None,
    ):
        """买入费率查询（全委）：product_symbol / product_code / product_isin 至少传一个。

        apply_amount 传了才返回 applyFeeAmount / applyGrossAmount。主户可不传。
        """
        ensure_ops_api_prefix(self.client)
        if not client_id or int(client_id) <= 0:
            raise ValueError("client_id is required and must be positive")
        identifiers = [str(x).strip() for x in (product_symbol, product_code, product_isin) if x is not None and str(x).strip()]
        if not identifiers:
            raise ValueError("one of product_symbol/product_code/product_isin is required")
        payload = {"clientId": int(client_id)}
        sub = _optional_sub_account_id(sub_account_id)
        if sub:
            payload["subAccountId"] = sub
        payload["applyAccountId"] = _require_apply_account_id(apply_account_id)
        if product_symbol is not None and str(product_symbol).strip():
            payload["productSymbol"] = str(product_symbol).strip()
        if product_code is not None and str(product_code).strip():
            payload["productCode"] = str(product_code).strip()
        if product_isin is not None and str(product_isin).strip():
            payload["productISIN"] = str(product_isin).strip()
        if apply_amount is not None and str(apply_amount).strip() != "":
            payload["applyAmount"] = str(apply_amount).strip()
        return self.client.post("/v1/wealth/UserFeeDiscount", data=payload)

    def fund_dividend_list(
        self,
        apply_account_ids,
        symbol=None,
        currency=None,
        status=None,
        complete_end_date=None,
        create_time_gte=None,
        update_time_gte=None,
        order_numbers=None,
        page=None,
        size=None,
        sort_by=None,
        sort_direction=None,
    ):
        """分红列表：apply_account_ids 1~50 个（网关批量读上限；inner 允许 100）。"""
        ensure_ops_api_prefix(self.client)
        ids = _normalize_apply_account_ids(apply_account_ids, limit=50)
        payload = {"applyAccountIds": ids}
        if symbol is not None and str(symbol).strip():
            payload["symbol"] = str(symbol).strip()
        if currency is not None and str(currency).strip():
            payload["currency"] = str(currency).strip()
        if status is not None:
            statuses = [int(x) for x in (status if isinstance(status, (list, tuple)) else [status])]
            invalid = [x for x in statuses if x not in (1, 2)]
            if invalid:
                raise ValueError("status only supports 1 or 2")
            if statuses:
                payload["status"] = statuses
        for key, value in (
            ("completeEndDate", complete_end_date),
            ("createTimeGTE", create_time_gte),
            ("updateTimeGTE", update_time_gte),
            ("sortBy", sort_by),
            ("sortDirection", sort_direction),
        ):
            if value is not None and str(value).strip():
                payload[key] = str(value).strip()
        if order_numbers:
            payload["orderNumbers"] = [str(x) for x in order_numbers]
        if page is not None:
            payload["page"] = int(page)
        if size is not None:
            payload["size"] = int(size)
        return self.client.post("/v1/wealth/FundDividendList", data=payload)

    def mgmt_fee_rate_set(self, apply_account_id, action, items):
        """用户管理费率设置：action=SET/CLEAR，items 为 [{productType, annualRate}]（品类 1/2/4）。

        年费率是百分数字符串（如 "1.2000" 表示 1.2%）；CLEAR 时不需要 annualRate。
        """
        ensure_ops_api_prefix(self.client)
        payload = {
            "applyAccountId": _require_apply_account_id(apply_account_id),
            "action": _normalize_mgmt_fee_action(action),
            "items": _normalize_mgmt_fee_rate_items(items, require_rate=str(action).strip().upper() == "SET"),
        }
        return self.client.post("/v1/wealth/MgmtFeeRateSet", data=payload)

    def mgmt_fee_rate_get(self, apply_account_id, product_types=None, update_time_gte=None,
                          create_time_gte=None, create_time_lte=None, sort_by=None, sort=None):
        """用户管理费率查询；productTypes 不传返回该专户当前已有的全部品类行。"""
        ensure_ops_api_prefix(self.client)
        payload = {"applyAccountId": _require_apply_account_id(apply_account_id)}
        if product_types:
            payload["productTypes"] = [_normalize_mgmt_fee_product_type(x) for x in product_types]
        for key, value in (
            ("updateTimeGTE", update_time_gte),
            ("createTimeGTE", create_time_gte),
            ("createTimeLTE", create_time_lte),
            ("sortBy", sort_by),
        ):
            if value is not None and str(value).strip():
                payload[key] = str(value).strip()
        if sort is not None:
            payload["sort"] = int(sort)
        return self.client.post("/v1/wealth/MgmtFeeRateGet", data=payload)

    def mgmt_fee_accrual_raw_list(
        self,
        granularity,
        apply_account_id=None,
        product_type=None,
        period=None,
        start_date=None,
        end_date=None,
        currency=None,
        status=None,
        update_time_gte=None,
        create_time_gte=None,
        create_time_lte=None,
        sort_by=None,
        sort=None,
        start=None,
        count=None,
    ):
        """原始计提查询：granularity=DAY/MONTH/QUARTER，必填。

        网关 /wealth/* 通配要求 body 带 applyAccountId（inner 虽允许不传）；
        周期 period、日期范围、updateTimeGTE/createTimeGTE/createTimeLTE 至少要有一组。
        """
        ensure_ops_api_prefix(self.client)
        granularity = str(granularity or "").strip().upper()
        if granularity not in ("DAY", "MONTH", "QUARTER"):
            raise ValueError("granularity must be DAY, MONTH or QUARTER")
        payload = {
            "granularity": granularity,
            "applyAccountId": _require_apply_account_id(apply_account_id),
        }
        if product_type is not None:
            payload["productType"] = _normalize_mgmt_fee_product_type(product_type)
        for key, value in (
            ("period", period),
            ("startDate", start_date),
            ("endDate", end_date),
            ("currency", currency),
            ("status", status),
            ("updateTimeGTE", update_time_gte),
            ("createTimeGTE", create_time_gte),
            ("createTimeLTE", create_time_lte),
            ("sortBy", sort_by),
        ):
            if value is not None and str(value).strip():
                payload[key] = str(value).strip()
        if sort is not None:
            payload["sort"] = int(sort)
        if start is not None:
            payload["start"] = int(start)
        if count is not None:
            payload["count"] = int(count)
        return self.client.post("/v1/wealth/MgmtFeeAccrualRawList", data=payload)

    def mgmt_fee_clearing_list(
        self,
        apply_account_id=None,
        product_type=None,
        cycle=None,
        period=None,
        start_date=None,
        end_date=None,
        deduct_currency=None,
        clearing_status=None,
        confirm_status=None,
        deduct_result=None,
        include_cash_pay_status=None,
        update_time_gte=None,
        create_time_gte=None,
        create_time_lte=None,
        sort_by=None,
        sort=None,
        start=None,
        count=None,
    ):
        """清算记录查询（管理费）。网关 /wealth/* 通配要求 body 带 applyAccountId。"""
        ensure_ops_api_prefix(self.client)
        payload = {"applyAccountId": _require_apply_account_id(apply_account_id)}
        if product_type is not None:
            payload["productType"] = _normalize_mgmt_fee_product_type(product_type)
        for key, value in (
            ("cycle", cycle),
            ("period", period),
            ("startDate", start_date),
            ("endDate", end_date),
            ("deductCurrency", deduct_currency),
            ("clearingStatus", clearing_status),
            ("confirmStatus", confirm_status),
            ("deductResult", deduct_result),
            ("updateTimeGTE", update_time_gte),
            ("createTimeGTE", create_time_gte),
            ("createTimeLTE", create_time_lte),
            ("sortBy", sort_by),
        ):
            if value is not None and str(value).strip():
                payload[key] = str(value).strip()
        if include_cash_pay_status is not None:
            payload["includeCashPayStatus"] = bool(include_cash_pay_status)
        if sort is not None:
            payload["sort"] = int(sort)
        if start is not None:
            payload["start"] = int(start)
        if count is not None:
            payload["count"] = int(count)
        return self.client.post("/v1/wealth/MgmtFeeClearingList", data=payload)

    def mgmt_fee_global_set(self, org_id, items):
        """机构管理费设置：items 为 [{productType, fee}]；orgId 必须与网关 X-Org-Id 一致。"""
        ensure_ops_api_prefix(self.client)
        org_id = str(org_id or "").strip()
        if not org_id:
            raise ValueError("org_id is required")
        if not items:
            raise ValueError("items is required")
        normalized = []
        for item in items:
            product_type = _normalize_mgmt_fee_product_type(item.get("productType"))
            fee = item.get("fee")
            if fee is None or str(fee).strip() == "":
                raise ValueError("items[].fee is required")
            normalized.append({"productType": product_type, "fee": str(fee).strip()})
        return self.client.post("/v1/wealth/MgmtFeeGlobalSet",
                                data={"orgId": org_id, "items": normalized})

    def mgmt_fee_global_get(self, org_id, product_types):
        """机构管理费查询：product_types 必填（1/2/4）。"""
        ensure_ops_api_prefix(self.client)
        org_id = str(org_id or "").strip()
        if not org_id:
            raise ValueError("org_id is required")
        if not product_types:
            raise ValueError("product_types is required")
        return self.client.get("/v1/wealth/MgmtFeeGlobalGet", params={
            "orgId": org_id,
            "productType": [_normalize_mgmt_fee_product_type(x) for x in product_types],
        })
