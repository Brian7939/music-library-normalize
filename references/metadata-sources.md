# 元数据与封面源

## 优先级

1. **封底 / 封套 / 内页扫描**（专辑目录里常有 `back.jpg`、`Scanned/`、`list.txt`）——最可靠，直接 `ViewImage` 读原文。
2. **原始文件名**（抓轨时的命名，常带出处、碟号）。
3. **MusicBrainz**（发行信息、曲序、release-group 原始年）。
4. **Discogs**（曲目 + 时长，用来验证分轨与曲序）。
5. 其他（iTunes / Deezer / QQ 音乐）——主要用于取封面。

## 交叉验证手法

- **时长对齐**：把本地 `ffprobe` 得到的每轨秒数与 Discogs/MB 标注时长逐轨比，全部吻合才算曲序正确。
- **内嵌目录**：老抓轨常在 `TXXX:ITUNES_CDDB_1` / `iTunes_CDDB_1` 里存 CD 偏移量，可反算每轨起止，用来确认第 N 轨到底是哪首。
- **封面反推版本**：读内嵌 APIC 封面最快暴露厂牌/系列/再版标识；再结合 `TXXX:MUSICIANCREDITS`、`BARCODE`、`CATALOGNUMBER` 校验。

### MusicBrainz

```bash
UA='WorkBuddy/1.0 (you@example.com)'   # 必带 UA，否则 403
curl -s -A "$UA" -G 'https://musicbrainz.org/ws/2/release' \
  --data-urlencode 'query=artist:齊豫 AND release:Stories' \
  --data-urlencode 'fmt=json' --data-urlencode 'limit=10'
# 详情（含 label / catalog-number）
curl -s -A "$UA" 'https://musicbrainz.org/ws/2/release/<mbid>?fmt=json&inc=labels'
# 原始发行年：取 release-group 的 first-release-date
curl -s -A "$UA" 'https://musicbrainz.org/ws/2/release-group/<rgid>?fmt=json'
```

### Discogs

```bash
TOKEN=$(cat ~/.discogs_token)   # 自行配置：把你的 Discogs personal token 放到该文件并 chmod 600
curl -s -H "Authorization: Discogs token=$TOKEN" -A 'WorkBuddy/1.0' \
  'https://api.discogs.com/database/search?q=CP-5-0036&type=release'
curl -s -H "Authorization: Discogs token=$TOKEN" -A 'WorkBuddy/1.0' \
  'https://api.discogs.com/releases/<id>'      # tracklist 含 duration
```

图片只有 ≤600px（thumbs 更大但仍小），仅作最后手段。

### iTunes（找官方数字封面最有效）

```bash
curl -s -G 'https://itunes.apple.com/search' \
  --data-urlencode 'term=Chyi Yu Stories' --data-urlencode 'entity=album' \
  --data-urlencode 'limit=20' --data-urlencode 'country=tw'
```

- 返回的 `artworkUrl100` 形如 `.../100x100bb.jpg`，把尺寸段换成 `3000x3000bb` 即可取原图。
- **实际返回的是上传原图尺寸**（常见 1400×1440，不一定 3000）。试 `2000/3000/4000/6000` 都一样，说明已到上限。
- 多地区轮询（`tw hk sg my us jp`）能提高命中率，滚石台版通常 `country=tw` 就有。

### Deezer

```bash
curl -s -G 'https://api.deezer.com/search/album' --data-urlencode 'q=齊豫 Stories' --data-urlencode 'limit=8'
curl -s 'https://api.deezer.com/album/<id>'   # cover_xl = .../images/cover/<hash>/1000x1000
```

把 `1000x1000` 改成 `2000x2000` 会 403，1000 是上限。

### QQ 音乐（华语碟兜底，800px）

```bash
curl -s -G 'https://c.y.qq.com/soso/fcgi-bin/client_search_cp' \
  --data-urlencode 'w=齐豫 Stories' --data-urlencode 'format=json' --data-urlencode 'n=10' \
  -H 'Referer: https://y.qq.com/'
# 拿到 albumMid 后：https://y.gtimg.cn/music/photo_new/T002R800x800M000<albumMid>.jpg
```

部分接口返回 JSONP，需先截取 `{...}` 再解析。

### 已确认不可用

- 网易云 `?param=3000y3000` 常触发 `-462`（风控）。
- Bing / 百度 / 搜狗 图片接口在本机网络下被拦。

## 封面处理

1. **看**：`ViewImage` 检查是否有水印、侧标、促销标、塑封反光、旋转、黑边。
2. **裁**：扫描件四周常有黑边，先 `crop=iw-24:ih-24:12:12`，再 `crop='min(iw,ih)':'min(iw,ih)'` 取正方形。
3. **缩**：`ffmpeg -y -v error -i in.jpg -vf "crop=...,scale=1800:1800:flags=lanczos" -q:v 2 out.jpg`。
4. **验**：`python3 scripts/img_size.py out.jpg` 确认尺寸；再 `ViewImage` 确认没切掉内容。
5. **嵌**：每个文件写 `Picture(type=3, mime="image/jpeg")`，目录 `cover.jpg` 同步。

判断水印的方法：用 ffmpeg 在同一相对位置截 500px 见方的局部放大，新旧两张并排看。满幅斜纹（重复站点网址）只要出现就必须换源，锐化和放大都救不了。
