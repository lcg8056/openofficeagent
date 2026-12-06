# OOA 1.0.1 租户下载包 · 交付清单

> 本文件是发布动作的**操作清单与事实记录**，不替代任何门禁。所有"待办"项在完成前不得对外宣称已发布。

## 1. 版本与产物

| 项 | 值 |
|---|---|
| 版本 | 1.0.1（patch-only，从 1.0.0 递增） |
| 便携包 | `installer/Output/OpenOfficeAgent-Win64-1.0.1.zip` ✅ 499672063 字节（476.5MB）/ 5594 文件（2026-12-06 重新出包，本地模型不随包瘦身） |
| SHA256 | `5fb7a792d418d4f67915e7963419b2a3ca388534b51aaf5232fc74d7eba58f32` |
| 校验和 | `installer/Output/SHA256SUMS.txt`（只含 1.0.1 正式包，2GB 污染样本与 1.0.0 旧包不随发） |
| 签名文件 | `OpenOfficeAgent-Win64-1.0.1.zip.sig` ✅ 重新签名后 `updater._verify_signature` 验签通过 |
| exe 安装包 | 本机未装 Inno Setup 6，不产出；仅发便携 ZIP |
| tag | `v1.0.1` ✅ **已打**，指向发布提交 `497be742`（工作区已归集干净、门禁全绿） |

## 2. 签名密钥

| 项 | 值 |
|---|---|
| 算法 | Ed25519 |
| 公钥（随包） | `installer/update_public_key.pem` |
| 公钥 SHA256 | `1b6d7aaea053e881658bfb23b54067de9eee6f9ee285fdd44bf3fb50e48931f2` |
| 私钥（私域） | `private-state/signing/ooa-update-private.pem` |
| 私钥约束 | 根 git / 私域 git 均忽略；绝不入包、绝不上传；**请离线备份，丢失后已发版本无法验签升级** |
| 工具 | `installer/sign_release.py`（keygen / sign / verify） |

验签命令：
```bat
.venv\Scripts\python.exe installer\sign_release.py verify installer\Output\OpenOfficeAgent-Win64-1.0.1.zip
```

## 3. 本机已完成的门禁（2026-12-05）

| 检查 | 结果 |
|---|---|
| `version_guard check-public` | PASS（唯一 WARN：未打 tag v1.0.1，如实保留） |
| `verify_delivery_hygiene`（dist） | PASS |
| `verify_delivery_hygiene`（zip） | 构建完成后执行 |
| `verify_deployment` | 17 PASS / 0 FAIL |
| `verify_cloud_auth_hygiene_1205` | 15 PASS / 0 FAIL |
| `verify_ops_console` | 117 PASS / 0 FAIL |
| `verify_ops_prefix` | 12 PASS / 0 FAIL |
| `verify_tenant_portal_1205` | 16 PASS / 0 FAIL |
| `tools/smoke/regression.py` | 7/7 PASS |
| ZIP 内容核验 | 公钥✅ 签名工具✅ 私钥❌（正确）版本 1.0.1✅ Output 未混入✅ |

## 4. 待办（需外部动作，本清单不谎报完成）

1. **上传产物**：把 `OpenOfficeAgent-Win64-1.0.1.zip`、`.sig`、`SHA256SUMS.txt` 上传到 HTTPS 可下载地址（GitHub Releases 或对象存储）。地址必须 HTTPS，客户端只认 HTTPS。
2. **ops 后台登记版本**：`/ops/versions/new` 填：
   - 版本号 `1.0.1`
   - 通道 `stable`
   - 最低套餐 `free`
   - 下载地址：上一步的 HTTPS 直链（`.sig` 必须是同目录同名 + `.sig`）
   - SHA256：从 `SHA256SUMS.txt` 取
   - 大小：产物字节数
   - 更新说明：租户下载包 + 验签链
   - 勾选"发布"，二次确认填"确认"
3. **部署云端代码**：把 `private-cloud/portal/*` 与 `app.py` 变更发布到 `/www/wwwroot/ooa-cloud` 并重启 `ooa-cloud`；租户入口为 `/cloud/download`（经 nginx `/cloud/` 反代后对外 `/cloud/cloud/download`，需按实际 nginx 配置确认）。
4. **真实终端灰度验证**：用一台测试终端走完 心跳→灰度→下载→验签→确认→重启生效，当前未做真实远端验证。
5. ~~**打 tag**~~ ✅ **已完成（2026-12-06 20:1x）**：用户明确授权代为执行；工作区归集干净后打 `v1.0.1` 指向发布提交 `9b10c664`，`version_history/v1.0.1.json` status=`released`，发布门禁全绿。本机已完成：PyInstaller 主程序+setup_environment、便携 zip、重新签名验签、SHA256 校验和、zip/dist 双卫生校验、regression 7/7。

## 5. 不可放宽的边界

- 租户身份只从服务端账号派生；包内不写死 tenant_id。
- 下载必须 POST + CSRF + 审计；服务端不代理 700MB+ 文件。
- 升级默认必须 Ed25519 验签；无公钥/验签失败一律拒绝安装。
- 私钥不进包、不入库、不上传。
