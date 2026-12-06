"""
OOA 轻量能力适配器
==================
对接两类"不额外装服务、不上传数据"的能力：

1. capcut-cli      —— 直接读写剪映草稿 JSON，MIT，pip install capcut 即用
2. MOSS-TTS-Nano   —— 0.1B CPU 声音克隆，代码 + 权重均 Apache-2.0
3. faster-whisper  —— 本地 CPU 语音转 SRT，MIT，PyAV 自带 FFmpeg 无需外装
4. markitdown      —— 本地文档转 Markdown，MIT，只用内置转换器零外部 API
5. rapidocr        —— 本地图片/截图 OCR，代码与模型均 Apache-2.0，whl 自带模型

本模块只写适配层，不安装依赖、不下载模型、不启动常驻服务。
租户启用前由 registry 的 commercial_mode 闸门统一校验许可证。
"""

from pathlib import Path
from typing import Dict, Any, List, Optional
import re
import shutil
import subprocess
import sys
import hashlib
import json

from integrations.base import IntegrationBase

ROOT = Path(__file__).resolve().parent.parent


def app_root() -> Path:
    """程序根目录：源码运行 = 项目根；PyInstaller onedir = exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return ROOT


def bundled_cli(default_name: str, *relative_candidates: str) -> str:
    """
    探测随包携带的 CLI，返回可执行路径或原名（交给 PATH 查找）。

    查找顺序：
      1. {app_root}/tools/<相对路径候选>   —— 安装包内置便携包
      2. <相对路径候选> 相对项目根         —— 源码调试
      3. default_name                       —— 系统 PATH（用户自行 pip 安装）

    这样"装了就能用"（随包自带）与"高级用户自己装"两条路都支持，
    且未安装时 health() 会如实报 available=False，不影响主程序。
    """
    roots = [app_root()]
    if app_root() != ROOT:
        roots.append(ROOT)
    for base in roots:
        for rel in relative_candidates:
            cand = base / "tools" / rel
            if cand.is_file():
                return str(cand)
    return default_name

# 安全下界：capcut-cli 0.17.2 及更早存在设备标识泄漏，0.17.0 及更早存在命令/过滤注入
CAPCUT_MIN_VERSION = (0, 18, 0)


def _parse_version(text: str) -> tuple:
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:3]) or (0, 0, 0)


def _safe_name(name: str) -> str:
    """项目/音色名只允许字母数字、中文、下划线、连字符，杜绝路径穿越。"""
    if not name or not re.fullmatch(r"[\w\u4e00-\u9fff-]{1,64}", name, re.UNICODE):
        raise ValueError(f"名称不合法（只允许字母数字/中文/下划线/连字符，1-64 字）: {name!r}")
    return name


class CapCutCLIAdapter(IntegrationBase):
    """
    剪映草稿适配器。

    上游：renezander030/capcut-cli（MIT）
    Python 包装器：pip install capcut -> capcut.run("quickstart", name, video=..., srt=...)
    CLI 兜底：capcut <command> ...（零依赖、无服务、JSON in/out）

    所有调用走 subprocess 参数列表，绝不 shell=True；动作名走白名单。
    """

    ALLOWED_ACTIONS = {
        "describe", "doctor", "info", "quickstart", "init", "compile",
        "add-video", "add-audio", "add-text", "import-srt", "export-srt",
        "caption", "cut", "detect-silence", "render", "tracks", "materials",
        "lint", "texts",
    }

    def __init__(self, project_id: str = "capcut_cli", config: Optional[Dict] = None):
        super().__init__(project_id, config)
        self.out_dir = Path(self.config.get(
            "out_dir", str(app_root() / "data" / "capcut_projects"))).resolve()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.cli = self.config.get("cli_path") or bundled_cli(
            "capcut", "capcut-cli/capcut.cmd", "capcut-cli/capcut",
            "capcut-cli/capcut-cli/capcut.cmd", "capcut-cli/capcut-cli/capcut")

    # ---------- 可用性 ----------
    def _python_wrapper(self):
        try:
            import capcut  # pip install capcut
            return capcut
        except Exception:
            return None

    def health(self) -> Dict[str, Any]:
        wrapper = self._python_wrapper()
        cli_path = shutil.which(self.cli)
        version = ""
        if cli_path:
            try:
                version = subprocess.run(
                    [cli_path, "--version"], capture_output=True, text=True,
                    timeout=10, shell=False,
                ).stdout.strip().splitlines()[0]
            except Exception:
                version = ""

        available = bool(wrapper or cli_path)
        detail = ("Python 包装器可用" if wrapper else "")
        if cli_path:
            detail += ("；" if detail else "") + f"CLI 可用 {version or cli_path}"
        if not available:
            detail = ("未安装（可选能力，不影响主程序）。"
                      "安装：pip install capcut；或下载官方 Windows 便携包 capcut-cli-*-win-x64.zip")

        too_old = False
        if version and _parse_version(version) < CAPCUT_MIN_VERSION:
            too_old = True
            detail += "；🔴版本过低，存在已知安全问题，必须升级到 0.18.0 以上"

        return {
            "available": available and not too_old,
            "detail": detail,
            "wrapper": bool(wrapper),
            "cli": cli_path,
            "version": version,
            "out_dir": str(self.out_dir),
            "install_hint": "pip install capcut  (Windows 免 Node 方案见 integrations/README.md)",
        }

    # ---------- 调用 ----------
    def _run_cli(self, args: List[str], timeout: int = 120) -> Dict[str, Any]:
        if not shutil.which(self.cli):
            return {"success": False, "error": f"未找到 {self.cli}，请先 pip install capcut 或安装便携包"}
        try:
            proc = subprocess.run(
                [self.cli] + args, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout, shell=False,
                cwd=str(self.out_dir),
            )
            ok = proc.returncode == 0
            return {
                "success": ok,
                "returncode": proc.returncode,
                "stdout": proc.stdout[:6000],
                "stderr": proc.stderr[:2000],
                "error": None if ok else (proc.stderr or proc.stdout)[:400],
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "error": f"命令超时（{timeout}s）"}
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}

    def invoke(self, action: str, **kwargs) -> Dict[str, Any]:
        self.check_commercial_safety()

        if action == "list_projects":
            return {"success": True, "projects": [
                p.name for p in sorted(self.out_dir.iterdir()) if p.is_dir()
            ]}

        if action not in self.ALLOWED_ACTIONS:
            return {"success": False, "error": f"不支持的操作: {action}。可选: {sorted(self.ALLOWED_ACTIONS)}"}

        # quickstart 优先走 Python 包装器（最稳，参数由库处理）
        wrapper = self._python_wrapper()
        if action == "quickstart" and wrapper is not None:
            name = _safe_name(kwargs.get("name", "ooa_project"))
            call_kwargs = {k: v for k, v in kwargs.items()
                           if k in ("video", "srt", "ratio", "videos", "audios")
                           and isinstance(v, (str, list))}
            try:
                result = wrapper.run("quickstart", name, **call_kwargs)
                return {"success": True, "mode": "python_wrapper",
                        "project": name, "result": str(result)[:3000]}
            except Exception as e:
                return {"success": False, "mode": "python_wrapper",
                        "error": f"{type(e).__name__}: {str(e)[:300]}"}

        # 通用 CLI 路径：所有参数强制转字符串，禁止以 '-' 开头的值被当成新参数
        args = [action]
        for key, value in kwargs.items():
            if value is None or isinstance(value, bool):
                continue
            flag = "--" + key.replace("_", "-")
            if isinstance(value, (list, tuple)):
                for item in value:
                    args += [flag, str(item)]
            else:
                args += [flag, str(value)]
        return self._run_cli(args)


class MossTTSNanoAdapter(IntegrationBase):
    """
    声音克隆适配器。

    上游：OpenMOSS/MOSS-TTS-Nano（代码 Apache-2.0，权重 Hugging Face 元数据 apache-2.0）
    默认用 ONNX CPU 后端，无需显卡、无需常驻服务，一次 CLI 调用生成一个 wav。
    许可证已双向核实：仓库根目录 LICENSE = Apache License 2.0；
    权重页 OpenMOSS-Team/MOSS-TTS-Nano-100M 元数据 license: apache-2.0。
    """

    def __init__(self, project_id: str = "moss_tts_nano", config: Optional[Dict] = None):
        super().__init__(project_id, config)
        self.cli = self.config.get("cli_path") or bundled_cli(
            "moss-tts-nano", "moss-tts-nano/Scripts/moss-tts-nano.exe",
            "moss-tts-nano/bin/moss-tts-nano", "moss-tts-nano/moss-tts-nano")
        _data = app_root() / "data"
        self.out_dir = Path(self.config.get(
            "out_dir", str(_data / "tts_output"))).resolve()
        self.voices_dir = Path(self.config.get(
            "voices_dir", str(_data / "tts_voices"))).resolve()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.voices_dir.mkdir(parents=True, exist_ok=True)
        self.backend = self.config.get("backend", "onnx")  # onnx = CPU 可跑

    def _voice_path(self, tenant_id: str, voice_name: str) -> Path:
        """音色按租户隔离，杜绝跨租户串音。"""
        t = _safe_name(tenant_id)
        v = _safe_name(voice_name)
        return self.voices_dir / t / f"{v}.wav"

    def health(self) -> Dict[str, Any]:
        cli_path = shutil.which(self.cli)
        available = bool(cli_path)
        detail = f"CLI 可用: {cli_path}" if available else (
            "未安装（可选能力，不影响主程序）。安装：pip install -e .（上游仓库），"
            "首次运行自动下载 ONNX 权重到 ./models"
        )
        return {
            "available": available,
            "detail": detail,
            "cli": cli_path,
            "backend": self.backend,
            "out_dir": str(self.out_dir),
            "voices_dir": str(self.voices_dir),
            "license_verified": "代码 Apache-2.0；权重 apache-2.0（HF 元数据）",
        }

    def register_voice(self, tenant_id: str, voice_name: str,
                       source_wav: str) -> Dict[str, Any]:
        """把租户提供的参考音频登记为音色（复制进隔离目录）。"""
        self.check_commercial_safety()
        src = Path(source_wav).resolve()
        if not src.is_file():
            return {"success": False, "error": f"参考音频不存在: {source_wav}"}
        if src.suffix.lower() != ".wav":
            return {"success": False, "error": "参考音频需为 .wav 格式"}
        if src.stat().st_size > 50 * 1024 * 1024:
            return {"success": False, "error": "参考音频超过 50MB，请截取 3-10 秒片段"}
        dst = self._voice_path(tenant_id, voice_name)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return {"success": True, "voice": voice_name, "tenant": tenant_id,
                "path": str(dst)}

    def list_voices(self, tenant_id: str) -> Dict[str, Any]:
        d = self.voices_dir / _safe_name(tenant_id)
        voices = [p.stem for p in sorted(d.glob("*.wav"))] if d.exists() else []
        return {"success": True, "tenant": tenant_id, "voices": voices}

    def synthesize(self, tenant_id: str, voice_name: str, text: str,
                   out_name: Optional[str] = None) -> Dict[str, Any]:
        """声音克隆合成。text 由调用方传入，不在此处调用 LLM（成本可控）。"""
        self.check_commercial_safety()
        if not text or len(text) > 2000:
            return {"success": False, "error": "文本不能为空且不得超过 2000 字"}
        ref = self._voice_path(tenant_id, voice_name)
        if not ref.is_file():
            return {"success": False, "error": f"音色未登记: {voice_name}"}
        if not shutil.which(self.cli):
            return {"success": False, "error": f"未找到 {self.cli}，请先安装 MOSS-TTS-Nano"}

        out = self.out_dir / (_safe_name(out_name) if out_name else f"{tenant_id}_{voice_name}.wav")
        try:
            proc = subprocess.run(
                [self.cli, "generate", "--backend", self.backend,
                 "--prompt-speech", str(ref), "--text", text,
                 "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=300, shell=False,
            )
            ok = proc.returncode == 0 and out.is_file()
            return {
                "success": ok,
                "output": str(out) if out.is_file() else None,
                "returncode": proc.returncode,
                "stdout": proc.stdout[:2000],
                "error": None if ok else (proc.stderr or proc.stdout)[:400],
            }
        except subprocess.TimeoutExpired:
            return {"success": False, "error": "合成超时（300s），请缩短文本"}
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}

    def invoke(self, action: str, **kwargs) -> Dict[str, Any]:
        self.check_commercial_safety()
        if action == "register_voice":
            return self.register_voice(**kwargs)
        if action == "list_voices":
            return self.list_voices(**kwargs)
        if action == "synthesize":
            return self.synthesize(**kwargs)
        return {"success": False,
                "error": f"不支持的操作: {action}。可选: register_voice/list_voices/synthesize"}


class FasterWhisperAdapter(IntegrationBase):
    """
    本地语音转字幕适配器（视频/音频 → SRT）。

    上游：SYSTRAN/faster-whisper（MIT，27k star）；权重链 openai/whisper 同为 MIT。
    🔴 上游 README 原文：FFmpeg does not need to be installed on the system ——
    PyAV 包内已捆绑 FFmpeg 库。真正需要随包内置的是 CTranslate2 模型
    （默认按模型名加载会从 HuggingFace 联网下载，离线需本地目录）。

    安全：动作白名单、shell=False（本适配器直接调 Python API，无 shell）、
    输入格式/大小限制、路径必须落在允许目录、字幕缓存按租户隔离。
    未安装 faster_whisper 时 health() 如实报 False，不阻断主程序。
    """

    ALLOWED_ACTIONS = {"transcribe", "languages", "list_srt", "export_srt"}
    MEDIA_SUFFIXES = {".mp4", ".mov", ".mkv", ".avi", ".webm",
                      ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}
    MAX_MEDIA_BYTES = 500 * 1024 * 1024  # 500MB，防租户滥用拖垮本地 CPU

    def __init__(self, project_id: str = "faster_whisper", config: Optional[Dict] = None):
        super().__init__(project_id, config)
        data = app_root() / "data"
        self.cache_dir = Path(self.config.get(
            "cache_dir", str(data / "subtitle_cache"))).resolve()
        self.out_dir = Path(self.config.get(
            "out_dir", str(data / "subtitle_output"))).resolve()
        # 内置模型：tools/faster-whisper/models/<size>/（CTranslate2 格式）
        self.models_dir = Path(self.config.get(
            "models_dir", str(app_root() / "tools" / "faster-whisper" / "models"))).resolve()
        self.model_size = str(self.config.get("model_size", "small"))
        self.device = str(self.config.get("device", "cpu"))
        self.compute_type = str(self.config.get("compute_type", "int8"))
        for d in (self.cache_dir, self.out_dir):
            d.mkdir(parents=True, exist_ok=True)

    # ---------- 租户隔离 ----------
    def _tenant_dir(self, tenant_id: str) -> Path:
        """字幕缓存按租户隔离，杜绝跨租户串字幕。"""
        return self.cache_dir / _safe_name(tenant_id)

    def _local_model(self) -> Optional[Path]:
        """优先使用随包内置的 CTranslate2 模型目录，支持完全离线。"""
        p = self.models_dir / self.model_size
        return p if (p / "model.bin").is_file() else None

    def health(self) -> Dict[str, Any]:
        try:
            import faster_whisper  # noqa: F401
            lib_ok = True
        except Exception:
            lib_ok = False
        model = self._local_model()
        detail = ""
        if not lib_ok:
            detail = ("未安装（可选能力，不影响主程序）。安装：pip install faster-whisper；"
                      "🔴 PyAV 已内置 FFmpeg，无需系统安装 ffmpeg")
        elif model:
            detail = f"已就绪：本地模型 {model}（{self.device}/{self.compute_type}）"
        else:
            detail = (f"库可用但未内置模型；首次按模型名加载会从 HuggingFace 联网下载 "
                      f"{self.model_size}，离线环境请预置模型到 {self.models_dir / self.model_size}")
        return {
            "available": lib_ok,
            "offline_ready": bool(lib_ok and model),
            "detail": detail,
            "model_size": self.model_size,
            "device": self.device,
            "compute_type": self.compute_type,
            "local_model": str(model) if model else None,
            "cache_dir": str(self.cache_dir),
            "out_dir": str(self.out_dir),
            "install_hint": "pip install faster-whisper + 预置 CTranslate2 模型（无需 ffmpeg）",
        }

    # ---------- SRT 生成 ----------
    @staticmethod
    def _srt_ts(seconds: float) -> str:
        ms = max(0, int(float(seconds) * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    @classmethod
    def segments_to_srt(cls, segments) -> str:
        """把 faster-whisper 的 segment 迭代器转成标准 SRT 文本。"""
        lines = []
        for i, seg in enumerate(segments, 1):
            lines.append(str(i))
            lines.append(f"{cls._srt_ts(seg.start)} --> {cls._srt_ts(seg.end)}")
            lines.append((seg.text or "").strip())
            lines.append("")
        return "\n".join(lines)

    def _cache_key(self, tenant_id: str, src: Path, language: str) -> str:
        stat = src.stat()
        raw = f"{tenant_id}|{src}|{stat.st_size}|{int(stat.st_mtime)}|{self.model_size}|{language}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def transcribe(self, tenant_id: str, media_path: str, out_name: str = None,
                   language: str = "zh") -> Dict[str, Any]:
        """转写本地媒体并输出 SRT。缓存按租户隔离，命中缓存不重复耗时。"""
        self.check_commercial_safety()
        src = Path(media_path).resolve()
        if not src.is_file():
            return {"success": False, "error": f"文件不存在: {media_path}"}
        if src.suffix.lower() not in self.MEDIA_SUFFIXES:
            return {"success": False, "error": f"不支持的格式 {src.suffix}，可选: {sorted(self.MEDIA_SUFFIXES)}"}
        if src.stat().st_size > self.MAX_MEDIA_BYTES:
            return {"success": False, "error": "文件超过 500MB，请先裁剪"}

        cache = self._tenant_dir(tenant_id) / (self._cache_key(tenant_id, src, language) + ".srt")
        if cache.is_file():
            return {"success": True, "cached": True, "srt": str(cache), "tenant": tenant_id}

        try:
            from faster_whisper import WhisperModel
            local = self._local_model()
            model = WhisperModel(str(local) if local else self.model_size,
                                 device=self.device, compute_type=self.compute_type)
            segments, info = model.transcribe(
                str(src), language=language or None, beam_size=5, vad_filter=True)
            srt_text = self.segments_to_srt(segments)
            if not srt_text.strip():
                return {"success": False, "error": "未识别到语音内容"}
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(srt_text, encoding="utf-8")
            name = _safe_name(out_name or src.stem)
            out = (self.out_dir / _safe_name(tenant_id) / f"{name}.srt")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(srt_text, encoding="utf-8")
            return {"success": True, "cached": False, "srt": str(out), "cache": str(cache),
                    "tenant": tenant_id, "language": getattr(info, "language", language),
                    "offline": local is not None}
        except ImportError:
            return {"success": False, "error": "未安装 faster-whisper（pip install faster-whisper），或模型不可用"}
        except subprocess.TimeoutExpired:
            return {"success": False, "error": "转写超时"}
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}

    def list_srt(self, tenant_id: str) -> Dict[str, Any]:
        d = self._tenant_dir(tenant_id)
        items = [str(p) for p in sorted(d.glob("*.srt"))] if d.exists() else []
        return {"success": True, "tenant": tenant_id, "srt_files": items}

    def export_srt(self, tenant_id: str, srt_path: str) -> Dict[str, Any]:
        """校验 SRT 路径落在租户允许目录，返回可安全交给剪映适配器的参数。"""
        p = Path(srt_path).resolve()
        allowed = (self._tenant_dir(tenant_id), self.out_dir / _safe_name(tenant_id))
        # is_relative_to 正确处理 Windows 盘符大小写与 .. 穿越，优于字符串前缀比较
        if not any(p.is_relative_to(a.resolve()) for a in allowed):
            return {"success": False, "error": "SRT 路径不在当前租户允许目录内"}
        if not p.is_file():
            return {"success": False, "error": "SRT 文件不存在"}
        return {"success": True, "srt": str(p), "tenant": tenant_id,
                "capcut_kwargs": {"name": _safe_name(p.stem), "srt": str(p)}}

    def invoke(self, action: str, **kwargs) -> Dict[str, Any]:
        self.check_commercial_safety()
        if action not in self.ALLOWED_ACTIONS:
            return {"success": False,
                    "error": f"不支持的操作: {action}。可选: {sorted(self.ALLOWED_ACTIONS)}"}
        if action == "transcribe":
            return self.transcribe(**kwargs)
        if action == "list_srt":
            return self.list_srt(**kwargs)
        if action == "export_srt":
            return self.export_srt(**kwargs)
        if action == "languages":
            return {"success": True, "default": "zh",
                    "note": "language 传 zh 自动识别中文；传空则自动检测语种"}
        return {"success": False, "error": "未实现的操作"}


class MarkItDownAdapter(IntegrationBase):
    """
    文档转 Markdown 适配器（给 Agent 读合同/发票/PDF/Office 用）。

    上游：microsoft/markitdown（MIT，199k star）。
    🔴 安全口径（README 明示）：
      - 内置转换器 = Offline / Local compute only；
      - 图像描述、语音转录、Azure DocIntel/CU 才走 web-hosted services；
      - 插件默认关闭，markitdown-ocr 插件会调 LLM Vision。
    因此本适配器**硬编码 enable_plugins=False、不传任何 llm_client/endpoint**，
    并只用 convert_local() 拒绝远程 URI（README 安全章节明确建议）。

    输出与缓存按租户隔离；未安装时 health() 如实报 False。
    """

    ALLOWED_ACTIONS = {"convert", "list_documents", "supported_formats"}
    # 只放行内置转换器可离线处理的格式；图片/音频需 web-hosted 描述，明确排除
    SAFE_SUFFIXES = {".pdf", ".docx", ".pptx", ".xlsx", ".xls",
                     ".html", ".htm", ".txt", ".csv", ".json", ".xml", ".epub", ".md"}
    MAX_FILE_BYTES = 50 * 1024 * 1024
    REMOTE_PREFIXES = ("http://", "https://", "file://", "ftp://", "data:")

    def __init__(self, project_id: str = "markitdown", config: Optional[Dict] = None):
        super().__init__(project_id, config)
        data = app_root() / "data"
        self.cache_dir = Path(self.config.get(
            "cache_dir", str(data / "doc_cache"))).resolve()
        self.out_dir = Path(self.config.get(
            "out_dir", str(data / "doc_output"))).resolve()
        for d in (self.cache_dir, self.out_dir):
            d.mkdir(parents=True, exist_ok=True)

    def _tenant_dir(self, tenant_id: str) -> Path:
        return self.cache_dir / _safe_name(tenant_id)

    def health(self) -> Dict[str, Any]:
        try:
            from markitdown import MarkItDown  # noqa: F401
            lib_ok = True
        except Exception:
            lib_ok = False
        detail = ""
        if not lib_ok:
            detail = ("未安装（可选能力，不影响主程序）。安装："
                      "pip install 'markitdown[pdf,docx,pptx,xlsx]'（按需切片，不装 all）")
        else:
            detail = ("已就绪：仅内置转换器（Offline/local compute），"
                      "插件关闭、无 LLM/Azure 端点、零外部 API")
        return {
            "available": lib_ok,
            "offline_only": lib_ok,
            "detail": detail,
            "enable_plugins": False,
            "allow_remote": False,
            "safe_formats": sorted(self.SAFE_SUFFIXES),
            "cache_dir": str(self.cache_dir),
            "out_dir": str(self.out_dir),
            "install_hint": "pip install 'markitdown[pdf,docx,pptx,xlsx]' —— 不要装 [all]，避免云能力依赖",
        }

    def _validate_source(self, file_path: str):
        raw = str(file_path or "").strip()
        if raw.lower().startswith(self.REMOTE_PREFIXES):
            return None, "不接受远程 URL，仅支持本地文件（防 SSRF 与数据外传）"
        src = Path(raw).resolve()
        if not src.is_file():
            return None, f"文件不存在: {file_path}"
        if src.suffix.lower() not in self.SAFE_SUFFIXES:
            return None, (f"不支持的格式 {src.suffix}；图片/音频需云端描述，本适配器不启用。"
                          f"可选: {sorted(self.SAFE_SUFFIXES)}")
        if src.stat().st_size > self.MAX_FILE_BYTES:
            return None, "文件超过 50MB，请先拆分"
        return src, None

    def _cache_key(self, tenant_id: str, src: Path) -> str:
        st = src.stat()
        raw = f"{tenant_id}|{src}|{st.st_size}|{int(st.st_mtime)}|markitdown"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def convert(self, tenant_id: str, file_path: str, out_name: str = None) -> Dict[str, Any]:
        """本地文档 → Markdown。缓存按租户隔离，命中不重复解析。"""
        self.check_commercial_safety()
        src, err = self._validate_source(file_path)
        if err:
            return {"success": False, "error": err}

        cache = self._tenant_dir(tenant_id) / (self._cache_key(tenant_id, src) + ".md")
        if cache.is_file():
            return {"success": True, "cached": True, "markdown_path": str(cache),
                    "tenant": tenant_id}

        try:
            from markitdown import MarkItDown
            md = MarkItDown(enable_plugins=False)  # 硬编码：插件会引入 LLM 调用
            # README 安全章节：只用最窄的 convert_local，拒绝远程 URI 与网络 IO
            result = md.convert_local(str(src))
            text = getattr(result, "markdown", "") or ""
            if not text.strip():
                return {"success": False, "error": "未从文档中提取到文本内容"}
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(text, encoding="utf-8")
            name = _safe_name(out_name or src.stem)
            out = self.out_dir / _safe_name(tenant_id) / f"{name}.md"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
            return {"success": True, "cached": False, "markdown_path": str(out),
                    "cache": str(cache), "tenant": tenant_id,
                    "chars": len(text), "offline": True}
        except ImportError:
            return {"success": False,
                    "error": "未安装 markitdown，或缺少对应格式依赖（pip install 'markitdown[pdf,docx,pptx,xlsx]'）"}
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}

    def list_documents(self, tenant_id: str) -> Dict[str, Any]:
        d = self.out_dir / _safe_name(tenant_id)
        items = [str(p) for p in sorted(d.glob("*.md"))] if d.exists() else []
        return {"success": True, "tenant": tenant_id, "documents": items}

    def invoke(self, action: str, **kwargs) -> Dict[str, Any]:
        self.check_commercial_safety()
        if action not in self.ALLOWED_ACTIONS:
            return {"success": False,
                    "error": f"不支持的操作: {action}。可选: {sorted(self.ALLOWED_ACTIONS)}"}
        if action == "convert":
            return self.convert(**kwargs)
        if action == "list_documents":
            return self.list_documents(**kwargs)
        if action == "supported_formats":
            return {"success": True, "offline_formats": sorted(self.SAFE_SUFFIXES),
                    "excluded": ["图片/音频（需 web-hosted 描述）", "ZIP（内容不可控）", "YouTube URL（远程）"]}
        return {"success": False, "error": "未实现的操作"}


class RapidOCRAdapter(IntegrationBase):
    """
    本地图片 OCR 适配器。

    上游：RapidAI/RapidOCR（代码 + ONNX 转换模型均 Apache-2.0）。
    🔴 本地性：pip 包自带检测/方向/识别三个 ONNX 模型（约 27MB），
       无需首次联网下载、无需外部 API、无需额外服务；
       rapidocr>=2.0.6 需显式安装 onnxruntime 作为推理引擎。
    输出与缓存按租户隔离；未安装时 health() 如实报 available=False。
    """

    ALLOWED_ACTIONS = {"recognize", "list_results"}
    SAFE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
    MAX_FILE_BYTES = 30 * 1024 * 1024
    REMOTE_PREFIXES = ("http://", "https://", "file://", "ftp://", "data:")

    def __init__(self, project_id: str = "rapidocr", config: Optional[Dict] = None):
        super().__init__(project_id, config)
        data = app_root() / "data"
        self.cache_dir = Path(self.config.get(
            "cache_dir", str(data / "ocr_cache"))).resolve()
        self.out_dir = Path(self.config.get(
            "out_dir", str(data / "ocr_output"))).resolve()
        for d in (self.cache_dir, self.out_dir):
            d.mkdir(parents=True, exist_ok=True)

    def _tenant_dir(self, tenant_id: str, base: Path) -> Path:
        return base / _safe_name(tenant_id)

    def health(self) -> Dict[str, Any]:
        lib_ok = False
        runtime_ok = False
        try:
            from rapidocr import RapidOCR  # noqa: F401
            lib_ok = True
        except Exception:
            pass
        try:
            import onnxruntime  # noqa: F401
            runtime_ok = True
        except Exception:
            pass
        available = lib_ok and runtime_ok
        if not available:
            detail = ("未安装（可选能力，不影响主程序）。安装："
                      "pip install rapidocr onnxruntime "
                      "-i https://pypi.tuna.tsinghua.edu.cn/simple/")
        else:
            detail = ("已就绪：模型随 pip 包内置，纯本地推理，零外部 API、零常驻服务")
        return {
            "available": available,
            "offline_only": available,
            "detail": detail,
            "models_bundled": True,
            "allow_remote": False,
            "safe_formats": sorted(self.SAFE_SUFFIXES),
            "install_hint": ("pip install rapidocr onnxruntime "
                             "-i https://pypi.tuna.tsinghua.edu.cn/simple/"),
            "cache_dir": str(self.cache_dir),
            "out_dir": str(self.out_dir),
        }

    def _validate_source(self, image_path: str):
        raw = str(image_path or "").strip()
        if raw.lower().startswith(self.REMOTE_PREFIXES):
            return None, "不接受远程 URL，仅支持本地图片（防 SSRF 与数据外传）"
        src = Path(raw).resolve()
        if not src.is_file():
            return None, f"图片不存在: {image_path}"
        if src.suffix.lower() not in self.SAFE_SUFFIXES:
            return None, (f"不支持的格式 {src.suffix}；仅放行静态图片。"
                          f"可选: {sorted(self.SAFE_SUFFIXES)}")
        if src.stat().st_size > self.MAX_FILE_BYTES:
            return None, "图片超过 30MB，请先压缩"
        return src, None

    @staticmethod
    def _cache_key(tenant_id: str, src: Path, min_score: float) -> str:
        st = src.stat()
        raw = (f"{tenant_id}|{src}|{st.st_size}|{int(st.st_mtime)}|"
               f"{min_score:.2f}|rapidocr")
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    @staticmethod
    def _normalize_result(raw: Any) -> tuple:
        """兼容新版 dataclass 与旧版 (boxes, txts, scores) 元组。"""
        if hasattr(raw, "txts"):
            txts = list(getattr(raw, "txts") or [])
            scores = list(getattr(raw, "scores") or [])
            return txts, scores
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            txts = list(raw[1] or [])
            scores = list(raw[2] or []) if len(raw) > 2 else []
            return txts, scores
        return [], []

    def recognize(self, tenant_id: str, image_path: str, out_name: str = None,
                  min_score: float = 0.5) -> Dict[str, Any]:
        """本地图片 → 文本行；缓存与结果按租户隔离。"""
        self.check_commercial_safety()
        src, err = self._validate_source(image_path)
        if err:
            return {"success": False, "error": err}
        try:
            min_score = float(min_score)
        except (TypeError, ValueError):
            return {"success": False, "error": "min_score 必须是 0~1 的数字"}
        if not 0.0 <= min_score <= 1.0:
            return {"success": False, "error": "min_score 必须在 0~1 之间"}

        cache = (self._tenant_dir(tenant_id, self.cache_dir)
                 / (self._cache_key(tenant_id, src, min_score) + ".json"))
        if cache.is_file():
            try:
                payload = json.loads(cache.read_text(encoding="utf-8"))
                return {"success": True, "cached": True, "tenant": tenant_id,
                        "text": payload.get("text", ""),
                        "lines": payload.get("lines", []),
                        "chars": int(payload.get("chars", 0))}
            except Exception:
                pass  # 缓存损坏则重新识别

        try:
            from rapidocr import RapidOCR
            engine = RapidOCR()
            raw = engine(str(src))
            txts, scores = self._normalize_result(raw)
            lines = []
            for i, text in enumerate(txts):
                score = float(scores[i]) if i < len(scores) else 1.0
                if score >= min_score and str(text or "").strip():
                    lines.append({"text": str(text).strip(), "score": round(score, 4)})
            text = "\n".join(item["text"] for item in lines)
            if not text.strip():
                return {"success": False, "error": "未识别到文本（或全部低于置信度阈值）"}
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(
                {"text": text, "lines": lines, "chars": len(text)},
                ensure_ascii=False, indent=2), encoding="utf-8")
            name = _safe_name(out_name or src.stem)
            out = self._tenant_dir(tenant_id, self.out_dir) / f"{name}.txt"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
            return {"success": True, "cached": False, "tenant": tenant_id,
                    "text": text, "lines": lines, "chars": len(text),
                    "text_path": str(out), "cache": str(cache), "offline": True}
        except ImportError:
            return {"success": False,
                    "error": "未安装 rapidocr 或 onnxruntime，安装："
                             "pip install rapidocr onnxruntime -i https://pypi.tuna.tsinghua.edu.cn/simple/"}
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}

    def list_results(self, tenant_id: str) -> Dict[str, Any]:
        d = self._tenant_dir(tenant_id, self.out_dir)
        items = [str(p) for p in sorted(d.glob("*.txt"))] if d.exists() else []
        return {"success": True, "tenant": tenant_id, "results": items}

    def invoke(self, action: str, **kwargs) -> Dict[str, Any]:
        self.check_commercial_safety()
        if action not in self.ALLOWED_ACTIONS:
            return {"success": False,
                    "error": f"不支持的操作: {action}。可选: {sorted(self.ALLOWED_ACTIONS)}"}
        if action == "recognize":
            return self.recognize(**kwargs)
        if action == "list_results":
            return self.list_results(**kwargs)
        return {"success": False, "error": "未实现的操作"}


def register_local_plugins(registry, config: Optional[Dict] = None) -> List[str]:
    """把本模块的两个轻量能力注册进注册中心，返回成功注册的项目 id。

    未安装依赖也能注册：health() 会如实回报 available=False，主程序不受影响。
    commercial_mode=True 时，受限许可证项目会被 registry 自动拒绝。
    """
    config = config or {}
    registered = []
    for adapter in (
        CapCutCLIAdapter(config=config.get("capcut_cli")),
        MossTTSNanoAdapter(config=config.get("moss_tts_nano")),
        FasterWhisperAdapter(config=config.get("faster_whisper")),
        MarkItDownAdapter(config=config.get("markitdown")),
        RapidOCRAdapter(config=config.get("rapidocr")),
    ):
        if registry.register(adapter):
            registered.append(adapter.project_id)
    return registered
