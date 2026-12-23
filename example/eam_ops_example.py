# -*- coding: utf-8 -*-
"""EAM 机构全委（HMAC）SDK 示例。

运行前准备：
    export FSOPENAPI_BASE_URL=https://openapi.fosunxcz.com
    export FSOPENAPI_API_KEY=ak_xxx
    export FSOPENAPI_SECRET=平台下发的 Secret
    export FSOPENAPI_CHANNEL=EAM

EAM 的 Key 必须走 HMAC；SDK 会自动切到 /api/ops 前缀，不建立会话。
"""
from fsopenapi import APIError, SDKClient

BASE_URL = "https://openapi.fosunxcz.com"
API_KEY = "ak_xxx"
SECRET = "your-secret"
CHANNEL = "EAM"

APPLY_ACCOUNT_ID = "9965544601"
CLIENT_ID = 45152
ORG_ID = "ORG-1"
OPERATOR_ID = "trader-01"
OPERATOR_NAME = "张三"


def main():
    client = SDKClient(
        BASE_URL,
        API_KEY,
        auth_mode="hmac",
        secret=SECRET,
        channel=CHANNEL,
        logging_enable=True,
    )

    # 1. 客户与账户
    accounts = client.opsAccount.list_accounts(page_no=1, page_size=50)
    print("账户列表:", accounts)

    # 2. 资产（EAM 可不传主户）
    summary = client.opsPortfolio.get_assets_summary(
        apply_account_id=APPLY_ACCOUNT_ID,
        currency="HKD",
    )
    print("资金汇总:", summary)

    holdings = client.opsPortfolio.get_holdings(
        apply_account_id=APPLY_ACCOUNT_ID,
        start=0,
        count=100,
    )
    print("实时持仓:", holdings)

    delayed = client.opsPortfolio.get_holdings_delayed([APPLY_ACCOUNT_ID])
    print("延时持仓:", delayed)

    balances = client.opsPortfolio.get_balance_delayed([APPLY_ACCOUNT_ID])
    print("延时余额:", balances)

    rate = client.opsPortfolio.get_exchange_rate("HKD", "USD")
    print("即期汇率:", rate)

    # 3. 结单
    statements = client.opsPortfolio.list_statements(
        apply_account_ids=[APPLY_ACCOUNT_ID],
        type=-1,
        page=1,
        size=20,
    )
    print("结单列表:", statements)

    items = (statements.get("data") or {}).get("list") or []
    if items:
        pdf = client.opsPortfolio.download_statement(APPLY_ACCOUNT_ID, items[0]["fileId"])
        print("结单文件:", pdf["fileName"], pdf["size"], "lossy=", pdf["lossy"])

    # 4. 理财申购（私募示例）
    agreement = client.opsWealth.product_agreement(
        product_symbol="pf198",
        client_id=CLIENT_ID,
        apply_account_id=APPLY_ACCOUNT_ID,
        product_type=2,
    )
    instruction = client.opsWealth.instruction_create(
        client_id=CLIENT_ID,
        apply_account_id=APPLY_ACCOUNT_ID,
        product_type=2,
    )

    order = client.opsWealth.private_fund_subscribe(
        client_id=CLIENT_ID,
        symbol="pf198",
        instruction_id=instruction["data"]["instructionId"],
        apply_amount="100000",
        confirmed_agreement=True,
        agreement_ticket=agreement["data"]["ticket"],
        apply_account_id=APPLY_ACCOUNT_ID,
        operator_id=OPERATOR_ID,
        operator_name=OPERATOR_NAME,
        org_id=ORG_ID,
    )
    print("申购结果:", order)

    # 5. 买入费率 / 分红 / 管理费
    print(client.opsWealth.user_fee_discount(
        client_id=CLIENT_ID,
        apply_account_id=APPLY_ACCOUNT_ID,
        product_symbol="pf198",
        apply_amount="100000",
    ))
    print(client.opsWealth.fund_dividend_list([APPLY_ACCOUNT_ID], page=1, size=20))
    print(client.opsWealth.mgmt_fee_rate_get(APPLY_ACCOUNT_ID, product_types=[1, 2, 4]))

    # 6. 产品库
    print(client.opsMarket.fund_list(start=1, count=20))
    print(client.opsMarket.prifund_list(start=1, count=20, apply_account_id=APPLY_ACCOUNT_ID))
    print(client.opsMarket.note_list(keyword="FCN", currency_list=["USD", "HKD"]))


if __name__ == "__main__":
    try:
        main()
    except APIError as exc:
        print(f"接口错误: code={exc.code} message={exc.message} requestId={exc.request_id}")
        raise
