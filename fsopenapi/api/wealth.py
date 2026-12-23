RWA_NOTE_PRODUCT_TYPE = 17
PRIVATE_FUND_PRODUCT_TYPE = 2
FUND_PRODUCT_TYPE = 1
NOTE_PRODUCT_TYPE = 4

# develop-eam 的 /api/ops/v1/wealth/* 支持的全委品类（ProductAgreement / InstructionCreate /
# Subscribe / OrderCancel / OrderDetail 均为这套枚举；Subscribe 另含 17 RWA 兜底链路）。
# 债券(3) 未接入全委通道。
OPS_PRODUCT_TYPES = (FUND_PRODUCT_TYPE, PRIVATE_FUND_PRODUCT_TYPE,
                     NOTE_PRODUCT_TYPE, RWA_NOTE_PRODUCT_TYPE)


def _apply_ops_trace_fields(payload, operator_id, operator_name, org_id=None):
    """全委留痕字段：operatorId/operatorName 在 /api/ops/v1 必填（仅留痕），orgId 部分品类 inner 必填。

    只在调用方显式传值时写入，个人路由（/api/v1）报文保持原样。
    """
    if operator_id is not None and str(operator_id).strip():
        payload["operatorId"] = str(operator_id).strip()
    if operator_name is not None and str(operator_name).strip():
        payload["operatorName"] = str(operator_name).strip()
    if org_id is not None and str(org_id).strip():
        payload["orgId"] = str(org_id).strip()
    return payload


def _apply_account_fields(payload, sub_account_id, apply_account_id):
    """账户字段：EAM 允许不传主户（主户只需在 Key 绑定名单内），空值不写入报文。"""
    if sub_account_id is not None and str(sub_account_id).strip():
        payload["subAccountId"] = str(sub_account_id).strip()
    if apply_account_id is not None and str(apply_account_id).strip():
        payload["applyAccountId"] = str(apply_account_id).strip()
    return payload


def _require_client_and_symbol(client_id, symbol=None):
    if not client_id or int(client_id) <= 0:
        raise ValueError("client_id is required and must be positive")
    if symbol is not None and not str(symbol or "").strip():
        raise ValueError("symbol is required")


class WealthAPI:
    def __init__(self, client):
        self.client = client

    # ProductAgreement
    def product_agreement(
        self,
        product_symbol,
        client_id,
        sub_account_id,
        product_type=17,
        apply_account_id=None,
        org_id=None,
    ):
        if not str(product_symbol or "").strip():
            raise ValueError("product_symbol is required")
        if not client_id or int(client_id) <= 0:
            raise ValueError("client_id is required and must be positive")
        # EAM 全委允许不传主户（主户只需在 Key 绑定名单内），此时必须给 apply_account_id。
        if not str(sub_account_id or "").strip() and not str(apply_account_id or "").strip():
            raise ValueError("sub_account_id or apply_account_id is required")
        if int(product_type) not in OPS_PRODUCT_TYPES:
            raise ValueError(
                "product_type must be 1 (fund), 2 (private fund), "
                "4 (note) or 17 (RWA note)"
            )
        payload = {
            "productSymbol": str(product_symbol),
            "productType": int(product_type),
            "clientId": int(client_id),
        }
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, None, None, org_id)
        return self.client.post("/v1/wealth/ProductAgreement", data=payload)

    # InstructionCreate
    def instruction_create(self, client_id, sub_account_id, product_type=17,
                           apply_account_id=None, org_id=None):
        if not client_id or int(client_id) <= 0:
            raise ValueError("client_id is required and must be positive")
        if not str(sub_account_id or "").strip() and not str(apply_account_id or "").strip():
            raise ValueError("sub_account_id or apply_account_id is required")
        if int(product_type) not in OPS_PRODUCT_TYPES:
            raise ValueError(
                "product_type must be 1 (fund), 2 (private fund), "
                "4 (note) or 17 (RWA note)"
            )
        payload = {
            "clientId": int(client_id),
            "productType": int(product_type),
        }
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, None, None, org_id)
        return self.client.post("/v1/wealth/InstructionCreate", data=payload)

    # Subscribe
    def rwa_note_subscribe(
        self,
        client_id,
        sub_account_id,
        symbol,
        instruction_id,
        apply_amount,
        confirmed_agreement,
        agreement_ticket,
        wallet_address=None,
        pay_type=None,
        product_type=17,
        apply_account_id=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        _require_client_and_symbol(client_id, symbol)
        if not instruction_id or int(instruction_id) <= 0:
            raise ValueError("instruction_id is required and must be positive")
        if str(apply_amount or "").strip() == "":
            raise ValueError("apply_amount is required")
        if not str(agreement_ticket or "").strip():
            raise ValueError("agreement_ticket is required")
        if int(product_type) != 17:
            raise ValueError("product_type must be 17 (RWA note) for rwa_note_subscribe")

        params = {
            "instructionId": int(instruction_id),
            "applyAmount": str(apply_amount),
        }
        if wallet_address is not None:
            params["walletAddress"] = str(wallet_address)
        if pay_type is not None:
            params["payType"] = int(pay_type)

        payload = {
            "productType": int(product_type),
            "confirmedAgreement": bool(confirmed_agreement),
            "agreementTicket": str(agreement_ticket),
            "clientId": int(client_id),
            "symbol": str(symbol),
            "params": params,
        }
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, operator_id, operator_name, org_id)
        return self.client.post("/v1/wealth/Subscribe", data=payload)

    # Fund Subscribe（公募，全委场景）
    def fund_subscribe(
        self,
        client_id,
        sub_account_id,
        symbol,
        instruction_id,
        apply_amount,
        confirmed_agreement,
        agreement_ticket,
        apply_currency=None,
        pay_type=None,
        apply_account_id=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """公募申购（productType=1）。payType 仅支持 0（法币）。

        applyCurrency 必须等于产品币种（服务端按产品库校验），拿不准时不要传。
        公募 inner v2 不接收 applyFeeAmount/applyGrossAmount（仅私募支持），费用由服务端计算。
        inner v2 对公募强制 orgId，EAM 全委必须带 org_id。
        """
        _require_client_and_symbol(client_id, symbol)
        if not instruction_id or int(instruction_id) <= 0:
            raise ValueError("instruction_id is required and must be positive")
        if str(apply_amount or "").strip() == "":
            raise ValueError("apply_amount is required")
        if not str(agreement_ticket or "").strip():
            raise ValueError("agreement_ticket is required")
        if pay_type is not None and int(pay_type) != 0:
            raise ValueError("pay_type only supports 0 (fiat) for fund_subscribe")

        params = {
            "instructionId": int(instruction_id),
            "applyAmount": str(apply_amount),
            "payType": 0 if pay_type is None else int(pay_type),
        }
        if apply_currency is not None and str(apply_currency).strip() != "":
            params["applyCurrency"] = str(apply_currency)

        payload = {
            "productType": FUND_PRODUCT_TYPE,
            "confirmedAgreement": bool(confirmed_agreement),
            "agreementTicket": str(agreement_ticket),
            "clientId": int(client_id),
            "symbol": str(symbol),
            "params": params,
        }
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, operator_id, operator_name, org_id)
        return self.client.post("/v1/wealth/Subscribe", data=payload)

    # Note Subscribe（普通票据，全委场景）
    def note_subscribe(
        self,
        client_id,
        sub_account_id,
        symbol,
        instruction_id,
        amount,
        confirmed_agreement,
        agreement_ticket,
        currency=None,
        price=None,
        par_value=None,
        buy_type=None,
        order_market_price_type=None,
        confirm_info=None,
        apply_account_id=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """普通票据申购（productType=4）。price/par_value 可选，缺省下游按 price=1、parValue=amount。

        currency 传了必须与产品币种一致；confirm_info 是 JSON 对象（订单确认信息）。
        """
        _require_client_and_symbol(client_id, symbol)
        if not instruction_id or int(instruction_id) <= 0:
            raise ValueError("instruction_id is required and must be positive")
        if str(amount or "").strip() == "":
            raise ValueError("amount is required")
        if not str(agreement_ticket or "").strip():
            raise ValueError("agreement_ticket is required")

        params = {
            "instructionId": int(instruction_id),
            "amount": str(amount),
        }
        for key, val in (("currency", currency), ("price", price), ("parValue", par_value)):
            if val is not None and str(val).strip() != "":
                params[key] = str(val)
        if buy_type is not None:
            params["buyType"] = int(buy_type)
        if order_market_price_type is not None:
            params["orderMarketPriceType"] = int(order_market_price_type)
        if isinstance(confirm_info, (dict, list)):
            params["confirmInfo"] = confirm_info

        payload = {
            "productType": NOTE_PRODUCT_TYPE,
            "confirmedAgreement": bool(confirmed_agreement),
            "agreementTicket": str(agreement_ticket),
            "clientId": int(client_id),
            "symbol": str(symbol),
            "params": params,
        }
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, operator_id, operator_name, org_id)
        return self.client.post("/v1/wealth/Subscribe", data=payload)

    # Fund Redeem（公募赎回，全委场景）
    def fund_redeem(
        self,
        client_id,
        sub_account_id,
        symbol,
        instruction_id,
        mode,
        confirmed_agreement,
        agreement_ticket=None,
        amount=None,
        quantity=None,
        apply_account_id=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """公募赎回（productType=1）。mode=1 按金额（amount，且必须同时给 quantity 校准持仓）；
        mode=2 按份额（quantity）。inner v2 强制 orgId。全委赎回不校验协议 ticket。
        """
        _require_client_and_symbol(client_id, symbol)
        if not instruction_id or int(instruction_id) <= 0:
            raise ValueError("instruction_id is required and must be positive")
        if int(mode) not in (1, 2):
            raise ValueError("mode must be 1 (by amount) or 2 (by quantity)")
        if int(mode) == 1:
            if str(amount or "").strip() == "":
                raise ValueError("amount is required when mode=1")
            if str(quantity or "").strip() == "":
                raise ValueError("quantity is required when mode=1 (inner v2 calibrates holdings)")
            params = {"mode": 1, "amount": str(amount), "quantity": str(quantity)}
        else:
            if str(quantity or "").strip() == "":
                raise ValueError("quantity is required when mode=2")
            params = {"mode": 2, "quantity": str(quantity)}
        params["instructionId"] = int(instruction_id)

        payload = {
            "productType": FUND_PRODUCT_TYPE,
            "confirmedAgreement": bool(confirmed_agreement),
            "clientId": int(client_id),
            "symbol": str(symbol),
            "params": params,
        }
        if agreement_ticket is not None and str(agreement_ticket).strip():
            payload["agreementTicket"] = str(agreement_ticket)
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, operator_id, operator_name, org_id)
        return self.client.post("/v1/wealth/Redeem", data=payload)

    # Private Fund Subscribe
    def private_fund_subscribe(
        self,
        client_id,
        sub_account_id,
        symbol,
        instruction_id,
        apply_amount,
        confirmed_agreement,
        agreement_ticket,
        pay_type=None,
        apply_currency=None,
        apply_fee_amount=None,
        apply_gross_amount=None,
        product_type=PRIVATE_FUND_PRODUCT_TYPE,
        apply_account_id=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        """Submit a private-fund subscription order.

        ``symbol`` is a common root-level Subscribe field. Product-derived
        currency, fees, total amount, concentration and attachments are
        calculated by the wealth service; callers should normally omit
        ``apply_currency``.

        ``apply_fee_amount`` / ``apply_gross_amount``：EAM 可先调
        ``user_fee_discount`` 取 ``applyDiscount`` 后传入；不传时服务端按产品
        基础买入费率计算，``apply_gross_amount`` 须等于 amount + fee。

        ``apply_account_id`` (optional) enables the authorised (principal /
        全委) account for delegated ordering scenarios. 全委场景还要传
        ``operator_id`` / ``operator_name``（仅留痕）和 ``org_id``（inner v2 必填）。
        """
        _require_client_and_symbol(client_id, symbol)
        if not instruction_id or int(instruction_id) <= 0:
            raise ValueError("instruction_id is required and must be positive")
        if str(apply_amount or "").strip() == "":
            raise ValueError("apply_amount is required")
        if not str(agreement_ticket or "").strip():
            raise ValueError("agreement_ticket is required")
        if int(product_type) != PRIVATE_FUND_PRODUCT_TYPE:
            raise ValueError("product_type must be 2 (private fund) for private_fund_subscribe")

        params = {
            "instructionId": int(instruction_id),
            "applyAmount": str(apply_amount),
        }
        if pay_type is not None:
            params["payType"] = int(pay_type)
        if apply_currency is not None:
            params["applyCurrency"] = str(apply_currency)
        if apply_fee_amount is not None and str(apply_fee_amount).strip() != "":
            params["applyFeeAmount"] = str(apply_fee_amount).strip()
        if apply_gross_amount is not None and str(apply_gross_amount).strip() != "":
            params["applyGrossAmount"] = str(apply_gross_amount).strip()

        payload = {
            "productType": int(product_type),
            "confirmedAgreement": bool(confirmed_agreement),
            "agreementTicket": str(agreement_ticket),
            "clientId": int(client_id),
            "symbol": str(symbol),
            "params": params,
        }
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, operator_id, operator_name, org_id)
        return self.client.post("/v1/wealth/Subscribe", data=payload)

    def pri_fund_subscribe(self, *args, **kwargs):
        """Alias for :meth:`private_fund_subscribe`."""
        return self.private_fund_subscribe(*args, **kwargs)

    # Rwa Redeem
    def rwa_note_redeem(
        self,
        client_id,
        sub_account_id,
        symbol,
        instruction_id,
        apply_quantity,
        wallet_address,
        confirmed_agreement,
        agreement_ticket,
        product_type=17,
        apply_account_id=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        _require_client_and_symbol(client_id, symbol)
        if not instruction_id or int(instruction_id) <= 0:
            raise ValueError("instruction_id is required and must be positive")
        if str(apply_quantity or "").strip() == "":
            raise ValueError("apply_quantity is required")
        if not str(wallet_address or "").strip():
            raise ValueError("wallet_address is required")
        if not str(agreement_ticket or "").strip():
            raise ValueError("agreement_ticket is required")
        if int(product_type) != 17:
            raise ValueError("product_type must be 17 (RWA note) for rwa_note_redeem")

        params = {
            "instructionId": int(instruction_id),
            "applyQuantity": str(apply_quantity),
            "walletAddress": str(wallet_address),
        }

        payload = {
            "productType": int(product_type),
            "confirmedAgreement": bool(confirmed_agreement),
            "agreementTicket": str(agreement_ticket),
            "clientId": int(client_id),
            "symbol": str(symbol),
            "params": params,
        }
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, operator_id, operator_name, org_id)
        return self.client.post("/v1/wealth/Redeem", data=payload)

    # OrderCancel
    def order_cancel(
        self,
        client_id,
        sub_account_id,
        order_number=None,
        client_order_id=None,
        product_type=17,
        apply_account_id=None,
        operator_id=None,
        operator_name=None,
        org_id=None,
    ):
        if not client_id or int(client_id) <= 0:
            raise ValueError("client_id is required and must be positive")
        if not str(sub_account_id or "").strip() and not str(apply_account_id or "").strip():
            raise ValueError("sub_account_id or apply_account_id is required")
        if bool(str(order_number or "").strip()) == bool(str(client_order_id or "").strip()):
            raise ValueError("order_number and client_order_id are mutually exclusive, one of them is required")
        # 全委通道支持 1 公募 / 2 私募 / 3 债券 / 4 票据 / 17 RWA 票据（撤单由服务端按品类分发）。
        if int(product_type) not in OPS_PRODUCT_TYPES:
            raise ValueError(
                "product_type must be 1 (fund), 2 (private fund), "
                "4 (note) or 17 (RWA note)"
            )
        payload = {
            "productType": int(product_type),
            "clientId": int(client_id),
        }
        if order_number:
            payload["orderNumber"] = str(order_number)
        if client_order_id:
            payload["clientOrderId"] = str(client_order_id)
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        _apply_ops_trace_fields(payload, operator_id, operator_name, org_id)
        return self.client.post("/v1/wealth/OrderCancel", data=payload)

    # OrderDetail
    def order_detail(
        self,
        client_id,
        sub_account_id,
        order_number,
        product_type=17,
        apply_account_id=None,
    ):
        """订单详情：按 orderNumber 查询（财富域不支持 clientOrderId 定位）。"""
        if not client_id or int(client_id) <= 0:
            raise ValueError("client_id is required and must be positive")
        if not str(sub_account_id or "").strip() and not str(apply_account_id or "").strip():
            raise ValueError("sub_account_id or apply_account_id is required")
        if not str(order_number or "").strip():
            raise ValueError("order_number is required")
        if int(product_type) not in OPS_PRODUCT_TYPES:
            raise ValueError(
                "product_type must be 1 (fund), 2 (private fund), "
                "4 (note) or 17 (RWA note)"
            )
        payload = {
            "productType": int(product_type),
            "clientId": int(client_id),
            "orderNumber": str(order_number).strip(),
        }
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        return self.client.post("/v1/wealth/OrderDetail", data=payload)

    # OrderList
    def order_list(
        self,
        client_id=None,
        sub_account_id=None,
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
        apply_account_id=None,
        apply_account_ids=None,
        create_time_gte=None,
        update_time_gte=None,
        last_order_id=None,
    ):
        # clientId 只对单专户查询必填；跨客户批量（apply_account_ids）可不传。
        if client_id is not None and int(client_id) > 0:
            payload_client_id = int(client_id)
        elif apply_account_ids:
            payload_client_id = 0
        else:
            raise ValueError("client_id is required and must be positive")
        if not str(sub_account_id or "").strip() and not (
            str(apply_account_id or "").strip() or apply_account_ids
        ):
            raise ValueError("sub_account_id or apply_account_id is required")

        payload = {
            "start": int(start),
            "count": int(count),
            "within24Hours": bool(within_24_hours),
        }
        if payload_client_id > 0:
            payload["clientId"] = payload_client_id
        _apply_account_fields(payload, sub_account_id, apply_account_id)
        if apply_account_ids:
            payload["applyAccountIds"] = [str(x) for x in apply_account_ids]
        if from_date is not None:
            payload["fromDate"] = str(from_date)
        if to_date is not None:
            payload["toDate"] = str(to_date)
        if product_types is not None:
            payload["productTypes"] = [int(x) for x in product_types]
        if order_direction is not None:
            payload["orderDirection"] = [int(x) for x in order_direction]
        if order_status is not None:
            payload["orderStatus"] = [int(x) for x in order_status]
        if symbol is not None:
            payload["symbol"] = str(symbol)
        if account is not None:
            payload["account"] = str(account)
        if order_numbers is not None:
            payload["orderNumbers"] = [str(x) for x in order_numbers]
        if create_time_gte is not None and str(create_time_gte).strip():
            payload["createTimeGTE"] = str(create_time_gte).strip()
        if update_time_gte is not None and str(update_time_gte).strip():
            payload["updateTimeGTE"] = str(update_time_gte).strip()
        if last_order_id is not None:
            payload["lastOrderId"] = int(last_order_id)
        return self.client.post("/v1/wealth/OrderList", data=payload)
