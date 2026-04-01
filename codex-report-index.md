# 项目地图：卡片资料抓取与入库

## 这份地图怎么用

这份文档的目标不是描述一个“理想中的大系统”，而是帮你从当前仓库的真实状态出发，快速找到下一步该做什么。

建议先按这个顺序看：

1. [当前真实状态](#当前真实状态)
2. [面向抓取入库的推荐分层](#面向抓取入库的推荐分层)
3. [最小可执行路线](#最小可执行路线)
4. [关键文件与数据](#关键文件与数据)

## 当前真实状态

当前仓库更像“卡牌数据工程的起步版”，已经有数据样例和一个 API 数据入口草稿，但真正的抓取、解析、任务调度和展示层还没有落地。

### 已存在的真实内容

- [readme.md](readme.md)：早期思考稿，描述了目标方向，但里面列出的很多目录和模块目前还没有实际代码。
- [apps/api/data.py](apps/api/data.py)：当前唯一的代码文件，负责围绕 `data/` 目录读取卡牌相关数据。
- [apps/api/official_models.py](apps/api/official_models.py)：官网 `datalist` 武将主表的数据模型草稿，已经把“原始行”和“解码结果”拆开。
- [data/card_download_infos.json](data/card_download_infos.json)：卡牌索引清单，包含 `id`、`card_code`、`wiki_url`、`official_url`、`faction`、`name` 等静态字段。
- [data/card_download_state.json](data/card_download_state.json)：下载状态，记录某张卡是否抓过 wiki、图片等资源。
- [data/card_download_all_info.json](data/card_download_all_info.json)：全局汇总状态，目前像是同步检查点，记录官网和 wiki 已收录数量。
- [official-card.md](official-card.md)：官网卡片说明，按“主表 + 字典表 + 前端拼装”梳理了官网当前的真实结构。
- `apps/admin/`、`apps/crawler/`、`apps/web/`、`apps/worker/`：目录已预留，但还没有实际实现文件。
- `data/raw/`、`data/db/`：目录已预留，说明你已经在为“原始资料”和“结构化结果”分层做准备。

### 当前状态下最重要的判断

- 现在还不能把仓库视为“有完整系统”，更适合把它视为“卡牌抓取与入库项目的骨架”。
- [readme.md](readme.md) 里的结构更像目标蓝图，不是当前真实地图。
- 目前最稳的中心不是前端，也不是 AI，而是 `data/` 目录里的三类数据对象。

## 关键文件与数据

### 代码入口

- [apps/api/data.py](apps/api/data.py)：定义了 `Card_Download_Info`，已经把“卡牌索引信息”这层抽了出来。

这说明当前最清楚的主线其实是：

`卡牌索引清单` -> `抓取状态` -> `后续下载/解析逻辑`

### 数据对象建议这样理解

#### 1. 卡牌索引清单

文件：[data/card_download_infos.json](data/card_download_infos.json)

这份数据适合扮演“任务入口清单”的角色。每条记录至少告诉系统：

- 这张卡是谁：`id`、`card_code`、`name`
- 它应该去哪里抓：`wiki_url`、`official_url`
- 它属于哪一类：`faction`
- 它能不能复用别人的资料：`reuse_code`

#### 2. 抓取执行状态

文件：[data/card_download_state.json](data/card_download_state.json)

这份数据适合扮演“任务进度表”。它不关心卡牌内容本身，只关心抓取动作是否完成、完成到什么时候。

后续可以继续补：

- `official_download_at`
- `parse_at`
- `image_path`
- `last_error`

#### 3. 全局同步状态

文件：[data/card_download_all_info.json](data/card_download_all_info.json)

这份数据适合扮演“全量同步检查点”。它不记录单卡，而是记录整批任务是否需要刷新。

适合继续扩成：

- `cur_official_card_num`
- `cur_wiki_card_num`
- `last_check_at`
- `last_sync_source`

## 面向抓取入库的推荐分层

如果项目目标是“从网络抓卡片资料并收入信息库”，建议把后续实现按下面四层来组织。

### 第 1 层：索引层

职责：维护“要抓谁”的清单。

建议归属：

- 继续由 [apps/api/data.py](apps/api/data.py) 管理基础读写
- 后续可新增 `apps/api/models.py` 或 `apps/api/repository.py`

输出：

- 卡牌基础索引
- 任务入口列表
- 复用关系

### 第 2 层：抓取层

职责：从 wiki、官网、图片站等来源拉取原始资料。

建议落位：

- `apps/crawler/registry.py`：登记有哪些抓取源
- `apps/crawler/wiki.py`：wiki 抓取器
- `apps/crawler/official.py`：官网抓取器
- `apps/crawler/downloader.py`：统一下载 HTML、图片等原始资源

输出：

- `data/raw/` 下的原始 HTML、图片、接口响应

### 第 3 层：解析入库层

职责：把原始网页或图片元数据转换成统一结构。

建议落位：

- `apps/worker/parse_card.py`：单卡解析
- `apps/worker/build_dataset.py`：批量归档与汇总
- `data/db/`：结构化结果，例如 JSON、SQLite、Parquet 之类

输出：

- 标准化后的卡牌详情
- 可检索的数据表
- 可供 API 或页面消费的最终数据

### 第 4 层：服务与管理层

职责：让人或程序消费数据，并观察同步过程。

建议落位：

- `apps/api/`：提供查卡、查状态、触发同步
- `apps/web/`：简单查看页面
- `apps/admin/`：同步面板、失败重试、进度查看

输出：

- 查询接口
- 管理界面
- 同步监控

## 推荐数据流

按当前仓库目标，最稳妥的数据流建议是：

1. 先维护 [data/card_download_infos.json](data/card_download_infos.json) 作为卡牌入口清单。
2. 根据入口清单去抓 wiki/官网页面，原始内容存入 `data/raw/`。
3. 记录每张卡当前抓取到了哪一步，状态写回 [data/card_download_state.json](data/card_download_state.json)。
4. 将原始内容解析成统一结构，输出到 `data/db/`。
5. 最后由 [apps/api/data.py](apps/api/data.py) 或后续 API 模块读取这些结构化结果，提供查询或管理能力。

这个流程的关键价值是把“抓到了什么”和“解析出了什么”拆开。后面即使网页结构变化，也不会把整个系统一起拖坏。

## 最小可执行路线

如果目标是尽快做出第一条可跑通的链路，建议按下面顺序推进。

### 第一步：先补齐本地数据读写基础

优先完成 [apps/api/data.py](apps/api/data.py) 里还没实现的部分：

- `_load_card_download_infos()`
- `_normalize_required_text()`
- `add_card_download_info()`
- `update_card_download_info()`

这一步的目标不是“做好所有 API”，而是先让本地 JSON 的读取、校验、写回变稳定。

### 第二步：先做一个来源的最小抓取闭环

优先只做 wiki，不要一开始同时做官网。

原因：

- [data/card_download_infos.json](data/card_download_infos.json) 已经有 `wiki_url`
- 单来源更容易形成“入口清单 -> 下载 -> 记录状态”的闭环
- 后面再把官网作为第二个抓取源接进去

### 第三步：先落原始文件，再做解析

不要上来就“边下载边抽字段边入最终库”。建议分两步：

1. 把 HTML 和图片先保存到 `data/raw/`
2. 再由解析任务把 `data/raw/` 转成 `data/db/`

这样后面调试网页结构变化时，能直接重复解析，不用反复联网。

### 第四步：最后再补服务层

API、页面、AI 查询都应建立在结构化结果稳定之后。

否则会很容易出现：

- 抓取逻辑一变，页面就坏
- 数据还没稳定，接口定义先反复变化
- AI 层接入得太早，导致排错成本升高

## 第一批建议新增的文件

为了把事情推进起来，第一批最值得新增的是下面这些文件：

- `apps/crawler/wiki.py`：根据 `wiki_url` 下载单卡原始页面
- `apps/crawler/downloader.py`：统一下载器，处理请求、重试、文件保存
- `apps/worker/parse_card.py`：把单张卡的原始页面转成结构化结果
- `apps/api/data.py`：补全本地 JSON 读写和状态更新逻辑

如果只允许先做一个最小批次，那就先做：

1. `apps/api/data.py`
2. `apps/crawler/wiki.py`
3. `apps/worker/parse_card.py`

## 当前风险与缺口

现在最需要注意的不是“技术选型”，而是边界还没有完全定死。

### 关键缺口

- 还没有定义“最终入库的卡牌详情字段”。
- 还没有决定 `data/db/` 最终是 JSON、SQLite 还是别的格式。
- 还没有定义抓取失败、重试、跳过复用卡的规则。
- 还没有区分“索引来源更新”和“详情页面内容更新”。

### 推荐先定下来的约束

- `card_download_infos.json` 只负责“抓谁”
- `card_download_state.json` 只负责“抓到了哪一步”
- `data/raw/` 只放原始文件
- `data/db/` 只放结构化结果

这四条一旦定下来，后面扩官网、扩图片、扩多来源时会轻松很多。

## 下一步建议

如果按“先能跑起来，再逐步扩”的思路，最推荐的下一步不是直接写页面，而是：

1. 补齐 [apps/api/data.py](apps/api/data.py) 的 JSON 读写能力。
2. 定义一版“单卡结构化结果”的字段草案。
3. 做 wiki 单卡页面下载器，把文件落到 `data/raw/`。

等这三步完成，这个项目就从“想法和目录骨架”进入“真正可迭代的抓取工程”了。
