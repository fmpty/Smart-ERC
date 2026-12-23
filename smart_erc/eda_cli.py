# -*- coding: utf-8 -*-
"""嘉立创EDA专业版 CLI（lceda-pro / easyeda-pro）适配层。

所有与编辑器的交互都走官方 CLI，不读写 SQLite、不注入未公开接口：
    doctor                       探测桥接与版本
    format validate --file       校验我们生成的 eprj3 源码是否合法
    open --path *.eprj3          打开工程并建立会话
    invoke --session --code-file 在编辑器命令空间里调用 eda.* 扩展 API
    session close                收尾关会话

统一 JSON envelope 处理：先检查顶层 ok，失败时把 error 抛出来。
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile


DEFAULT_PATHS = [
    os.environ.get("LCEDA_CLI", ""),
    r"D:/Program Files/lceda-pro/lceda-pro",
    r"C:/Program Files/lceda-pro/lceda-pro",
    r"D:/Program Files/easyeda-pro/easyeda-pro",
    "lceda-pro",
    "easyeda-pro",
]


class EdaCliError(RuntimeError):
    pass


def _envelope(stdout: str) -> dict:
    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    raise EdaCliError("CLI 未返回 JSON envelope:\n" + stdout[-1200:])


def find_cli() -> str:
    for p in DEFAULT_PATHS:
        if not p:
            continue
        if os.path.isfile(p):
            return p
        try:
            subprocess.run([p, "doctor"], capture_output=True, timeout=20)
            return p
        except (OSError, subprocess.TimeoutExpired):
            continue
    raise EdaCliError("找不到 lceda-pro CLI。请安装桌面客户端或设置 LCEDA_CLI 环境变量。")


class EdaCli:
    def __init__(self, exe: str | None = None):
        self.exe = exe or find_cli()

    def run(self, *args: str, timeout: int = 120, stdin: str | None = None) -> dict:
        try:
            r = subprocess.run(
                [self.exe, *args], input=stdin, capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise EdaCliError(f"CLI 超时: {' '.join(args)}") from e
        out = _envelope(r.stdout)
        if not out.get("ok"):
            err = out.get("error", {})
            raise EdaCliError(f"{err.get('code','CLI_ERROR')}: {err.get('message', out)}")
        return out.get("value")

    def doctor(self) -> dict:
        return self.run("doctor")

    def validate(self, file: str, lenient: bool = False) -> dict:
        args = ["format", "validate", "--file", file.replace("\\", "/")]
        if lenient:
            args += ["--lenient", "true"]
        return self.run(*args)

    def open(self, path: str, headless: bool = True) -> str:
        v = self.run("open", "--path", path.replace("\\", "/"),
                     "--headless", "true" if headless else "false", timeout=180)
        return v["sessionId"]

    def invoke(self, session: str, code: str, timeout: int = 180):
        return self.run("invoke", "--session", session, "--code-file", "-",
                        "--timeout", str(timeout * 1000), stdin=code, timeout=timeout + 20)

    def close(self, session: str):
        try:
            return self.run("session", "close", "--session", session)
        except EdaCliError:
            return None

    def drc(self, session: str, pcb_uuid: str = "") -> list:
        """激活 PCB 画布并执行 DRC，返回违规分组树（空数组 = 全部通过）。

        工程树是异步加载的：open 之后必须轮询 getCurrentProjectInfo() 直到
        data 里出现 Board/PCB，否则 openDocument 会返回 undefined。
        """
        code = f"""
let cur = null, i = 0;
for (; i < 40; i++) {{
  cur = await eda.dmt_Project.getCurrentProjectInfo();
  if (cur && cur.data && cur.data.length) break;
  await new Promise(r => setTimeout(r, 700));
}}
if (!cur || !cur.data || !cur.data.length) throw new Error('工程文档树未就绪');
const pcb = cur.data.map(b => b.pcb).filter(Boolean)[0];
if (!pcb) throw new Error('工程内没有 PCB 文档');
const uuid = {json.dumps(pcb_uuid)} || pcb.uuid;
const tab = await eda.dmt_EditorControl.openDocument(uuid);
if (!tab) throw new Error('openDocument failed: ' + uuid);
await eda.dmt_EditorControl.waitForDocumentReady(uuid);
const r = await eda.pcb_Drc.check(true, false, true);
return {{uuid: uuid, tabId: tab, violations: r}};
"""
        v = self.invoke(session, code)
        return (v or {}).get("violations", [])

    def project_info(self, session: str) -> dict:
        return self.invoke(session, "return await eda.dmt_Project.getCurrentProjectInfo();")


class EdaSession:
    """用完自动关闭会话，避免编辑器窗口堆积。"""

    def __init__(self, cli: EdaCli, project_index: str, headless: bool = True):
        self.cli, self.project_index, self.headless = cli, project_index, headless
        self.session = ""

    def __enter__(self):
        self.session = self.cli.open(self.project_index, self.headless)
        return self

    def __exit__(self, *exc):
        if self.session:
            self.cli.close(self.session)
            self.session = ""
