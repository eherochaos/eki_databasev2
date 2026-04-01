# 官网卡片说明

## 先说结论

官网不是“每张卡一个接口”，而是前端先从一个总接口把整包数据拉下来，再在浏览器里自己拼列表页和详情页。

你可以把它理解成：

```text
api/base
  ├─ general        武将主表
  ├─ strat          计略字典表
  ├─ skill          特技字典表
  ├─ color          势力字典表
  ├─ period         时代字典表
  ├─ cost           费用字典表
  ├─ generalRarity  稀有度字典表
  ├─ unitType       兵种字典表
  ├─ illust         画师字典表
  ├─ cv             声优字典表
  ├─ appearPattern  入手方式时间表
  ├─ wayToGet       入手方式名称表
  └─ path           图片路径模板表
```

所以真正的核心只有一句话：

- `general` 是主表
- 其他大部分表都是给 `general` 解码用的

## 数据入口

- 页面入口：[https://eiketsu-taisen.net/datalist/](https://eiketsu-taisen.net/datalist/)
- 总数据入口：[https://eiketsu-taisen.net/datalist/api/base](https://eiketsu-taisen.net/datalist/api/base)
- 前端字段定义：[https://eiketsu-taisen.net/js/datalist.js?251217a](https://eiketsu-taisen.net/js/datalist.js?251217a)
- 前端展示模板：[https://eiketsu-taisen.net/js/datalist_template.js?251217a](https://eiketsu-taisen.net/js/datalist_template.js?251217a)

## 当前官网里最重要的几张表

下面这些是“武将卡”最核心的表。

| 表名 | 作用 | 实查数量 |
|---|---|---:|
| `general` | 武将卡主表 | 1272 |
| `strat` | 计略表 | 1173 |
| `skill` | 特技表 | 15 |
| `color` | 势力表 | 7 |
| `period` | 时代表 | 7 |
| `indexInitial` | 卡号前缀表 | 10 |
| `cardType` | 卡牌类型表 | 4 |
| `cost` | 费用表 | 7 |
| `generalRarity` | 稀有度表 | 4 |
| `unitType` | 兵种表 | 5 |
| `illust` | 画师表 | 257 |
| `cv` | 声优表 | 176 |
| `appearPattern` | 入手方式时间表 | 171 |
| `wayToGet` | 入手方式名称表 | 17 |
| `path` | 图片 URL 模板表 | 37 |

## 先看 `general`

`general` 就是武将卡主表。

但它不是这种结构：

```json
{
  "name": "池内蔵太",
  "faction": "蒼"
}
```

它实际上是这种“压缩数组”：

```json
[
  "4d27103773c758a36e53523310ccf7bd",
  "c585d5b0e770d32f2396e3d946aee6b6",
  "18d67e58121f3f8412a54d0df60986af",
  "池内蔵太",
  "いけくらた",
  "0",
  "1",
  "1",
  "1",
  "0",
  "1",
  "0",
  "1",
  "0",
  "0",
  "3",
  "1",
  "3",
  "1",
  "4",
  "-1",
  "-1",
  "1",
  "133",
  "28",
  "1:3"
]
```

前端知道这个数组每一格是什么意思，所以才能把它显示成人能看的卡片。

## `general` 字段顺序

`general` 一行固定 26 个字段，顺序如下：

```text
code
ds_code
face_code
name
kana
color_idx
period_idx
appear_num
appear_suffix
appear_filter_idx
index_initial_idx
card_type_idx
card_number
cost_idx
rarity_idx
unit_type_idx
personal_idx
strong
intelligence
skill_0
skill_1
skill_2
strat_idx
illust_idx
cv_idx
appear_pattern_idx
```

## 这 26 个字段里，哪些能直接看

### 直接能看懂的字段

- `name`
- `kana`
- `appear_num`
- `appear_suffix`
- `card_number`
- `strong`
- `intelligence`

这些字段不需要查别的表。

### 资源键字段

- `code`
- `ds_code`
- `face_code`

这三个字段不是展示文案，而是图片资源主键。

### 外键字段

- `color_idx`
- `period_idx`
- `appear_filter_idx`
- `index_initial_idx`
- `card_type_idx`
- `cost_idx`
- `rarity_idx`
- `unit_type_idx`
- `personal_idx`
- `strat_idx`
- `illust_idx`
- `cv_idx`

这些字段本身没法直接看，必须去别的表里查。

### 多值字段

- `skill_0`
- `skill_1`
- `skill_2`
- `appear_pattern_idx`

其中：

- `skill_0~2` 是三个额外特技槽，没值时就是 `-1`
- `appear_pattern_idx` 不是单个数字，而是类似 `1:3` 这种多值索引

## 其他表到底在干嘛

### `color`

它就是势力字典表。

比如：

```text
0 -> 蒼
1 -> 緋
2 -> 碧
3 -> 玄
4 -> 紫
5 -> 琥
6 -> 黄
```

### `period`

它就是时代表。

比如：

```text
0 -> 戦国
1 -> 江戸･幕末
2 -> 三国志
3 -> 平安
4 -> 中世
5 -> 春秋戦国
6 -> 特殊
```

### `indexInitial`

它是卡号前缀表。

比如：

```text
0 -> ST
1 -> 蒼
2 -> 緋
3 -> 碧
4 -> 玄
5 -> 紫
6 -> 琥
7 -> 黄
8 -> EX
9 -> PL
```

这张表非常重要，因为官网显示的 `蒼001`、`ST001`、`EX059` 都是靠它拼出来的。

### `cardType`

它表示卡牌类型。

现在官网里有：

```text
通常
EX
PL
スターター
```

### `cost`

它表示费用。

官网里这张表是：

```text
1.0
1.5
2.0
2.5
3.0
3.5
4.0
```

同时还带一个整数值，比如 `1.0 -> 10`，`1.5 -> 15`。  
这个值更适合程序排序和计算。

### `generalRarity`

它表示稀有度：

```text
ノーマル
レア
スーパーレア
英傑レア
```

### `unitType`

它表示兵种：

```text
騎兵
槍兵
弓兵
剣豪
鉄砲隊
```

### `skill`

它表示特技。

比如：

```text
伏兵
防柵
復活
忍
気合
狙撃
昂揚
技巧
先陣
```

这里要注意一件事：

- `personal_idx` 指向的也是这张表
- `skill_0~2` 指向的也是这张表

也就是说，官网把“主特技”和“额外特技”都放在 `skill` 里，只是字段位置不同。

### `strat`

它表示计略。

一条 `strat` 记录大致长这样：

```text
指揮, しき, 5, 味方の武力が上がる
```

也就是至少包含：

- 计略名
- 读音
- 士气
- 简短说明

### `illust`

它表示画师名。

### `cv`

它表示声优名。

### `appearPattern` + `wayToGet`

这两张表是一起用的。

`appearPattern` 记录：

- 开始时间
- 结束时间
- 入手方式索引
- 相关 URL

`wayToGet` 记录“入手方式名称”。

所以：

```text
appear_pattern_idx -> appearPattern -> wayToGet
```

这是两跳关系。

## 一张卡到底是怎么拼出来的

拿 `池内蔵太` 这张卡举例。

它在 `general` 里有这些关键字段：

```text
name = 池内蔵太
kana = いけくらた
color_idx = 0
period_idx = 1
index_initial_idx = 1
card_number = 1
card_type_idx = 0
cost_idx = 0
rarity_idx = 0
unit_type_idx = 3
personal_idx = 1
skill_0 = 4
strat_idx = 1
illust_idx = 133
cv_idx = 28
appear_pattern_idx = 1:3
```

前端会这样解：

- `color_idx = 0` -> `蒼`
- `period_idx = 1` -> `江戸･幕末`
- `index_initial_idx = 1` + `card_number = 1` -> `蒼001`
- `card_type_idx = 0` -> `通常`
- `cost_idx = 0` -> `1.0`
- `rarity_idx = 0` -> `ノーマル`
- `unit_type_idx = 3` -> `剣豪`
- `personal_idx = 1` -> `防柵`
- `skill_0 = 4` -> `気合`
- `strat_idx = 1` -> `気合戦法`
- `illust_idx = 133` -> `チーコ`
- `cv_idx = 28` -> `榎木淳弥`
- `appear_pattern_idx = 1:3` -> 两条入手记录

所以最后页面上看到的，其实不是一张“天然完整”的卡对象，而是：

```text
general 主行
  + 多张字典表查值
  + 前端拼接规则
  = 页面上的官网卡片
```

## `card_code` 是怎么来的

官网没有单独给你 `蒼001` 这个字段。

它是前端自己拼的：

```text
card_code = indexInitial[index_initial_idx] + card_number(补齐3位)
```

也就是：

- `蒼` + `001` = `蒼001`
- `ST` + `001` = `ST001`
- `EX` + `059` = `EX059`

## 图片是怎么来的

图片也不是一条卡记录里直接给 URL。

它要用：

- `path`
- `code`
- `ds_code`
- `face_code`

组合出来。

对应关系是：

```text
card_small -> code
card_ds    -> ds_code
card_face  -> face_code
```

这意味着官网图片更适合“按模板下载”，不适合靠页面截图。

## 如果只想抓“官网武将卡”，你该记什么

如果我们只谈官网武将卡，不谈 wiki，不谈页面展示，最应该记住的就是这 3 层：

### 第 1 层：原始总包

- `api/base`

### 第 2 层：主表

- `general`

### 第 3 层：解码字典

- `color`
- `period`
- `indexInitial`
- `cardType`
- `cost`
- `generalRarity`
- `unitType`
- `skill`
- `strat`
- `illust`
- `cv`
- `appearPattern`
- `wayToGet`
- `path`

## 目前仓库里的对应位置

这次我把这份说明整合到了：

- [official-card.md](official-card.md)

Python 侧的结构草稿还在：

- [apps/api/official_models.py](apps/api/official_models.py)

当前已经有一个可直接使用的字典入口：

- `build_official_lookup_tables(base_data)`

它会先把 `color / period / cardType / cost / generalRarity / unitType / skill / strat / illust / cv / appearPattern / wayToGet / path` 这些表整理成可按索引或代码查值的字典。

如果后面你要开始落抓取代码，最自然的顺序会是：

1. 先把 `api/base` 下载下来
2. 先调用 `build_official_lookup_tables(base_data)` 构建字典
3. 再逐步把 `general` 里的索引字段解码
