"""tileglaze 域规则错误（空读估算、互斥拦车等业务拦截）。"""
from __future__ import annotations


class RuleError(Exception):
    """业务规则拦截：请求违反窑台口径，整笔不得落库。"""
