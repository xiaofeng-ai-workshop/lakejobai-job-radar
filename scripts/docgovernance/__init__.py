#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doc-governance 脚本模块包：model / checks / board / classify / archive。

只读入口见 check-docs.py，归档独占入口见 archive-docs.py。
"""
from . import archive, board, checks, classify, model

__all__ = ["archive", "board", "checks", "classify", "model"]
