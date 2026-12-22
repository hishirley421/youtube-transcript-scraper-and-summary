#!/usr/bin/env python3
"""统一的 HTTP 退避重试，供 fetch_transcript / notion_upload / notion_read 共用。

重试策略（只在重试有意义时重试，绝不对客户端错误或编程错误空转）：
  - 网络异常（requests.RequestException / OSError）→ 指数退避重试
  - 429 与 5xx → 指数退避重试；429 带 Retry-After（秒数或 HTTP-date）时优先遵循并受上限保护
  - 其他 4xx（400/401/403/404）与编程异常 → 立即返回 / 抛出
"""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import sys
import time
import typing

try:
    import requests
except ModuleNotFoundError as exc:
    print(
        f"[ERROR] 缺少运行依赖：{exc.name}。请先激活虚拟环境并执行 `pip install -r requirements.txt`。",
        file=sys.stderr,
    )
    raise

DEFAULT_RETRIES = 4
DEFAULT_BACKOFF = 1.5          # 退避基数：1.5s, 3s, 6s, 12s
MAX_RETRY_AFTER = 60.0         # Retry-After 单次等待上限（秒），防无限挂起
RETRY_STATUS = {429, 500, 502, 503, 504}


def _parse_retry_after(value: typing.Optional[str]) -> typing.Optional[float]:
    """解析 Retry-After 头（支持非负秒数或 RFC HTTP-date），返回受上限保护的等待秒数。"""
    if not value:
        return None
    raw = value.strip()
    try:
        secs = float(raw)
        return max(0.0, min(secs, MAX_RETRY_AFTER))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        secs = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, min(secs, MAX_RETRY_AFTER))
    except Exception:
        return None


def request_with_retry(
    method: str,
    url: str,
    *,
    retries: int = DEFAULT_RETRIES,
    backoff: float = DEFAULT_BACKOFF,
    timeout: int = 30,
    label: str = "",
    **kwargs,
) -> requests.Response:
    """带退避重试的请求。返回 Response；重试用尽仍是网络异常则抛出最后一次异常。

    注意：HTTP 错误码不抛异常，原样返回 Response，由调用方按自身语义处理。
    """
    tag = f"[{label}] " if label else ""
    last_exc: typing.Optional[Exception] = None

    for attempt in range(retries + 1):
        try:
            resp = requests.request(method, url, timeout=timeout, **kwargs)
        except (requests.RequestException, OSError) as e:
            last_exc = e
            if attempt == retries:
                raise
            wait = backoff * (2 ** attempt)
            print(f"{tag}网络异常（{type(e).__name__}: {e}），{wait:.0f}s 后重试 "
                  f"（第 {attempt + 1}/{retries} 次）", file=sys.stderr)
            time.sleep(wait)
            continue

        if resp.status_code not in RETRY_STATUS or attempt == retries:
            return resp

        wait = backoff * (2 ** attempt)
        retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
        if retry_after is not None:
            wait = min(max(wait, retry_after), MAX_RETRY_AFTER)
        print(f"{tag}HTTP {resp.status_code}，{wait:.0f}s 后重试 "
              f"（第 {attempt + 1}/{retries} 次）", file=sys.stderr)
        time.sleep(wait)

    if last_exc:
        raise last_exc
    return resp


def get(url: str, **kwargs) -> requests.Response:
    return request_with_retry("GET", url, **kwargs)


def post(url: str, **kwargs) -> requests.Response:
    return request_with_retry("POST", url, **kwargs)


def patch(url: str, **kwargs) -> requests.Response:
    return request_with_retry("PATCH", url, **kwargs)
