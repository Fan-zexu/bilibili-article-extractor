---
name: bilibili-scraper
description: "抓取B站（bilibili）UP主的专栏文章和图文动态，保存为 Markdown 文件并下载图片到本地。仅在用户明确提到「抓取」「保存」「下载」「备份」等动作词，且同时提到「文章」「专栏」「图文」「动态」「readlist」「文集」等图文类关键词时才触发。仅给一个B站链接而没有上述关键词时不要触发。不处理B站视频（bilibili.com/video/BVxxx），如果用户给的是视频链接，不要使用此技能。"
---

# B站文章抓取工具

将B站UP主的专栏文章（cv）和图文动态（opus）抓取为本地 Markdown 文件，包含完整文字和图片。

## 支持的输入类型

| 输入类型 | URL 示例 | 说明 |
|---------|---------|------|
| UP主空间动态 | `space.bilibili.com/{uid}/upload/opus` 或 `space.bilibili.com/{uid}` | 抓取该UP主的全部图文动态和专栏 |
| 专栏文集 | `bilibili.com/read/readlist/rl{id}` | 抓取某个文集下的所有文章 |
| 单篇文章 | `bilibili.com/read/cv{id}` 或 `bilibili.com/opus/{id}` | 抓取单篇 |

## 核心工作流程

### 第一步：识别输入类型并获取文章列表

根据用户提供的 URL 判断输入类型：

**A) 单篇文章** — 直接进入第二步抓取内容。

**B) 专栏文集（readlist）** — 用浏览器自动化获取文章列表：

```bash
catdesk browser-action '{"action":"navigate","url":"https://www.bilibili.com/read/readlist/rl{id}","waitUntil":"networkidle"}'
catdesk browser-action '{"action":"snapshot","interactive":true}'
```

从页面中提取所有文章链接（格式为 `/read/cv{id}`），记录标题和链接。如果文章较多，可能需要滚动或翻页。

**C) UP主空间** — 用浏览器自动化获取全部动态：

1. 导航到空间页面：
```bash
catdesk browser-action '{"action":"navigate","url":"https://space.bilibili.com/{uid}/article","waitUntil":"networkidle"}'
```

2. 先检查 "文章" 标签页，获取所有专栏文章（cv类型）

3. 再切换到 "动态" 标签页：
```bash
catdesk browser-action '{"action":"navigate","url":"https://space.bilibili.com/{uid}/dynamic","waitUntil":"networkidle"}'
```

4. 反复向下滚动加载更多动态，直到没有新内容出现：
```bash
catdesk browser-action '{"action":"scroll","direction":"down","amount":3000}'
catdesk browser-action '{"action":"wait","timeout":2000}'
catdesk browser-action '{"action":"snapshot","interactive":true}'
```

5. 从动态列表中提取所有图文动态（opus类型）的链接

6. 去重后，生成完整的文章列表

**重要**：获取列表时，注意区分 cv（专栏文章）和 opus（图文动态）两种类型，后续抓取策略不同。

### 第二步：逐篇抓取文章内容

对列表中的每篇文章，根据类型选择抓取方式：

#### CV 专栏文章

用 `web_fetch` 直接抓取（最可靠，无需登录，不触发风控）：

```
web_fetch("https://www.bilibili.com/read/cv{id}")
```

返回的内容是完整的文章 HTML 转 Markdown，包含正文和图片。

#### Opus 图文动态

用 `web_fetch` 抓取：

```
web_fetch("https://www.bilibili.com/opus/{id}")
```

如果 `web_fetch` 返回的内容不完整（有些 opus 是纯图片动态，文字很少），则用浏览器自动化补充获取：

```bash
catdesk browser-action '{"action":"navigate","url":"https://www.bilibili.com/opus/{id}","waitUntil":"networkidle"}'
catdesk browser-action '{"action":"snapshot","interactive":true}'
```

从 snapshot 中提取文字内容和图片 URL。

#### 备选方案：浏览器抓取

如果 `web_fetch` 失败或返回内容不完整，使用浏览器作为后备：

```bash
catdesk browser-action '{"action":"navigate","url":"https://www.bilibili.com/read/cv{id}","waitUntil":"networkidle"}'
catdesk browser-action '{"action":"snapshot","interactive":true}'
```

### 第三步：提取并清洗内容

从抓取到的页面内容中提取：

**文字内容**：提取文章正文，去除导航栏、侧边栏、评论区等无关内容。

**图片 URL**：提取所有 `i0.hdslb.com/bfs/` 开头的图片链接，并做以下清洗：
- 补全协议头：`//i0.hdslb.com/...` → `https://i0.hdslb.com/...`
- 去除缩略图参数：移除 URL 中 `@` 后面的尺寸/格式后缀（如 `@1192w.webp`、`@264w_264h_1e_1c.avif`），获取原图
- 去重：同一张图片可能同时出现原图和缩略图版本，只保留一个

**元信息**：提取标题、作者、发布时间、点赞数等。

### 第四步：下载图片

用脚本批量下载图片到本地目录。运行 `scripts/download_images.py`：

```bash
python3 {skill_path}/scripts/download_images.py --urls "url1,url2,..." --output-dir "{output_dir}/images" --prefix "{article_number}"
```

脚本会：
- 下载所有图片到 `{output_dir}/images/` 目录
- 文件命名格式：`{article_number}_img_{序号}.{扩展名}`
- 返回本地路径映射，用于替换 Markdown 中的远程 URL

如果脚本不可用，也可以直接用 `web_fetch` 逐个下载图片（效率较低但可靠）。

### 第五步：生成 Markdown 文件

每篇文章输出为一个 `.md` 文件，格式如下：

```markdown
# {标题}

> {文章类型：专栏文章 cv{id} / 图文动态 opus}  
> 作者: {作者名}  
> 发布时间: {时间}  
> 点赞数: {点赞数}  
> 链接: {原文链接}

---

{正文内容}

![图片说明](images/{article_number}_img_01.jpg)

{更多正文...}
```

**文件命名规则**：`{三位序号}_{标题}.md`，如 `001_龙女塔罗单牌解析——愚人.md`

文件名中不含特殊字符（`/`、`\`、`:`、`*`、`?`、`"`、`<`、`>`、`|`），超长标题截断到 80 字符。

### 第六步：整理输出目录

最终输出目录结构：

```
{output_dir}/
├── images/           # 所有下载的图片
│   ├── 001_img_01.jpg
│   ├── 001_img_02.png
│   └── ...
├── 001_{标题}.md
├── 002_{标题}.md
└── ...
```

## 注意事项

**关于B站反爬**：B站的 API 接口有严格的风控（-352 错误），所以获取文章列表用浏览器自动化，获取文章内容优先用 `web_fetch`（抓取页面 HTML 不受风控限制）。

**关于速率控制**：批量抓取时，每篇文章之间间隔 1-2 秒，避免被 B 站限流。

**关于图片格式**：B站图片默认可能是 webp/avif 格式，下载时保留原格式即可。去掉 `@` 后缀参数可以获取最高质量原图。

**关于纯图片动态**：有些 opus 动态只有图片没有文字（或只有一行文字），这是正常的，不是抓取失败。将文字（如果有）和图片一起保存即可。

**关于重复内容**：同一篇文章可能同时出现在专栏和动态中（cv 和 opus 指向同一内容），注意去重。判断依据：标题相同，或 cv/opus 在页面中有交叉链接。
