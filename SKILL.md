---
name: music-library-normalize
description: Normalize music album tags and artwork for a Roon-based library (FLAC / DSF / DFF, local disk or over SSH) — artist / albumartist / composer / album / year / track / genre / label tags, classical multi-part grouping (WORK / PART) so Roon folds tracks into works instead of showing them flat, merging split multi-disc sets into one album, traditional-vs-simplified Chinese matched to the release region, reissue-vs-compilation year rules, clean high-resolution cover retrieval, and folder/file renaming. Use when the user asks to 规范化一张专辑, 整理/修正标签, 换封面, 统一繁简, 把日期截成纯年份, 修作曲家字段, 曲目平铺没分组, 合并多碟/套装, or prepare new albums for the Roon library.
agent_created: true
---

# 音乐库标签规范化

## 用途

把一批（通常一张到几张）专辑的文件标签、封面、目录名、文件名整理到统一标准，让 Roon 正确归集艺人、专辑、作曲家，并保持可回滚。

## 五条铁律

1. **只做增量**：只规范化用户指定的新专辑，不主动批量改动已有库。
2. **只读先行**：第一步永远是侦察（目录、标签、封面、时长），先给方案，不改文件。
3. **先 dry-run 再写回**：逐曲列出「当前值 → 建议值」，用户确认后才落盘。
4. **痕迹先行（2026-12-02 用户定案）**：**不复制音频文件做备份**。写回前只在暂存目录记录字段级修改痕迹（`_traces.json` 记 file/field/old/new，`_manifest.txt` 人类可读，附 `rollback.py` 按 old 值反向写回）。旧做法（整目录复制到 `_Inbox/_<批次>_backup/`）已废弃，不要再复制 GB 级音频。
5. **写完必须 verify**：逐文件比对期望值，再用 `ffprobe` 独立复核至少一首（时长、流未变）。

## 标准流程（每批专辑都照此执行）

1. **侦察** — `python3 scripts/probe_album.py "<专辑目录>"`。确认：文件清单与数量、专辑级标签是否一致、每轨曲名/序号、内嵌封面尺寸与数量、目录内图片文件与尺寸、每轨时长。
2. **确定基准** — 元数据依据优先级：**封底/封套原文 > 原始文件名 > 在线源（MusicBrainz / Discogs）**。有封底图就先读封底（`ViewImage`），不要凭记忆猜曲序。
3. **定方案** — 按 `references/tag-schema.md` 的规则决定每个字段的值；有争议的（再版年、群星写法、双作曲家、繁简）单独列出来说明理由。
4. **dry-run** — 复制 `scripts/normalize_template.py`，改写本批 `CONFIG` 与 `TRACKS` 后跑 `dryrun`，把「当前 → 建议」表给用户确认。
5. **记录痕迹** — 写回前把本批所有改动的 `file/field/old/new` 写到 `_Inbox/_<批次>_traces/_traces.json` + `_manifest.txt` + `rollback.py`；**不复制音频文件**。确认痕迹清单字段数完整。
6. **写回 + 重命名** — 写标签、嵌封面、逐文件校验，失败即停；再按 `NN - 曲名.ext` 重命名（多碟用 `CDn/` 子目录）。
7. **验证** — `verify` 应报告 0 异常；再用 `ffprobe` 抽检时长与标签。
8. **交付** — 出报告（改了什么、多少处、封面来源与尺寸、痕迹清单路径、回滚命令），提醒 Roon 侧后续动作。

## 字段速查

| 概念 | FLAC (Vorbis comment) | DSF/DFF (ID3v2.3) |
|---|---|---|
| 专辑 | `album` | `TALB` |
| 专辑艺人 | `albumartist` | `TPE2` |
| 曲目艺人 | `artist`（多值列表） | `TPE1`（多值） |
| 曲名 | `title` | `TIT2` |
| 曲序/总数 | `tracknumber` / `tracktotal` | `TRCK`（`n/total`） |
| 碟号/总碟数 | `discnumber` / `disctotal` + `totaldiscs` | `TPOS`（`n/total`） |
| **作品（古典）** | **`work`** | **`TXXX:WORK`** |
| **乐章（古典）** | **`part`** | **`TXXX:PART`** |
| 年份 | `date`（只写 `YYYY`） | `TDRC` 与 `TDOR` 同值 |
| 流派 | `genre` | `TCON` |
| 厂牌 | `label` | `TPUB` |
| 编号 | `catalognumber` | `TXXX:CATALOGNUMBER` |
| 作曲家 | `composer` | `TCOM` |
| 版本/矩阵 | `version`、`comment` | `TXXX:*` |

FLAC 键名必须**全小写**；多艺人写成多值数组，不要拼成一个字符串（只有重命名文件时才用 `; ` 拼接展示）。

碟号类字段**双键并存**：FLAC 里 `discnumber` 与 `disctotal`/`totaldiscs` 各写一遍，不同播放器只认其一。

## 规则速查

- **年份**：只写 `YYYY`。**单张专辑的再版**（SACD/SHM/复刻）写**原始发行年**；**拼盘/精选/自制合集**写**该合集自身的首发年**，不取内含录音的年份。确认不了合集首发年就留空，不要凭空造。
- **繁简**：按**发行地**决定。港台版用繁体，内地版用简体；同一张专辑内 `artist` 与 `albumartist` 必须一致。不自动翻译曲名，只用文件/封底已有的中文。**整批繁化不能裸用 `opencc`**——异体字（爲/羣/峯/啓/祕/脣）、专名（葉蒨文/余/范）、日文原题三类必错，见 `references/tag-schema.md` 2.1。
- **群星**：`香港群星`/`台灣群星`/`群星`/`滾石群星` 等本地化写法**原样保留**，不改 `Various Artists`；只有本地化写法缺失时才补。
- **作曲家**：用习惯短名（`Mozart`、`Bach`、`Beethoven`、`Rachmaninov`），不用标准全名。`A, B` 若两侧都是姓则是**两位作曲家**，写 `A; B`；`Last, First` 形式取姓。多乐章分组见下节。
- **演奏者/指挥**：写**名 + 姓**全名（`Herbert von Karajan`、`Wilhelm Kempff`），不用裸姓。指挥 + 乐团时**指挥在前**：`Herbert von Karajan, Berliner Philharmoniker`。
- **曲名带出处**：封底有出处就写进 `TIT2`，格式 `曲名 (From The Film)` 用**半角括号**；原始文件名带出处而封底没有时保留；两者都没有就不加。
- **纠错**：拼写错误（`Greastest`→`Greatest`）在保留信息的前提下纠正；拼音还原成正确汉字；被 ASCII 转写的德语/法语按原语言还原（`Taubchen`→`Täubchen`）。

详细判定树见 `references/tag-schema.md`。

## 古典多乐章分组（WORK / PART）

一张奏鸣曲集在 Roon 里显示成 102 条平铺曲目、没按作品折叠，几乎只有一个原因：**缺 `WORK` / `PART`**。

Roon 只认这两个标签，**`grouping` 完全不读**——`grouping` 是 foobar2000 / Mp3tag 的通用字段，看着标签很齐全，Roon 照样不分组。这是最容易误判的一处，别在这上面绕圈子。

| | FLAC | DSF/DFF |
|---|---|---|
| 作品 | `work` | `TXXX:WORK` |
| 乐章 | `part` | `TXXX:PART` |

三条硬规则：

1. **同一作品跨专辑必须字符串完全一致**。`No. 1 in F Minor, Op. 2 No. 1` 和 `No.1 in F minor, Op.2 No.1` 已经是两个不同作品，Roon 会把它拆成两份、无法对比版本。做法：`--emit-canon` 建一份全库作品名字典，人工收敛一次，之后所有批次 `--canon` 复用同一份。
2. **不动 `TIT2`**。PART 只是从 TITLE 冒号后抽出来（`…, Op.2 No.1: 1. Allegro`），显示名仍走 TITLE。
3. **只对 `genre = Classical` 生效**，写前先确认 genre，否则白写。

流程：

```bash
S=scripts/multipart_plan.py
python3 $S "<目录A>" "<目录B>" --quiet          # 1. 报告：几个作品、有无缺 PART、会改什么
python3 $S "<目录A>" "<目录B>" --emit-canon /tmp/canon.json   # 2. 建字典，人工过一遍
python3 $S "<目录A>" "<目录B>" --canon /tmp/canon.json \
        --apply --traces /mnt/vol5/_Inbox/_Pxx_traces                      # 3. 写回
python3 $S "<目录A>" "<目录B>" --canon /tmp/canon.json --verify            # 4. 回读
```

**写完后 Roon 仍可能不分组**：日志里是 `1 albums, 102 tracks, 0 works` 而不是 `32 works`，说明 Roon 拿的是自己库里的元数据，没读文件。必须让它显式读文件：

1. 专辑页 `⋯` → **Edit** → 左侧 **Metadata Preference**
2. **Multi-Part Composition Grouping** → **Prefer File**（同一处把 **Year** 也设为 Prefer File，否则年份不生效）
3. 保存后对该专辑 **Re-Scan Album**

## 多碟合并（拆散的套装合成一张）

两种典型症状：一个目录里几个子目录 `album` 值各不相同且**全无 `discnumber`**；或者同一套被拆成 `Vol.1` / `Vol.2` 两个目录。

**前置**：逐轨从 `TIT2` 抽出作品编号（`Piano Sonata No.N`），确认 1–N **连续、无缺号、无重复**，且碟序天然等于编号顺序。核对通过才动手——这是唯一能保证「一轨都不用重排」的依据，跳过这步就会在合并后出现曲序错乱而查不出来。

步骤：

1. 定碟映射表：`{新碟号: (原目录, 原碟号)}`
2. 搬到 `Disc n/`（保留原碟内文件名）
3. 改 `TALB`（统一专辑名）+ `TPOS`（`n/N`），FLAC 另写 `disctotal` 与 `totaldiscs`
4. **`TRCK` 不用动**：本来就是 `n/N`，分母等于该碟实际档数，合并后每碟仍是原碟
5. 附件（booklet/扫描图）**同名要分子目录**（`Scanned/Vol.1/`、`Scanned/Vol.2/`），否则互相覆盖；`md5` 相同的重复图归档一份到 `_junk/`
6. **自底向上 `rmdir`**：`Disc n/`、`Scanned/` 空壳不删，顶层目录就删不掉
7. traces（移动 + 标签旧值）+ `rollback.py`（逆序移回）+ `touch` 全部文件

**代价必须提前讲**：跨目录移动会被 Roon 识别成「删除 + 新增」，**album id 重建，该专辑的播放次数与星标归零**。同目录改名多半是 `0 deleted tracks`（保 album id），跨目录不是。

多碟的两册若共用同一封面就只留一张；若各册封面 md5 不同，一张都不能丢，提一张做 `Cover.jpg`，其余存 `Scanned/Vol.n/`。

## 全库艺人归一（可选批次）

跨专辑做艺人写法统一时，容易踩成数据事故：

- **别机械取末词做短名**：`Various Artists` → `Artists`、`Lang Lang` → `Lang`、`Two Steps From Hell` → `Hell`。短名/全名口径先问用户，名单要显式写死。
- **归一化函数要保假名/谚文**：去标点正则必须含 `\u3040-\u30ff`、`\uac00-\ud7af`，否则日文名会变空键，几个不同艺人被并成一组。
- **重音要按 combining mark 处理**，不能整字删：NFKC + 去标点会把 `Doráti`→`dorti`、`Dorati`→`dorati`，重音变体永远合不上。用 NFKD 去掉 combining，或干脆保留重音拼写。
- **`sudo` 下可能没有 `opencc`**（装在用户 `~/.local`），繁简归一退化为恒等、`norm()` 全不相等，表现为「0 个文件匹配」。补 `PYTHONPATH=$HOME/.local/lib/python3.12/site-packages`。
- **规则匹配前先 `strip`**：同一档 `artist` 有逗号命中、`albumartist` 尾带空格未命中，会造成两字段不一致。

## 封面

优先级：**数字发行版原生封面**（Apple Music / Deezer 3000×3000）→ 专辑自带 `Artwork/Sleeve Front.jpg`、`Scanned/Booklet_Front_Cover.jpg` → QQ 音乐 → Discogs（≤600px，最后手段）。

数字版优先的理由：扫描件裁切永远带塑料盒边、白边、裁切误差和色偏，怎么修都比不过原厂数字母版。只要这张专辑在流媒体上重发过（哪怕是另一个编号的重制版），就用那张图 —— 封面美术相同，画质天差地别。

- **iTunes 取图**：`https://itunes.apple.com/search?term=<艺人+专辑>&entity=album&limit=25` 拿 `collectionId` 与 `artworkUrl100`，把末尾 `100x100bb.jpg` 换成 `3000x3000bb.jpg` 即为原尺寸（`2400`/`1800` 依次降级）。
- **先看再换**：换之前用 `ViewImage` 看候选图，**水印、侧标、促销圆标、塑封反光都要排除**。扫描件常带满幅斜纹水印，尺寸再大也不能用；判断方法是截同一局部放大对比。数字版封面自带 `CLASSICAL MUSIC/REFERENCE RECORDING`、`NEW Mastering` 这类厂牌角标属正常，不是水印。
- **剥元数据**：数字版图常带 EXIF/Photoshop 段，用 `jpegtran -copy none -outfile out.jpg in.jpg` **无损**去掉（不重编码，不失画质）。别用 PIL 重存，那是二次有损压缩。
- **尺寸**：内嵌 1400–2500px 足够（1429–1440px 已被用户接受）。没有更高分辨率就不要插值放大。
- **环境限制**：服务器无 Pillow —— 用 JPEG SOF 头解析尺寸（`scripts/img_size.py`），用 `ffmpeg -vf scale=...:flags=lanczos -q:v 2` 缩放裁切。
- 内嵌封面写进每个文件（`type=3`，JPEG），目录 `cover.jpg` 同步替换成同一张。
- **换图保留原帧属性**：`APIC` 的 `mime`/`type`/`desc` 照抄原帧，只换 `data`，否则播放器可能当成第二张图。DSF 里 `desc` 通常为空字符串。

### 只换封面时的坑

- **`os.chmod` 会 EPERM**：`/mnt/vol5` 这类 777 挂载上，`chmod 0o777` 即使权限本来就对也抛 `Operation not permitted`。用 `try/except OSError` 包住，权限沿用原文件即可。
- **异常位置决定状态**：写标签循环 → 换 `Front.jpg` → `touch` → 写痕迹。若 `chmod` 抛在 `copyfile` 之后，图已换、标签已写，但 **`touch` 和痕迹 JSON 全没生成**，Roon 不会重扫、事后也无从回滚。脚本要把「副作用」和「记账」分开，记账段用 `try/finally` 兜住。
- **补跑不能把备份冲掉**：二次运行时档内已是新图，`old_md5` 会记成新图、`_old_APIC.jpg` 也会被覆盖成新图。备份前先检查 `_old_*.jpg` 是否已存在且 md5 ≠ 新图，是则保留并**用备份的 md5 反填 traces 的 old 值**。

### 全库封面文件名统一（`cover.jpg`）

Roon 只认专辑目录下的 `cover.jpg` / `folder.jpg`，别的名字靠猜。整理整层库时按这套规则：

1. **先定「专辑根」**：真正直接存放音频的目录。多碟（`CD 1` / `Disc 2`）取碟目录的上一级；嵌套单专辑（`朴树/生如夏花/`）取最内层。**别用「顶层目录」当专辑根**——用顶层判断会把 2CD、嵌套专辑全部误判成「已完成」或「缺失」。
2. **图与音频同目录** → 原地小写改名（`Cover.jpg`/`Folder.jpg` → `cover.jpg`），不碰内容。
3. **图在扫描件目录（`artwork/`/`scans/`/`Covers/`）、音频在根** → 在根**复制**一份 `cover.jpg`。扫描件目录原名不动：`449 7462 - sleeve.jpg` 这种 Discogs 命名留着有用，删/改都损失信息。
4. **目录内图片 >3 张 = 扫描套图**（`back`/`insert`/`label`/`obi` 成套）→ 一律不改名，破坏命名体系后就分不清哪张是封底。
5. **超大图先缩再放**：源图 >4000px 或 >8MB 时缩到长边 2000 再放到根，否则 Roon 每次显示封面都要解码几十 MB。

配套的坑：

- **`ffmpeg` 临时文件必须带图片后缀**：写成 `dst + ".tmp"` 会报 `Unable to choose an output format`，必须 `dst + ".tmp.jpg"` 再 `os.replace`。
- **体积 ≠ 画质，但体积大一定要看**：`cover.jpg` 47KB 可能是干净数字版、`folder.jpg` 414KB 反而是带扫描纹理的版本；而 79MB 的 7365px 扫描件只是分辨率过剩。前者保持原样，后者缩到 2000px。
- **大小写并存**（`cover.jpg` + `Cover.jpg`）在 Linux 上是两个文件，在 Windows/SMB 上互相遮蔽——被取代的那张移到痕迹目录 `_superseded/`，别删。
- **只加 `cover.jpg` 不动音频**：Roon 日志应为 `importing auxfile` → `clumping N tracks and M auxfiles` → **`0 deleted tracks`**，album id、播放次数、星标都保留。看到 `deleted tracks` 说明路径结构变了。
- **只有内嵌封面、没有任何外部图**的专辑，别硬导出来凑 `cover.jpg`：内嵌图常只有 500px，导出来可能比 Roon 现有处理更差。列成清单交用户决定。

各源 API 用法与解析细节见 `references/metadata-sources.md`。

## 脚本

- `scripts/probe_album.py <目录> [--json]` — 只读侦察：专辑级标签共识、逐轨表、封面尺寸、时长。
  - 逐轨表里序号带 `*` 表示标签里没有、是从文件名推断的，这类专辑通常需要补 `tracknumber`。
  - `--json` 给机器读，便于二次分析。
- `scripts/normalize_template.py` — 四命令骨架 `dryrun | apply | verify | restore`。
  - **推荐用法**：脚本本体不动，写一份 `batch.json` 用 `--config` 覆盖配置，例如
    `python3 normalize_template.py dryrun --config batch.json`。
  - **改造用法**：复制一份脚本，直接改顶部 `CONFIG` / `TRACKS`（历史批次就是这么做的）。
  - `apply` 只在 `CONFIG["traces"]`（缺省为专辑同级 `_traces/`）写 `_traces.json` + `_manifest.txt`，**不复制音频**。
  - `restore` 就是回滚通道：按 `_traces.json` 把旧值反向写回，并把文件名改回去（只依赖 mutagen）。
  - 批次留在服务器上时，把 `restore` 逻辑另存一份 `rollback.py` 放进痕迹目录，事后不依赖本脚本也能回滚。
- `scripts/multipart_plan.py` — 古典多乐章分组（WORK / PART）。五模式：
  `报告（默认）| --emit-canon 建字典 | --canon 复用字典 | --apply --traces 写回 | --verify`。
  - 默认**不改写已有值**：只在 `--canon` 指定时才统一作品名排版，避免「只处理了一张专辑」把同一作品拆成两种字符串。
  - `--quiet` 只看作品清单不逐轨列表；`--out plan.json` 落 plan，`--plan plan.json` 可复用到 apply/verify。
  - `--tidy` 才重排现有值的排版（`No. 1`→`No.1`、`In`→`in`）——这是个拆库级动作，只在确定要全库统一时用。
- `scripts/img_size.py <文件...>` — 无 Pillow 环境下的 JPEG/PNG 尺寸探测。
- `scripts/roon_probe.py` — 只读探针：`registry:1/info` 拿 Core 信息，再试 `transport:1/zones`（无授权会回 `Unauthorized`，属正常）。查「Roon 是不是有终端在用 / 现在在不在播放」的完整判法（日志 zone 状态、9330 扩展口连接、卡死的扩展脚本）见 `references/server-env.md` 的「Roon 运行状态排查」。

## batch.json 示例

```json
{
  "dir": "/mnt/vol5/Music Server/16Bit/齊豫 - 故事 (1987)",
  "album": "故事",
  "albumartist": ["齊豫"],
  "artist_default": ["齊豫"],
  "year": "1987",
  "genre": "Pop",
  "label": "Rock Records & Tapes",
  "catalognumber": "RD-3001",
  "cover": "/tmp/qiyu_cov/cover.jpg",
  "traces": "/mnt/vol5/_Inbox/_story_traces",
  "rename": true,
  "tracks": {"1": {"title": "Stories"}, "2": {"title": "Like A Hero"}}
}
```

多碟时 `tracks` 的键写成 `"1-01"`、`"2-01"`，文件会自动进 `CD1/`、`CD2/` 子目录。

## 常见坑（踩过，别再踩）

1. `mutagen.flac.Picture(data)` 会把裸 JPEG 当成已序列化的 picture block 解析并报错。必须 `p = Picture(); p.data = ...; p.type = 3; p.mime = "image/jpeg"`。
2. FLAC 遍历 `for k, v in tags` 时单值字段的 `v` 是 **str**，`list(v)` 会拆成单字符。用 `[v] if isinstance(v, str) else list(v)`。
3. 中文/方括号目录 `glob` 匹配不到，必须 `glob.escape()`；SSH 里 `cd` 中文路径会乱码，改为在服务器端跑 Python。
4. 覆盖他人（其他 uid）的文件用 `shutil.copyfile`，不要 `copy2`（`copystat`/`utime` 会 PermissionError）。
5. `pkill -f xxx.py` 会匹配到自己这层 `bash -c` 包装，导致 SSH 断连。按 PID kill。
6. 整库递归扫描要先测速：逐个 `mutagen` 打开上万文件很慢，用浅层 glob + 后台跑 + 轮询日志，不要在前台死等。
7. 别信"分辨率高就清晰"：扫描件的水印/网纹靠提高分辨率解决不了。
8. 日期原来带月日的，截断时 `TDRC` 与 `TDOR` 都要处理，且要递归到 `CD1/CD2` 子目录。
9. **写完标签一定要 `touch` 文件**（或改一次 mtime）。Roon 1.8 的「Force rescan」只做目录比对，文件被判"未变更"时**不重读标签**；表现为库里曲名/艺人还是旧值（如 `Track 07` 空标题），而 `ffprobe` 看文件明明是对的。`touch` 后日志会出现 `processed full update for ...` → `N dirty tracks`，才算真正重抽取。
10. **`grouping` 写了也没用**：Roon 只读 `WORK` / `PART`。曲目平铺时先查这两个字段，不要在 `grouping` 上打转。详见「古典多乐章分组」。
11. **`ID3TimeStamp` 不能直接 `json.dump`**。DSF 的 `TDRC` 读出来是 `ID3TimeStamp` 对象，入 JSON 前必须 `str(fr.text[0])`；否则异常发生在写文件之后、痕迹落盘时，表现成「标签改完了但 `_traces.json` 只有几百字节」。
12. **补写通道不能覆盖痕迹**。用 `--only <失败清单>` 二次补写时，脚本若重新 `json.dump` 到同一个 `_traces.json`，原始全量痕迹就被冲成只剩失败那几条。`--only` 必须写独立文件（`_traces_sudoN.json`）或追加模式；已经冲掉的可以从 plan（自带 old/new）重建。
13. **标签正常但文件名坏**是常见分裂：`Path茅tique`（文件名 mojibake、`茅` 应为 `é`）而标签里 `Pathétique` 一直是正常 UTF-8。两边都要看，不要因为文件名乱就以为标签也乱。
14. **`tidy()` 之类排版统一要显式开关**：默认不动现有值。一旦对 A 专辑跑了排版统一、而 B 专辑没跑，同一作品字符串不一致，Roon 立刻拆成两个作品——比不整理更糟。
15. **`mv` 跨目录会让 Roon 重建 album id**，播放次数/星标归零；同目录内改名才是保 id 的。动手前告知用户，并留 `rollback.py`。
16. **`.aif` / `.aiff` 极易整张漏扫**。只认 `.flac/.dsf/.dff` 会让「城市民歌精選」这种全 AIFF 的专辑扫出 0 档、被静默跳过。AIFF 走 ID3（`TALB/TPE1/TPE2/TIT2`），和 DSF 同一套读写。
17. **`.AppleDouble/` 里也会出现 `.m4a`**（macOS 资源叉），统计格式分布时会误判成「这专辑有 flac + m4a 两套」。`os.walk` 里要 `ds[:] = [d for d in ds if d not in (".AppleDouble",".Spotlight-V100",".Trashes")]`，文件名还要跳过 `._` 前缀。
18. **SSH 断连 ≠ 远程任务终止**。本地 `exit 137` 只是 SSH 会话断了，服务器上的 `python3 xxx.py` 往往还在跑完。**先 `ps aux | grep xxx` 和看日志尾部再决定**，直接重跑会二次执行（繁化类操作会叠加转换、改名类操作会找不到源文件）。
19. **全盘 `grep -r` 会把 `/mnt/vol5` 的 IO 拖死**，症状是别的脚本每张专辑都卡在 `D` 状态、Roon 搜索索引一次要 80 秒。排查时 `ps aux --sort=-%mem` 看有没有状态 `D` 的遗留 grep，`kill -9` 后 IO 立刻恢复。
20. **改名后 Roon 有一段「新旧并存」期**：日志里能同时看到 `LibraryAlbum[522031, 劉德華 - 愛不完]` 和 `LibraryAlbum[61999, 刘德华, 劉德華 - 愛不完]`。这是扫描过渡，不是数据错。扫完还留着就走 Library → Clean up library 清空专辑。
21. **Roon 会缓存「专辑艺人」，改了标签它不一定跟着变**。典型症状：文件里 `albumartist` 已是 `Various Artists`，Roon 里仍显示旧的 `ヴァリアス・アーティスト`；同一专辑的 `album` 标题却是新的（说明不是识别覆盖，是艺人字段没刷新）。**原因是专辑对象建立时没重读该字段**。
    - **确认方法**：`sudo grep -oE "LibraryAlbum\[[0-9]+, [^]]*\]" RoonServer_log.txt | grep <专辑名>`，看显示名里的艺人部分是不是旧值。
    - **修复**：`touch` 封面 + 全部音频（只改 mtime，不动内容），Roon 会重新 `extracting` 并更新显示名，`0 deleted tracks`、album id 与播放记录全保留。比让用户在 UI 里点 Prefer File 省事，也比改目录名（会重建 album id）安全。
    - **顺带清掉重复艺人实体**：`刘德华, 劉德華 - 愛不完` 这种「两个艺人并列」的显示名，是繁简转换后旧艺人实体还挂在专辑上。同样 touch 一次就收敛成单一 `劉德華`，不需要 Clean up library。
    - **只 touch 该 touch 的**：会双显示的只有 `albumartist` 被改过的专辑（繁简转换里就是个人专辑那几张）。`album` 改过而 `albumartist` 没改的不会双显示，合辑的 `albumartist` 是「群星」也不会。全批 35 张都 touch 会白白触发上千档后台响度分析（每档 15–17s），先按字段筛一遍能省掉大半。
    - **代价要提前说**：touch 会让 Roon 重算响度（16/44.1 也是 ~17s/档），几十档就是几十分钟后台 CPU。只 touch 封面无效——必须碰音频文件才会触发目录事件与重新读取。

## 交付与 Roon 收尾

- 报告与脚本一并交付（`present_files`），写清：改了多少处、封面来源、痕迹清单路径、回滚命令。
- **Roon 只读文件标签，从不写回**。入库后必须对专辑设置 **Edit → Metadata Preference → Prefer File**（Album Art / Track Titles 尤其），否则在线元数据会盖掉繁体曲名、厂牌、编号。
- 古典专辑除了 Album Art / Track Titles，还要把 **Multi-Part Composition Grouping** 和 **Year** 设为 **Prefer File**；否则写了 `WORK`/`PART`/年份也不生效。
- **怎么判断 Roon 到底读没读文件**：看它自己打的日志 `N albums, M tracks, K works`。K = 0 或远小于曲目数，说明用的是库内元数据；K 等于预期作品数（如 32）才说明按文件建了作品。
- 改了目录名或路径，Roon 会重新识别并生成新的 album id，旧条目要删掉重扫。
- **标签改了但 Roon 不刷新**：先在服务器上 `touch` 该专辑全部音频文件（`find "专辑目录" -maxdepth 1 -name "*.flac" -exec touch {} +`），再 `grep "processed full update\|dirty tracks"` 确认 Core 真的重抽取；确认后客户端退回列表再进专辑即可。只有标签确实写进文件却仍不显示，才去怀疑在线元数据覆盖（Prefer File）或客户端缓存。
- 图片不更新时先确认 Roon **Core** 已重读（`/root/.RoonServer/Logs/RoonServer_log.txt` 找 dirty tracks），再清**客户端**缓存（macOS：`~/Library/Roon/Cache/brooimages_1`，改名重建，别删除）。
- 客户端「找不到 Core」先查是不是同一张网：对比两端公网 IP 与网关 MAC，看 `arp -an` 是否 incomplete。Roon 的局域网发现靠广播，Tailscale 这类三层隧道过不去。

服务器环境、SSH 别名、路径约定、Roon 运行状态排查见 `references/server-env.md`。
