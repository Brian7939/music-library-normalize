# music-library-normalize

一个给 AI Agent 用的 **Skill**：把音乐专辑的标签、封面、目录/文件名规范化到统一标准，让 Roon 正确归集艺人、专辑、作曲家，并且**可回滚**。

适用于 FLAC / DSF / DFF（也支持 AIFF 走 ID3），本地磁盘或通过 SSH 操作的服务器。

## 能做什么

- 标签：artist / albumartist / composer / album / year / track / genre / label / catalognumber，繁简按发行地规则，再版年 vs 合集年规则
- 古典多乐章：写 `WORK` / `PART` 让 Roon 折叠成作品，而不是平铺 100 多轨
- 多碟合并：把拆散的套装合成一张专辑（Disc n/ 结构 + TPOS）
- 封面：从 iTunes / Deezer / Discogs / QQ 音乐找高分辨率原生封面，剥 EXIF、缩放裁切、内嵌 + 目录 cover.jpg
- 目录/文件名：`NN - 曲名.ext`，多碟 `CDn/`
- **痕迹先行**：写回前记录字段级 old/new 到 `_traces.json`，附 `rollback.py`，**不复制 GB 级音频做备份**
- 写完必验证：`verify` 比对期望值 + `ffprobe` 抽检

## 安装

### 方式一：给 WorkBuddy Agent 安装

把本仓库放到 WorkBuddy 的用户级 skills 目录：

```bash
git clone https://github.com/<YOUR_USERNAME>/music-library-normalize.git \
  ~/.workbuddy/skills/music-library-normalize
```

重启 WorkBuddy 或让它重新扫描 skills 后即可用。触发词包括：`规范化一张专辑`、`整理/修正标签`、`换封面`、`统一繁简`、`修作曲家字段`、`曲目平铺没分组`、`合并多碟/套装` 等。

### 方式二：给 Claude Code 安装

```bash
git clone https://github.com/<YOUR_USERNAME>/music-library-normalize.git \
  ~/.claude/skills/music-library-normalize
```

### 方式三：给 opencode 安装

```bash
git clone https://github.com/<YOUR_USERNAME>/music-library-normalize.git \
  ~/.config/opencode/skills/music-library-normalize
```

> 也可以直接把 `SKILL.md` 和 `scripts/`、`references/` 拷到任意 agent 约定的 skills 目录。

## 依赖

| 依赖 | 用途 | 必需 |
|---|---|---|
| Python 3.8+ | 跑脚本 | 是 |
| `mutagen` | 读写 FLAC / DSF / DFF / AIFF 标签 | 是 |
| `ffmpeg` / `ffprobe` | 图片缩放裁切、时长/流校验 | 是 |
| `opencc-python-reimplemented` 或 `opencc` | 繁简转换（仅需要时） | 否 |
| `Pillow` | 有则更快；没有也能用 `scripts/img_size.py` 探测尺寸 | 否 |
| `discogs_token` | Discogs API 查询（放 `~/.discogs_token`，chmod 600） | 否 |

安装依赖：

```bash
pip3 install mutagen
# 需要繁简转换时
pip3 install opencc-python-reimplemented
```

## 文件结构

```
music-library-normalize/
├── SKILL.md                          # 主指令（agent 读这个）
├── references/
│   ├── tag-schema.md                 # 字段判定树：年份/繁简/群星/作曲家等
│   ├── metadata-sources.md           # MusicBrainz/Discogs/iTunes/Deezer/QQ 的 API 用法
│   └── server-env.md                 # 环境示例（换机器时按自己环境改）
└── scripts/
    ├── probe_album.py                # 只读侦察：标签共识、逐轨表、封面、时长
    ├── normalize_template.py         # 写回骨架：dryrun/apply/verify/restore
    ├── multipart_plan.py             # 古典多乐章 WORK/PART 分组
    └── img_size.py                   # 无 Pillow 环境探测 JPEG/PNG 尺寸
```

## 工作流（摘要）

1. **侦察**：`python3 scripts/probe_album.py "<专辑目录>"` —— 只读，先看再决定
2. **定基准**：封底原文 > 原始文件名 > 在线源（MusicBrainz / Discogs）
3. **dry-run**：`python3 scripts/normalize_template.py dryrun --config batch.json` —— 列出「当前 → 建议」，给人确认
4. **写回**：确认后 `apply`，记录 `_traces.json` + `_manifest.txt` + `rollback.py`（不复制音频）
5. **验证**：`verify` 应 0 异常，`ffprobe` 抽检时长/流未变
6. **Roon 收尾**：Roon 只读标签不写回，需在专辑页设 **Edit → Metadata Preference → Prefer File**

完整规则和几十条踩坑记录见 `SKILL.md`。

## 安全设计

- 只读先行，dry-run 后必须人工确认才写回
- 写回前记录字段级痕迹，不复制 GB 级音频
- `restore` / `rollback.py` 可按 old 值反向写回
- 不会在仓库里保存任何 API key / token / 密码；`server-env.md` 里的地址是占位示例

## License

MIT — 见 [LICENSE](LICENSE)。

## 致谢

从真实音乐库整理任务中沉淀：Roon 1.8 Legacy、FLAC/DSF/DFF/AIFF、古典多作品集、繁简混排、扫描件封面。踩过的坑都写在 `SKILL.md` 末尾的「常见坑」里。
