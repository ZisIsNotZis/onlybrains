# OnlyBrains 离线复验

[克隆仓库与快速开始](README.md) · [看板](DASHBOARD.md) · [相邻方法与选择](AGENTS.md#相邻方法与选择)

在仓库根目录运行 README 中的复验命令。脚本从归档重建提示词、核对返回记录与评分，在临时目录清理中间结果，不会覆盖 runs。不要用 Python -O，部分历史检查依赖断言。成功时最后一行为 `Verified checkpoint_audit`。

开发者可再运行以下命令检查生成的看板和单元测试。

```sh
.venv/bin/python -m pip install pytest
.venv/bin/python scripts/ob_dashboard.py | diff -u DASHBOARD.md -
.venv/bin/python -m pytest -q
```

看板应无差异。如遇校验失败，用 git status 检查本地改动并核对提交号，保留原始文件。不要用重新采样覆盖失败记录。公开范围见[数据说明](DATA.md)。
