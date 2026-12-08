# 环境与路径约定

> 这是原作者的环境示例。**给别的 agent / 别的机器用时，先按本节把自己的环境填进去**——连接信息、库路径、工具是否可用都要核实，不要照抄命令。

## 连接服务器

示例（Tailscale MagicDNS，跨网段可用）：

```bash
ssh -i ~/.ssh/id_ed25519 <user>@<host>.tailXXXX.ts.net
```

- 走 VPN/MagicDNS（解析到 `100.x`）时，即使不在同一网段也能连；局域网别名只在同网段有效。
- `ssh` 别名、主机地址、私钥路径按自己的环境填写；不要写死别人的 hostname。
- 需要 root 的操作走 `sudo`；密码/口令**不要写进任何文件**。

## 服务器目录

| 用途 | 示例路径 |
|---|---|
| 音乐库根 | `/mnt/vol5/Music Server/` |
| 子库 | `16Bit/`、`24Bit/`、`SACD - DSF/`、`2026/` … |
| 暂存区（Roon **不**监控） | `/mnt/vol5/_Inbox/` |
| 备份约定 | `/mnt/vol5/_Inbox/_<批次名>_backup/` |

新专辑流程：先放 `_Inbox` → 规范化 → 再复制到 `Music Server/<子库>/` → Roon 扫描。

## 服务器可用工具

- `python3` + `mutagen` + `opencc`（简繁转换：`from opencc import OpenCC; OpenCC("s2t")`）
- `ffmpeg` / `ffprobe`（缩放、时长、流信息）
- `sacd_extract`（`sacd_extract -2 -s -i in.iso -o outdir`，`iso2dsd_gui.jar` 只是 GUI 壳）
- **可能没有 Pillow** → 图片尺寸用 `scripts/img_size.py`（JPEG SOF 头解析）

## 工作方式

- 脚本写在本地工作目录（如 `<workspace>/`），`scp` 到服务器 `/tmp/` 再执行；
  长任务用 `nohup ... &` + 轮询日志，避免 SSH 超时。
- 含中文/方括号的路径不要在 SSH 命令行里 `cd`，一律把路径写进 Python 脚本在服务器端执行。
- 文件属主可能是其他 uid，覆盖用 `shutil.copyfile`，不要 `copy2`。

## Roon（1.8 Legacy 为例）

| 项 | 位置 |
|---|---|
| 服务 | `systemctl status roonserver`（systemd） |
| 数据根 | `/root/.RoonServer/`（需 sudo） |
| 日志 | `/root/.RoonServer/Logs/RoonServer_log.txt` |
| 图片库 | `/root/.RoonServer/Database/Core/<coreid>/images_1/` |
| macOS 客户端 | `~/Library/Roon/`，缓存 `Cache/brooimages_1`，日志 `Logs/Roon_log.txt` |

要点：
- Roon **只读**文件标签，从不写回；入库后需在专辑页 **Edit → Metadata Preference → Prefer File**。
- 判断是否已重读：日志里搜 `dirty tracks` / `dirty album`。
- 客户端显示旧封面时，先确认 Core 图片库已是新图（比对 MD5），再清**客户端**缓存（改名 `brooimages_1.bak-YYYYMMDD` 后建空目录，**不要删除**）。
- 客户端「找不到 Core」：Roon 靠局域网广播（SOOD，UDP 9003）发现 Core，三层隧道（Tailscale/VPN）不转发广播。
  快速判据：`arp -an` 看对方是否 `incomplete`，以及两端公网 IP / 网关 MAC 是否一致。

## 全库扫描注意

- 递归 `glob` 上万文件很慢（十几分钟级），先测速再决定，放后台跑并轮询日志。
- 遍历标签时：FLAC 单值字段返回 `str`，必须 `[v] if isinstance(v, str) else list(v)`。
- 扫描结果落盘成 JSON（`/tmp/names.json`），后续分析复用，避免重复打开文件。
