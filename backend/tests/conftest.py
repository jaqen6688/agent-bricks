"""pytest 配置：让 tests/ 里的测试能 import 到 app 包。

原理：测试文件在 backend/tests/ 下，Python 默认找不到上一级的 app 包，
把 backend 目录插到 sys.path 最前面即可（和 brick_01_cli.py 的做法一致）。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
