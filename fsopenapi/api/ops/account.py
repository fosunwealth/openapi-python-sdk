from .prefix import ensure_ops_api_prefix


class OpsAccountAPI:
    def __init__(self, client):
        self.client = client

    def list_accounts(
        self,
        apply_account_ids=None,
        search_key=None,
        account_subject=None,
        open_date_start=None,
        open_date_end=None,
        page_no=None,
        page_size=None,
    ):
        """查询当前 Key 授权名单内的客户与账户列表（EAM 全委视图）。

        apply_account_ids：专户过滤，最多 100 个；search_key：账号/客户号/中英文名模糊匹配；
        account_subject：PERSONAL / ENTERPRISE；日期格式 YYYY-MM-DD；
        page_no 从 1 起，page_size 默认 50、最大 100。
        """
        ensure_ops_api_prefix(self.client)
        payload = {}
        if apply_account_ids:
            ids = [str(x).strip() for x in apply_account_ids if str(x).strip()]
            if len(ids) > 100:
                raise ValueError("apply_account_ids supports at most 100 accounts")
            if ids:
                payload["applyAccountIds"] = ids
        if search_key is not None and str(search_key).strip():
            payload["searchKey"] = str(search_key).strip()
        if account_subject is not None and str(account_subject).strip():
            payload["accountSubject"] = str(account_subject).strip().upper()
        if open_date_start is not None and str(open_date_start).strip():
            payload["openDateStart"] = str(open_date_start).strip()
        if open_date_end is not None and str(open_date_end).strip():
            payload["openDateEnd"] = str(open_date_end).strip()
        if page_no is not None:
            payload["pageNo"] = int(page_no)
        if page_size is not None:
            size = int(page_size)
            if size < 1 or size > 100:
                raise ValueError("page_size must be between 1 and 100")
            payload["pageSize"] = size
        return self.client.post("/v1/account/Accounts", data=payload)
