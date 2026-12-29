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

## Roon 运行状态排查（「是不是有个终端在用」）

用户问这句时有两个含义，**两个都要答**：① Roon 的播放端（zone / endpoint）现在在不在播；② 服务器上有没有终端进程 / SSH 会话在操作 Roon。三处证据都要看，少看一处就会误判。

**1. 播放状态看日志（不需要任何授权，最快）**

```bash
sudo grep -iE "\[zone |Loaded Queue|playing" /root/.RoonServer/Logs/RoonServer_log.txt | tail -20
sudo grep -ic playing /root/.RoonServer/Logs/RoonServer_log.txt   # 0 = 自本次启动以来没播放过
```

- 启动后每个 zone 会打 `[zone X] Loaded Queue=N Tracks` 与 `[Inactive] [STOPPED @ 0:00]`，这就是空闲态。
- `Loaded Queue=N` 的 N 同时是队列残留量的直接读数（队列没清干净会看到几千首）。
- zone 名与输出设备也在日志里：`created zone <name>` / `created endpoint for raat device`。

**2. 看谁连着 Roon 的扩展口**

```bash
ss -tnp | grep -E "9330|9200"     # 9330 = 扩展 API (MOO/1)，9200 = RAATServer
```

Roon 扩展 API 是 `ws://127.0.0.1:9330/api`，协议 MOO/1（`MOO/1 REQUEST <service>/<name>` + `Request-Id` 头，JSON body 带 `Content-Length`）。

- `com.roonlabs.registry:1/info` **不需要授权**，能拿到 `core_id` / `display_name` / 版本。
- `com.roonlabs.transport:1/zones` **需要已授权扩展的 token**，没 token 直接返回 `COMPLETE Unauthorized`；token 存在 `/root/.RoonServer/Database/Registry/Core/authorizedextensions_v1`（加密，不能手抄）。用 `scripts/roon_probe.py` 探，拿到多少算多少——**不要为了查状态去新注册一个扩展**，那会在客户端弹授权请求。
- `http://127.0.0.1:9330/` 的普通 GET 返回 404 是正常的，它不是 REST 服务。

**3. 看有没有人登录 / 跑脚本**

```bash
who -u; sudo ss -tnp state established '( sport = :22 )'
ps -eo pid,user,etime,cmd --sort=start_time | grep -iE "roon|moo" | grep -v grep
```

**卡死的扩展脚本**：第三方 helper（如 `/tmp/roon_clear_queue.py`，WorkBuddy 一类）挂几天是常态。

- 判据：进程 `STAT=Ssl`、`WCHAN=ep_poll`，`ls -l /proc/<pid>/fd` 只有 eventpoll + socketpair（**没有** TCP 连接），token 文件（`~/.roon_workbuddy_token`）也不存在 → 它根本没在跟 Roon 说话，只是空转。
- 根因：这类脚本的 `wait_response()` 常写成 `while not any(...): await asyncio.sleep(...)`，超时参数形同虚设，断线后永远等下去。
- 处理：按 PID `kill`（`pkill -f` 会误杀自己的 bash 包装）。别把「进程还在」当成「它在起作用」——要核它的目标结果（队列条数、播放状态）到底变没变。

**账号态**：日志里反复出现 `failed to refresh account info: Result[Status=Unauthorized]` / `EnsureAuthReady failed: Unauthorized` = Roon 账号 token 过期，要在客户端 Settings → Account 重新登录（影响 Tidal/Qobuz/ARC，不影响本地库播放）。

## 全库扫描注意

- 递归 `glob` 上万文件很慢（十几分钟级），先测速再决定，放后台跑并轮询日志。
- 遍历标签时：FLAC 单值字段返回 `str`，必须 `[v] if isinstance(v, str) else list(v)`。
- 扫描结果落盘成 JSON（`/tmp/names.json`），后续分析复用，避免重复打开文件。
