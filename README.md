# Fosun Wealth OpenAPI Python SDK

复星财富 OpenAPI 的 Python 客户端封装，支持会话鉴权（ECDH）与机构全委签名鉴权（HMAC），提供账户、交易、组合、理财、产品库与行情等接口。

## 环境要求

- Python 3.8+
- 依赖：`requests`、`cryptography`

## 安装

### 从源码安装

如果希望集成到您的业务代码中，也可以将 `openapi-python-sdk` 目录复制到您的业务项目，并在您的业务代码目录下执行下面的安装命令：

下面是一个完整的样例目录结构，外层为业务工程目录：

```
mybusiness/
├── example.py   # 示例代码（业务侧调用）
├── openapi-python-sdk/
│   ├── fsopenapi/             # SDK 主代码包
│   │   ├── __init__.py
│   │   ├── client.py
│   │   ├── ...                # 其他模块
│   ├── README.md
│   ├── pyproject.toml
│   ├── setup.py
│   └── ...
└── ...
```

安装和调用方式举例：

在 `mybusiness` 目录下执行：

```bash
pip install -e ./openapi-python-sdk
```

在 `example.py` (可拷贝openapi-python-sdk下example.py)中即可导入并调用 SDK：

```python
from fsopenapi import SDKClient
# ...
```

```bash
pip install -e ./openapi-python-sdk
```

将自动安装依赖 `requests`、`cryptography`。

**注意**：SDK 通过环境变量或密钥文件获取密钥内容。如果未检测到密钥，将直接抛出异常并停止运行。  
请在启动前配置以下环境变量（例如在 `.env` 文件或操作系统环境中设置）：

- `FSOPENAPI_SERVER_PUBLIC_KEY`:  设置为您的公钥内容（PEM 格式，单行/多行均可）  
- `FSOPENAPI_CLIENT_PRIVATE_KEY`: 设置为您的私钥内容（PEM 格式，单行/多行均可）  
- `FSOPENAPI_SERVER_PUBLIC_KEY_PATH`: 可选；服务端公钥 PEM 文件路径，设置后优先于 `FSOPENAPI_SERVER_PUBLIC_KEY`  
- `FSOPENAPI_CLIENT_PRIVATE_KEY_PATH`: 可选；客户端身份私钥 PEM 文件路径，设置后优先于 `FSOPENAPI_CLIENT_PRIVATE_KEY`；SDK **默认不校验文件 mode**（当前未在 Linux 实机验证 0600 语义），生产环境仍建议 `chmod 600` 或 `0400`  
- `FSOPENAPI_ENFORCE_KEY_FILE_PERMISSIONS`: 可选；设为 `1/true/yes/on` 时在 POSIX 上启用私钥文件权限校验（0600 通过；0644 或其他用户可访问拒绝；同组只读需属组属于进程有效组/附加组）。默认关闭，建议在 Linux/macOS 验证后再开启  
- `SDK_TYPE`: 可选；默认走 `/api` 前缀，设置为 `ops` 时走 `/api/ops` 前缀  
- `FSOPENAPI_LANG`: 可选；请求头 `X-Lang` 的语言，合法值为 `zhCn`（默认）、`zhTc`、`en`
- `FSOPENAPI_CLIENT_SSL_VERIFY`: 可选；SDK 客户端对 OpenAPI 服务端的 HTTPS 证书校验，默认 `true`

**HMAC（EAM 机构全委）模式**下不需要 ECDH 公私钥，改为配置：

- `FSOPENAPI_AUTH_MODE=hmac`: 启用 HMAC 签名鉴权（默认 `ecdh`）
- `FSOPENAPI_SECRET`: 平台下发的 Secret（直接按 UTF-8 作为 HMAC key，无需 Base64 解码）
- `FSOPENAPI_CHANNEL`: 平台下发的渠道标识，EAM 接入固定 `EAM`
- `SDK_TYPE`/`api_prefix` 会自动切到 `/api/ops`；HMAC Key 只能访问 `/api/ops/v1`

也可以直接在构造时传 `auth_mode="hmac", secret="...", channel="EAM"`，避免依赖环境变量。

例如（Linux/macOS bash）：

```bash
export FSOPENAPI_SERVER_PUBLIC_KEY="$(cat ./server_public.pem)"
export FSOPENAPI_CLIENT_PRIVATE_KEY="$(cat ./client_private.pem)"
export SDK_TYPE=ops
export FSOPENAPI_LANG=en
```

也可以改用密钥文件，避免私钥进入环境变量或被子进程继承：

```bash
chmod 600 ./client_private.pem
export FSOPENAPI_SERVER_PUBLIC_KEY_PATH="$(pwd)/server_public.pem"
export FSOPENAPI_CLIENT_PRIVATE_KEY_PATH="$(pwd)/client_private.pem"
```

Kubernetes Secret / Docker Secret 挂载私钥时，`defaultMode` / `mode` 建议设为 `0400` 或 `0600`；如果容器以非 root 运行并使用 fsGroup，可以设为 `0440`（属组设为容器的 fsGroup）。SDK **默认不强制校验文件 mode**；如设置 `FSOPENAPI_ENFORCE_KEY_FILE_PERMISSIONS=1`，0644（其他用户可读）会被拒绝，同组只读在属组匹配时通过。服务端公钥不做权限限制。同时设置 `FSOPENAPI_CLIENT_PRIVATE_KEY` 与 `FSOPENAPI_CLIENT_PRIVATE_KEY_PATH` 时，以 `_PATH` 为准。

未设置 `FSOPENAPI_LANG` 时，SDK 自动使用 `zhCn`（简体）。握手与业务 REST 请求均会携带 `X-Lang`，无需在业务代码中手动设置。

如果密钥未通过环境变量或密钥文件正确提供，SDK 初始化会抛出错误并提示密钥缺失。

如果不设置 `SDK_TYPE`，SDK 默认请求 `/api/v1/...`；
如果设置 `SDK_TYPE=ops`，SDK 会自动请求 `/api/ops/v1/...`，业务代码仍然只需要调用 SDK 提供的方法，无需手动拼接前缀。

所有 HTTP 请求默认超时为 `(5, 30)` 秒（连接/读取），可通过 `SDKClient(..., request_timeout=(connect, read))` 调整；`SessionCreate` 与业务请求均生效。

### 会话快照：加密写入与旧版迁移

`client.dump_session(password)` 返回 `formatVersion=2` 的加密快照。请使用 `write_session_snapshot(path, snapshot)` 写盘，它会在 POSIX 下以 `0600` 权限原子写入（Windows 继承目录 ACL，建议放在仅服务账号可访问的目录），并拒绝 V1/明文快照；不要再用 `json.dump` 直接写文件。

```python
from fsopenapi import SDKClient, write_session_snapshot

client = SDKClient()
snapshot = client.dump_session(password=password)
write_session_snapshot("./session.json", snapshot)
```

旧版 SDK 生成的 `session.json` 是**明文私钥**，新版本会拒绝恢复（`formatVersion` 不是 2）。升级步骤：

1. 停掉所有共用同一 API Key 的进程（一个 Key 同时只有一个有效 Session，避免互踢）。
2. 备份后删除旧 `session.json`；文件含明文私钥，不要再保留或提交到仓库。
3. 用新版本启动一个进程重建会话，并用 `write_session_snapshot()` 保存；其他进程用同一密码恢复。
4. 如需保留当前会话，可用 `migrate_session_snapshot(path, password)` 把 V1 快照原地重写为 V2 加密快照；迁移前会校验 key/nonces 能完成 ECDH。如果文件已经是 V2 但权限是 `0644`，调用同一个函数也会把它重写为 `0600`：

```python
from fsopenapi import migrate_session_snapshot

migrate_session_snapshot("./session.json", password=password)
```

注意：迁移只做文件替换，不保证旧数据在磁盘块层面被擦除；安全要求高的环境建议删除旧文件后重新建会话。快照密码同样属于敏感信息，建议从密钥文件、交互输入或密钥管理服务获取，不要硬编码在代码里。

### OPS 与个人接口分离（平铺入口）

同一 `SDKClient`，前缀由 `SDK_TYPE`（或构造时 `api_prefix`）控制；**对外属性名分开**，便于后续解耦个人接口：

| 场景 | 入口 | 说明 |
|------|------|------|
| 个人用户 | `client.trade` / `client.portfolio` / `client.account` | 个人路径；后续可独立演进 |
| OPS 配对（ECDH） | `client.opsTrade` / `client.opsPortfolio` / `client.opsAccount` / `client.opsWealth` / `client.opsMarket` | `apply_account_id` **必填**（账户列表/汇率/产品库除外）；EAM 可不传 `sub_account_id` |
| EAM 机构全委（HMAC） | 同上 | 无会话；仅 `/api/ops/v1`；需 `secret` + `channel` |

```python
import os
from fsopenapi import SDKClient

os.environ["SDK_TYPE"] = "ops"
client = SDKClient(BASE_URL, API_KEY)

# 账户列表
accounts = client.opsAccount.list_accounts()

# 买卖信息 / 下单：MAIN + apply(EAM/AM)
bid = client.opsTrade.get_bid_ask_info(
    sub_account_id="368241963",
    apply_account_id="9969255001",
    stock_code="CIF",
    market_code="us",
    direction=1,
    order_type=3,
    price="1.00",
)
order = client.opsTrade.create_order(
    sub_account_id="368241963",
    apply_account_id="9969255001",
    stock_code="CIF",
    direction=1,
    order_type=3,
    quantity="1",
    price="1.00",
    market_code="us",
    currency="USD",
    time_in_force=2,
)

# 订单详情：MAIN + apply(EAM/AM)
detail = client.opsTrade.get_order_detail(
    sub_account_id="368241963",
    apply_account_id="9969255001",
    order_id="order-xxx",
)
print(detail)
```

请勿再用个人 `client.trade.*` 拼 OPS 配对参数；OPS 场景统一走 `client.opsTrade` / `opsPortfolio` / `opsAccount` / `opsWealth` / `opsMarket`。

### EAM 机构全委（HMAC）

EAM 使用平台下发的 `API Key + Secret + X-Channel` 直接签名，不建立会话、不加密请求体。SDK 会自动生成 `X-Timestamp`（毫秒）、`X-Nonce`、`X-Request-Id` 并按 6 行规范串计算 `X-Signature`。

```python
from fsopenapi import SDKClient

client = SDKClient(
    "https://openapi.fosunxcz.com",
    "ak_xxx",
    auth_mode="hmac",
    secret="平台下发的 Secret",
    channel="EAM",
)

# 客户与账户列表（全委视图）
accounts = client.opsAccount.list_accounts(page_no=1, page_size=50)

# 单专户实时资产（EAM 可不传主户）
summary = client.opsPortfolio.get_assets_summary(
    apply_account_id="9965544601",
    currency="HKD",
)

# 批量延时持仓 / 余额（1~50 个专户）
holdings = client.opsPortfolio.get_holdings_delayed(["9965544601", "9965544602"])
balances = client.opsPortfolio.get_balance_delayed(["9965544601", "9965544602"])

# 结单
statements = client.opsPortfolio.list_statements(
    apply_account_ids=["9965544601"], type=-1, page=1, size=20,
)
pdf = client.opsPortfolio.download_statement("9965544601", statements["data"]["list"][0]["fileId"])

# 理财：申购（公募/私募/票据/RWA；债券暂未开放）
agreement = client.opsWealth.product_agreement(
    product_symbol="pf198", client_id=45152, apply_account_id="9965544601", product_type=2,
)
instruction = client.opsWealth.instruction_create(
    client_id=45152, apply_account_id="9965544601", product_type=2,
)
order = client.opsWealth.private_fund_subscribe(
    client_id=45152, symbol="pf198",
    instruction_id=instruction["data"]["instructionId"],
    apply_amount="100000",
    confirmed_agreement=True,
    agreement_ticket=agreement["data"]["ticket"],
    apply_account_id="9965544601",
    operator_id="trader-01", operator_name="张三", org_id="ORG-1",
)

# 买入费率 / 分红 / 管理费
fee = client.opsWealth.user_fee_discount(
    client_id=45152, apply_account_id="9965544601", product_symbol="pf198",
)
dividends = client.opsWealth.fund_dividend_list(
    ["9965544601"], page=1, size=20,
)
client.opsWealth.mgmt_fee_rate_set("9965544601", "SET", [
    {"productType": 1, "annualRate": "1.2000"},
])

# 产品库（公募/私募/票据）
funds = client.opsMarket.fund_list(start=1, count=20)
prifund = client.opsMarket.prifund_detail(symbol="pf198")
notes = client.opsMarket.note_list(keyword="FCN", currency_list=["USD", "HKD"])
```

已覆盖的 ops 接口：

| 分组 | 方法 |
|------|------|
| 账户 | `list_accounts` |
| 资产 | `get_assets_summary`、`get_holdings`、`get_holdings_delayed`、`get_balance_delayed`、`get_interest_daily`、`get_exchange_rate`、`list_statements`、`download_statement` |
| 股票交易 | `create_order`、`cancel_order`、`order_modify`、`list_orders`、`get_order_detail`、`get_bid_ask_info`、`get_cash_flows`、订阅四接口 |
| 理财交易 | `product_agreement`、`instruction_create`、公募/私募/票据/RWA 申购、公募/RWA 赎回、`order_cancel`、`order_detail`、`order_list`、`user_fee_discount`、`fund_dividend_list`、`mgmt_fee_*` |
| 产品库 | 公募 12 个（search/list/quote/brief/perfTrend/historyReturn/historyNav/holding/assetSize/tradingRule/compose/file）、私募 8 个、票据 3 个 |

> 申购/赎回/撤单在 ops 通道要求 `operator_id`、`operator_name`（仅留痕）；公募/私募申购与公募赎回还需 `org_id`（必须与平台登记一致）。结单下载建议使用 HMAC Key；网关当前会把 PDF 包成 JSON 字符串，非 UTF-8 字节会丢失（返回 `lossy=True`），需要完整文件请走平台修复后的通道。

## 快速开始

```python
import logging

from fsopenapi import APIError, AuthenticationError, SDKClient

BASE_URL = "https://your-gateway-host"  # 网关 base_url，不含末尾 /
API_KEY = "your-api-key"

logging.basicConfig(level=logging.INFO)

client = SDKClient(BASE_URL, API_KEY, logging_enable=True)

# 会话由 SDK 自动管理（ECDH 握手、续期），首次调用业务接口时会自动建连
# 查询账户列表
accounts = client.account.list_accounts()
print(accounts)

# 查询持仓（可选 sub_account_id、分页等）
holdings = client.portfolio.get_holdings(sub_account_id="your-sub-account-id", start=0, count=20)
print(holdings)

# 行情（不加密）
quote = client.market.quote(codes=["hk00700", "usAAPL"])
print(quote)
```

## 日志接入

SDK 使用 Python 标准 `logging`，默认不会主动配置全局日志系统，也不会自动创建日志文件。

- 如果业务方已经有自己的日志体系，建议直接传入自定义 logger
- 如果业务方只想快速查看 SDK 日志，可在应用入口自行配置 `logging`
- SDK 默认只输出安全摘要日志，不会记录完整 `api_key`、密钥、签名、nonce、完整请求/响应 body
- `logging_enable=True` 时才会输出 SDK 请求/会话日志
- `log_body=True` 会在日志中追加脱敏后的请求/响应体，默认关闭

### 1. 使用业务方自己的 logger

```python
import logging

from fsopenapi import JsonFormatter, SDKClient

handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())

sdk_logger = logging.getLogger("myapp.fsopenapi")
sdk_logger.setLevel(logging.INFO)
sdk_logger.addHandler(handler)
sdk_logger.propagate = False

client = SDKClient(BASE_URL, API_KEY, logger=sdk_logger)
```

### 2. 使用 SDK 默认命名 logger

```python
import logging

logging.basicConfig(level=logging.INFO)
logging.getLogger("fsopenapi").setLevel(logging.INFO)

client = SDKClient(BASE_URL, API_KEY, logging_enable=True)
```

### 3. 显式控制请求日志粒度

```python
client = SDKClient(
    BASE_URL,
    API_KEY,
    logger=sdk_logger,
    logging_enable=True,
    log_body=True,
)
```

- `logging_enable=False`：即使业务方配置了 logger，SDK 也不会主动输出请求/会话日志
- `logging_enable=True, log_body=False`：输出安全摘要日志，适合生产默认配置
- `logging_enable=True, log_body=True`：输出脱敏后的请求/响应体，适合排查问题时临时开启

### 4. `log_body=True` 示例

```python
import logging

from fsopenapi import JsonFormatter, SDKClient

handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())

sdk_logger = logging.getLogger("myapp.fsopenapi.debug")
sdk_logger.setLevel(logging.INFO)
sdk_logger.addHandler(handler)
sdk_logger.propagate = False

client = SDKClient(
    BASE_URL,
    API_KEY,
    logger=sdk_logger,
    logging_enable=True,
    log_body=True,
)

client.trade.create_order(
    sub_account_id="sub-xxx",
    stock_code="00700",
    direction=1,
    order_type=1,
    quantity="100",
    price="350.00",
    market_code="hk",
    currency="HKD",
)
```

开启后，日志中会额外带上脱敏后的 `request_body`、`query_params`、`response_body` 或 `response_text`。建议仅在排查问题时临时开启，排查完成后关闭。

常见日志事件包括：

- `session_create_start`
- `session_create_success`
- `session_restore_success`
- `session_refresh_required`
- `request_start`
- `request_success`
- `response_business_error`
- `response_decrypt_failed`
- `request_http_error`

## 模块说明

| 模块 | 说明 |
|------|------|
| `client.session` | 会话管理：创建/查询/删除会话、本地会话状态（仅 ECDH） |
| `client.account` | 账户：交易账户列表 |
| `client.portfolio` | 组合：资金汇总、持仓、每日利息 |
| `client.trade` | 交易：下单、改单、撤单、订单列表、订单详情、资金流水、买卖信息、订阅管理 |
| `client.wealth` | 理财：产品协议、指令、RWA 申购赎回、订单查询 |
| `client.opsAccount` | 全委：客户与账户列表 |
| `client.opsPortfolio` | 全委资产：资金汇总、持仓、延时批量持仓/余额、每日利息、汇率、结单 |
| `client.opsTrade` | 全委股票交易：下单、改单、撤单、订单查询、买卖信息、资金流水、订阅 |
| `client.opsWealth` | 全委理财：申购 1/2/4/17、赎回 1/17、撤单 1/2/4/17、订单列表/详情、买入费率、分红、管理费 |
| `client.opsMarket` | 全委产品库：公募、私募、票据的列表/详情/行情/文件等 |
| `client.market` | 行情：报价、K 线、分时、盘口、逐笔、经纪队列 |

## 使用示例

### 1. 会话管理

```python
# 创建会话（通常由 SDK 内部自动调用）
session_info = client.session.create_session()
print(session_info)  # sessionId, serverPublicKey, expiresIn, expiresAt

# 查询服务端当前会话
current = client.session.query_session()
print(current)

# 检查本地会话是否有效
if client.session.is_session_valid():
    print("会话有效")

# 主动登出
client.session.delete_session()
```

### 2. 账户

```python
# 账户列表（空 body）
accounts = client.account.list_accounts()
```

### 3. 组合

```python
# 资金汇总（可按 sub_account_id、client_id、currency 筛选）
summary = client.portfolio.get_assets_summary(sub_account_id="sub-xxx")

# 持仓列表（分页、产品类型、币种、标的等）
holdings = client.portfolio.get_holdings(
    sub_account_id="sub-xxx",
    start=0,
    count=100,
    product_types=[1, 2],
    currencies=["HKD", "USD"],
)

# 每日利息（恒生/老虎双柜台由中台聚合；日期 yyyy-MM-dd，缺省近 30 天，跨度上限 90 天）
interest = client.portfolio.get_interest_daily(
    sub_account_id="sub-xxx",
    from_date="2026-10-01",
    to_date="2026-10-31",
    currency="USD",
)
```

### 4. 交易

```python
# 下单（限价单示例）
order = client.trade.create_order(
    sub_account_id="sub-xxx",
    stock_code="00700",
    direction=1,       # 1 买 2 卖
    order_type=1,     # 限价
    quantity="100",
    price="350.00",
    market_code="hk",
    currency="HKD",
)
print(order)

# 撤单
client.trade.cancel_order(order_id="order-xxx", sub_account_id="sub-xxx")

# 改单
modified = client.trade.order_modify(
    sub_account_id="sub-xxx",
    order_id="order-xxx",
    modify_type=1,  # 1 修改普通订单参数，2 修改条件单参数
    quantity="100",
    price="351.00",
)
print(modified)

# 订单列表（分页、状态、日期、方向等;show_type 0=正股 1=正股+期权 2=只期权）
orders = client.trade.list_orders(
    sub_account_id="sub-xxx",
    start=0,
    count=20,
    status_arr=[20, 40],
    from_date="2025-01-01",
    to_date="2025-01-31",
    show_type=2,  # 仅查期权时传 2
)

# 订单详情（含费用明细 feeDetail 与成交明细 transactionList）；期权时传 product_type=15
detail = client.trade.get_order_detail(
    sub_account_id="sub-xxx",
    order_id="order-xxx",
    product_type=15,  # 普通股票可不传
)
print(detail)
print(detail["data"]["feeDetail"])
print(detail["data"]["transactionList"])

# 资金流水
flows = client.trade.get_cash_flows(
    sub_account_id="sub-xxx",
    trade_date_from="2025-01-01",
    trade_date_to="2025-01-31",
)

# 买卖信息（下单前校验）；期权时传 product_type=15、expiry、strike、right
bid_ask = client.trade.get_bid_ask_info(
    sub_account_id="sub-xxx",
    stock_code="00700",
    order_type=3,
    market_code="hk",
    quantity="100",
    direction=1,
    product_type=15, expiry="20260327", strike="125.00", right="CALL",  # 期权
    # apply_account_id="apply-xxx",
)

# 创建交易订阅（当前仅暴露 `orderUpdate`，`channel_type=1` 表示 HTTP Webhook）
subscription = client.trade.create_subscription(
    event_type="orderUpdate",
    endpoint="https://your-partner-host/webhook",
)
print(subscription)

# 查询订阅列表
subscriptions = client.trade.list_subscriptions(start=0, count=20)
print(subscriptions)

# 按事件类型过滤（当前仅支持 orderUpdate）
filtered = client.trade.list_subscriptions(
    start=0,
    count=20,
    event_type="orderUpdate",
)
print(filtered)

# 更新订阅回调地址
updated = client.trade.update_subscription(
    subscription_id=123456,
    endpoint="https://your-partner-host/webhook/v2",
)
print(updated)

# 删除订阅
deleted = client.trade.delete_subscription(subscription_id=123456)
print(deleted)
```

### 5. 行情

```python
# 批量报价（codes 为 marketCode+stockCode，如 hk00700、usAAPL）
quote = client.market.quote(codes=["hk00700", "usAAPL"])

# K 线（code 格式: marketCode + stockCode，如 hk00700）
klines = client.market.kline("hk00700", ktype="day", num=30)

# 分时
min_data = client.market.min("hk00700", count=5)

# 盘口/买卖档
orderbook = client.market.orderbook("hk00700", count=5)

# 逐笔成交
ticks = client.market.tick("hk00700", count=20, id=-1)

# 买卖盘经纪商队列
brokers = client.market.broker_list("hk00700")
```

## 异常处理

```python
from fsopenapi import APIError, AuthenticationError, PermissionError, CacheError

try:
    data = client.account.list_accounts()
except AuthenticationError as e:
    print(f"鉴权失败: {e.code} - {e.message}")
except PermissionError as e:
    print(f"权限错误: {e.code} - {e.message}")
except APIError as e:
    print(f"接口错误: {e.code} - {e.message} (requestId: {e.request_id})")
```

## 注意事项

1. **base_url**：填写网关完整 base_url（如 `https://host`），不要以 `/` 结尾。
2. **API Key**：由开放平台下发，请勿泄露。
3. **会话**：ECDH 模式下 SDK 会自动完成建连与过期前续期，业务侧一般无需手动调用 `session.create_session()`；HMAC 模式无会话，`dump_session`/`restore_session` 不可用。
4. **行情接口**：走 `/market/`，仅签名不加密；交易/账户等接口请求体与响应支持 AES-GCM 加解密（HMAC 模式按约定不加密）。
