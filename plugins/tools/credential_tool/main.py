"""
凭据安全存储工具插件 - 由 keyring + cryptography 开源库组装
- save: 保存凭据（参数: domain, username, password, extra 可选）
- get: 获取凭据（参数: domain）→ 只回 {username, has_password} 脱敏摘要，
       绝不把 password / extra 等明文回传模型上下文（G3 安全止血 2026-12-08）
- list: 列出所有已保存的域名
- delete: 删除凭据（参数: domain）
- fill_form: 自动填充页面登录表单（参数: domain, page 由 Agent 传入）

存储策略：
- 方案 A（优先）：keyring 对接系统密钥链（Windows Credential Manager / macOS Keychain / Linux Secret Service）
- 方案 B（备选）：cryptography Fernet 本地加密文件（跨平台一致，无系统密钥链时自动降级）
"""

import os
import json
import datetime
from typing import Optional

from sdk.plugin_base import ToolPlugin

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("openofficeagent")


class CredentialTool(ToolPlugin):
    """凭据安全存储工具"""

    def __init__(self):
        self.config: dict = {}
        self.dir_path: str = os.path.expanduser("~/.openofficeagent/credentials")
        self.backend: str = "auto"  # auto | keyring | file
        self._fernet = None
        self._keyring_available: Optional[bool] = None

    def get_name(self) -> str:
        return "credential_tool"

    def get_version(self) -> str:
        return "1.0.0"

    def get_description(self) -> str:
        return """
凭据安全存储工具（keyring + cryptography 开源组装）
- save: 保存凭据（参数: domain, username, password, extra 可选）
- get: 获取凭据（参数: domain）→ 仅返回 {username, has_password} 脱敏摘要，密码不入模型上下文
- list: 列出已保存的域名
- delete: 删除凭据（参数: domain）
- fill_form: 自动填充页面登录表单（参数: domain）
"""

    def configure(self, config: dict):
        super().configure(config)
        self.dir_path = os.path.expanduser(
            self.config.get("dir", "~/.openofficeagent/credentials")
        )
        os.makedirs(self.dir_path, exist_ok=True)
        self.backend = self.config.get("backend", "auto")

    # ---------- 后端 ----------

    def _use_keyring(self) -> bool:
        """判断是否可用 keyring"""
        if self.backend == "file":
            return False
        if self._keyring_available is not None:
            return self._keyring_available
        try:
            import keyring

            # 尝试实际访问（无 GUI/无密钥链服务时会抛异常）
            keyring.get_password("openofficeagent", "_probe")
            self._keyring_available = True
        except Exception:
            self._keyring_available = False
        return self._keyring_available

    def _get_fernet(self):
        """获取 Fernet 加密器（方案 B，密钥持久化到 key.key）"""
        from cryptography.fernet import Fernet

        if self._fernet is None:
            key_path = os.path.join(self.dir_path, "key.key")
            if os.path.exists(key_path):
                with open(key_path, "rb") as f:
                    key = f.read()
            else:
                key = Fernet.generate_key()
                with open(key_path, "wb") as f:
                    f.write(key)
                os.chmod(key_path, 0o600)
            self._fernet = Fernet(key)
        return self._fernet

    def _file_path(self, domain: str) -> str:
        safe = "".join(c if c.isalnum() or c in ".-_" else "_" for c in domain)
        return os.path.join(self.dir_path, f"{safe}.enc")

    def _encrypt_value(self, plaintext: str) -> str:
        return self._get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")

    def _decrypt_value(self, token: str) -> str:
        return self._get_fernet().decrypt(token.encode("ascii")).decode("utf-8")

    # ---------- 凭据操作 ----------

    def _save_keyring(self, domain, record: dict):
        import keyring

        keyring.set_password("openofficeagent", domain, json.dumps(record, ensure_ascii=False))

    def _get_keyring(self, domain: str) -> Optional[dict]:
        import keyring

        raw = keyring.get_password("openofficeagent", domain)
        if not raw:
            return None
        return json.loads(raw)

    def _delete_keyring(self, domain: str):
        import keyring

        try:
            keyring.delete_password("openofficeagent", domain)
        except Exception:
            pass

    def execute(self, page, **kwargs) -> dict:
        action = kwargs.get("action", "")
        domain = kwargs.get("domain", "")
        try:
            if action == "save":
                if not domain:
                    return {"success": False, "error": "缺少 domain 参数"}
                record = {
                    "username": kwargs.get("username", ""),
                    "password": kwargs.get("password", ""),
                    "extra": kwargs.get("extra") or {},
                    "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
                }
                if self._use_keyring():
                    self._save_keyring(domain, record)
                    backend = "keyring"
                else:
                    # 方案 B：加密字段，明文 username/extra 存 JSON
                    record["password"] = self._encrypt_value(record["password"])
                    with open(self._file_path(domain), "w", encoding="utf-8") as f:
                        json.dump(record, f, indent=2, ensure_ascii=False)
                    backend = "file(cryptography)"
                logger.info(f"凭据已保存: {domain}（后端: {backend}）")
                return {"success": True, "message": f"已保存 {domain} 的凭据（后端: {backend}）"}
            elif action == "get":
                record = self._get(domain)
                if record is None:
                    return {"success": False, "error": f"未找到 {domain} 的凭据"}
                # 🔴 G3 安全止血（2026-12-08）：绝不把完整 record 回传模型上下文。
                # 原实现 content=record 会把 password（以及可能含密钥的 extra）原样
                # 送进第三方 LLM。这里只回脱敏摘要；真正填表走 fill_form 本地直读，
                # 不经过模型可见的返回值。
                return {
                    "success": True,
                    "content": {
                        "username": str(record.get("username") or ""),
                        "has_password": bool(record.get("password")),
                    },
                    "domain": domain,
                    "redacted": True,
                }
            elif action == "list":
                return {"success": True, "content": self._list()}
            elif action == "delete":
                if self._use_keyring():
                    self._delete_keyring(domain)
                path = self._file_path(domain)
                if os.path.exists(path):
                    os.remove(path)
                return {"success": True, "message": f"已删除 {domain} 的凭据"}
            elif action == "fill_form":
                return self._fill_form(page, domain)
            return {"success": False, "error": f"未知操作: {action}"}
        except Exception as e:
            return {"success": False, "error": f"凭据操作失败: {e}"}

    def _get(self, domain: str) -> Optional[dict]:
        if self._use_keyring():
            record = self._get_keyring(domain)
            if record:
                return record
        path = self._file_path(domain)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                record = json.load(f)
            record["password"] = self._decrypt_value(record["password"])
            return record
        return None

    def _list(self) -> list:
        domains = []
        if self._use_keyring():
            try:
                import keyring

                for item in keyring.get_credential("openofficeagent", None) or []:
                    pass
            except Exception:
                pass
        for fname in os.listdir(self.dir_path):
            if fname.endswith(".enc"):
                domains.append(fname[:-4])
        return domains

    def _fill_form(self, page, domain: str) -> dict:
        """自动填充页面登录表单（用户名/密码输入框）"""
        record = self._get(domain)
        if record is None:
            return {"success": False, "error": f"未找到 {domain} 的凭据，请先 save"}
        username = record.get("username", "")
        password = record.get("password", "")

        # 尝试常见用户名/密码输入框选择器
        user_selectors = [
            "input[name='username']", "input[name='email']", "input[name='login']",
            "input[type='email']", "input[id*='user']", "input[id*='login']",
            "input[placeholder*='账号']", "input[placeholder*='邮箱']", "input[placeholder*='用户名']",
        ]
        pass_selectors = [
            "input[type='password']", "input[name='password']",
            "input[id*='pass']", "input[placeholder*='密码']",
        ]

        filled = 0
        # 🔴 2026-12-12：page.fill 改走 page_adapter.call，穿透 shadow DOM / iframe。
        try:
            from core.page_adapter import call as adapter_call
        except Exception:
            adapter_call = None
        for sel in user_selectors:
            try:
                if adapter_call is not None:
                    r = adapter_call(page, "fill", selector=sel, value=username)
                    ok = isinstance(r, dict) and r.get("success")
                else:
                    ok = page.fill(sel, username)
                if ok:
                    filled += 1
                    break
            except Exception:
                continue
        for sel in pass_selectors:
            try:
                if adapter_call is not None:
                    r = adapter_call(page, "fill", selector=sel, value=password)
                    ok = isinstance(r, dict) and r.get("success")
                else:
                    ok = page.fill(sel, password)
                if ok:
                    filled += 1
                    break
            except Exception:
                continue
        return {
            "success": filled > 0,
            "message": f"已为 {domain} 填充登录表单（{filled} 个输入框）" if filled else f"未找到 {domain} 的表单输入框",
        }

    def on_load(self):
        logger.info(f"凭据工具已加载（keyring + cryptography 开源组装，目录: {self.dir_path}）")

    def on_unload(self):
        logger.info("凭据工具已卸载")
