from dataclasses import dataclass
from typing import Callable, TypeVar, Sequence, Mapping
from urllib.parse import urljoin


# 这个模块只负责“官网原始数据的结构化表达”。
# 当前先覆盖两层：
# 1. `api/base` 里各张字典表的解析结果
# 2. `general` 主表原始行，以及后续准备解码后的目标结构
#
# 这样后面的抓取流程可以稳定分成：
# 下载 base_data -> 构建字典 -> 解析 general -> 再做落库

# 官网 datalist 的 general 主表一行固定有 26 个字段。
# 这里先把字段名固化下来，后面解析原始数组时就不会散落魔法下标。
OFFICIAL_GENERAL_FIELD_NAMES: tuple[str, ...] = (
    "code",
    "ds_code",
    "face_code",
    "name",
    "kana",
    "color_idx",
    "period_idx",
    "appear_num",
    "appear_suffix",
    "appear_filter_idx",
    "index_initial_idx",
    "card_type_idx",
    "card_number",
    "cost_idx",
    "rarity_idx",
    "unit_type_idx",
    "personal_idx",
    "strong",
    "intelligence",
    "skill_0",
    "skill_1",
    "skill_2",
    "strat_idx",
    "illust_idx",
    "cv_idx",
    "appear_pattern_idx",
)

OFFICIAL_BASE_URL = "https://eiketsu-taisen.net/"
OFFICIAL_DATALIST_URL = "https://eiketsu-taisen.net/datalist/"


@dataclass(frozen=True)
class OfficialCodeNameEntry:
    code: str
    name: str


@dataclass(frozen=True)
class OfficialCodeNameShortNameEntry:
    code: str
    name: str
    short_name: str


@dataclass(frozen=True)
class OfficialColorEntry:
    code: str
    name: str
    red: int
    green: int
    blue: int


@dataclass(frozen=True)
class OfficialCostEntry:
    code: str
    name: str
    value: int


@dataclass(frozen=True)
class OfficialSkillEntry:
    code: str
    name: str
    short_name: str
    caption: str
    by_cost: bool


@dataclass(frozen=True)
class OfficialStratEntry:
    code: str
    name: str
    kana: str
    mp: int
    caption: str
    category_idx_list: tuple[int, ...]
    range_idx: int
    time_idx: int


@dataclass(frozen=True)
class OfficialIllustratorEntry:
    code: str
    name: str
    view_idx: int


@dataclass(frozen=True)
class OfficialCvEntry:
    code: str
    name: str


@dataclass(frozen=True)
class OfficialPathEntry:
    code: str
    path: str
    suffix: str


@dataclass(frozen=True)
class OfficialWayToGetEntry:
    name: str
    help: str


@dataclass(frozen=True)
class OfficialAppearPatternSourceEntry:
    start: str
    end: str
    way_to_get_idx: int
    url: str


@dataclass(frozen=True)
class OfficialLookupTables:
    # 这里集中保存 `general` 主表解码时会直接查到的字典。
    # key 基本保持官网原始索引，避免在“下载 -> 解码”之间再引入额外映射层。
    color: dict[int, OfficialColorEntry]
    period: dict[int, OfficialCodeNameEntry]
    general_appear_filter_group: dict[int, OfficialCodeNameEntry]
    index_initial: dict[int, str]
    card_type: dict[int, OfficialCodeNameShortNameEntry]
    cost: dict[int, OfficialCostEntry]
    rarity: dict[int, OfficialCodeNameShortNameEntry]
    unit_type: dict[int, OfficialCodeNameEntry]
    skill: dict[int, OfficialSkillEntry]
    strat: dict[int, OfficialStratEntry]
    strat_category: dict[int, OfficialCodeNameEntry]
    strat_time: dict[int, str]
    strat_range: dict[int, str]
    illust: dict[int, OfficialIllustratorEntry]
    cv: dict[int, OfficialCvEntry]
    appear_pattern: dict[int, OfficialAppearPatternSourceEntry]
    way_to_get: dict[int, OfficialWayToGetEntry]
    path: dict[str, OfficialPathEntry]

    def build_card_code(self, raw_row: "OfficialGeneralRawRow") -> str:
        # 官网不会直接给 `蒼001` 这种完整卡号，需要用前缀表和编号自己拼。
        return f"{self.index_initial[raw_row.index_initial_idx]}{raw_row.card_number:03d}"


@dataclass(frozen=True)
class OfficialImageKeys:
    # 三种图片资源各自有独立 key，真正的 URL 还要再结合 path 表去拼。
    card_small_code: str
    card_ds_code: str
    card_face_code: str


@dataclass(frozen=True)
class OfficialAppearPattern:
    # 这是把 appearPattern 和 wayToGet 解开后，更适合业务使用的一层结构。
    start: str
    end: str
    way: str
    url: str


@dataclass(frozen=True)
class OfficialGeneralRawRow:
    # 三个资源键不是展示字段，而是图片资源定位键。
    code: str
    ds_code: str
    face_code: str

    # 基础名称
    name: str
    kana: str

    # 这一组字段都需要再去别的表里做索引解码。
    color_idx: int
    period_idx: int
    appear_num: int
    appear_suffix: str
    appear_filter_idx: int
    index_initial_idx: int
    card_type_idx: int
    card_number: int
    cost_idx: int
    rarity_idx: int
    unit_type_idx: int
    personal_idx: int

    # 这一组是可以直接使用的数值字段。
    strong: int
    intelligence: int

    # 官方把额外特技拆成 3 个槽位，未使用时为 -1。
    skill_0: int
    skill_1: int
    skill_2: int
    strat_idx: int
    illust_idx: int
    cv_idx: int
    appear_pattern_idx: tuple[int, ...]

    @property
    def extra_skill_indexes(self) -> tuple[int, ...]:
        # 官网用 -1 表示这个技能槽未启用，这里顺手过滤掉，方便后续直接遍历。
        return tuple(
            skill_idx
            for skill_idx in (self.skill_0, self.skill_1, self.skill_2)
            if skill_idx >= 0
        )


@dataclass(frozen=True)
class OfficialGeneralDecodedRow:
    # 这一层不是官网原始格式，而是我们后续更适合检索、比对和入库的目标结构。
    card_code: str
    reuse_code: str
    name: str
    kana: str
    faction: str
    period: str
    appear: str
    card_type: str
    cost_label: str
    cost_value: int
    rarity: str
    unit_type: str
    strength: int
    intelligence: int
    personal_skill: str | None
    extra_skills: tuple[str, ...]
    strat_name: str
    strat_kana: str
    strat_mp: int
    strat_caption: str
    strat_categories: tuple[str, ...]
    strat_time_label: str | None
    strat_range_code: str | None
    strat_range_url: str | None
    illustrator: str
    cv: str
    appear_patterns: tuple[OfficialAppearPattern, ...]
    image_keys: OfficialImageKeys


def parse_official_general_raw_row(values: Sequence[str]) -> OfficialGeneralRawRow:
    # `general` 是定长压缩数组，先在入口校验字段数，避免后面静默错位。
    if len(values) != len(OFFICIAL_GENERAL_FIELD_NAMES):
        raise ValueError(
            "官网 general 行字段数不匹配，"
            f"期望 {len(OFFICIAL_GENERAL_FIELD_NAMES)} 个，实际 {len(values)} 个"
        )

    return OfficialGeneralRawRow(
        code=values[0],
        ds_code=values[1],
        face_code=values[2],
        name=values[3],
        kana=values[4],
        color_idx=int(values[5]),
        period_idx=int(values[6]),
        appear_num=int(values[7]),
        appear_suffix=values[8],
        appear_filter_idx=int(values[9]),
        index_initial_idx=int(values[10]),
        card_type_idx=int(values[11]),
        card_number=int(values[12]),
        cost_idx=int(values[13]),
        rarity_idx=int(values[14]),
        unit_type_idx=int(values[15]),
        personal_idx=int(values[16]),
        strong=int(values[17]),
        intelligence=int(values[18]),
        skill_0=int(values[19]),
        skill_1=int(values[20]),
        skill_2=int(values[21]),
        strat_idx=int(values[22]),
        illust_idx=int(values[23]),
        cv_idx=int(values[24]),
        appear_pattern_idx=_parse_int_array(values[25]),
    )


def build_official_lookup_tables(
    base_data: Mapping[str, Sequence[str]],
) -> OfficialLookupTables:
    # 这里先把官网 base_data 中和武将主表直接相关的字典一次性建好。
    # 后面解码单张卡时，就不需要到处 scattered 地 split / int / 查表。
    return OfficialLookupTables(
        color=_build_index_lookup(base_data["color"], parse_official_color_entry),
        period=_build_index_lookup(base_data["period"], parse_official_code_name_entry),
        general_appear_filter_group=_build_index_lookup(
            base_data["generalAppearFilterGroup"],
            parse_official_code_name_entry,
        ),
        index_initial={
            index: value
            for index, value in enumerate(base_data["indexInitial"])
        },
        card_type=_build_index_lookup(
            base_data["cardType"],
            parse_official_code_name_short_name_entry,
        ),
        cost=_build_index_lookup(base_data["cost"], parse_official_cost_entry),
        rarity=_build_index_lookup(
            base_data["generalRarity"],
            parse_official_code_name_short_name_entry,
        ),
        unit_type=_build_index_lookup(
            base_data["unitType"],
            parse_official_code_name_entry,
        ),
        skill=_build_index_lookup(base_data["skill"], parse_official_skill_entry),
        strat=_build_index_lookup(base_data["strat"], parse_official_strat_entry),
        strat_category=_build_index_lookup(
            base_data.get("stratCategory", ()),
            parse_official_code_name_entry,
        ),
        strat_time=_build_simple_index_lookup(base_data.get("stratTime", ())),
        strat_range=_build_simple_index_lookup(base_data.get("stratRange", ())),
        illust=_build_index_lookup(
            base_data["illust"],
            parse_official_illustrator_entry,
        ),
        cv=_build_index_lookup(base_data["cv"], parse_official_cv_entry),
        appear_pattern=_build_index_lookup(
            base_data["appearPattern"],
            parse_official_appear_pattern_source_entry,
        ),
        way_to_get=_build_index_lookup(
            base_data["wayToGet"],
            parse_official_way_to_get_entry,
        ),
        path=_build_path_lookup(base_data["path"]),
    )


def parse_official_general_rows(
    base_data: Mapping[str, Sequence[str]],
) -> tuple[OfficialGeneralRawRow, ...]:
    return tuple(
        parse_official_general_raw_row(row.split(","))
        for row in base_data["general"]
    )


def decode_official_general_row(
    raw_row: OfficialGeneralRawRow,
    lookup: OfficialLookupTables,
) -> OfficialGeneralDecodedRow:
    cost_entry = lookup.cost[raw_row.cost_idx]
    strat_entry = lookup.strat[raw_row.strat_idx]
    strat_range_code = lookup.strat_range.get(strat_entry.range_idx)

    return OfficialGeneralDecodedRow(
        card_code=lookup.build_card_code(raw_row),
        reuse_code=f"official_personal:{raw_row.personal_idx}",
        name=raw_row.name,
        kana=raw_row.kana,
        faction=lookup.color[raw_row.color_idx].name,
        period=lookup.period[raw_row.period_idx].name,
        appear=_build_appear_label(raw_row.appear_num, raw_row.appear_suffix),
        card_type=lookup.card_type[raw_row.card_type_idx].name,
        cost_label=cost_entry.name,
        cost_value=cost_entry.value,
        rarity=lookup.rarity[raw_row.rarity_idx].name,
        unit_type=lookup.unit_type[raw_row.unit_type_idx].name,
        strength=raw_row.strong,
        intelligence=raw_row.intelligence,
        # 实测官网前端会把 personal_idx 用在“同人物/统一本体”的校验里，
        # 它不是 skill 表索引，因此这里不再把它错误解读成特技。
        personal_skill=None,
        extra_skills=tuple(
            lookup.skill[skill_idx].name
            for skill_idx in raw_row.extra_skill_indexes
        ),
        strat_name=strat_entry.name,
        strat_kana=strat_entry.kana,
        strat_mp=strat_entry.mp,
        strat_caption=strat_entry.caption,
        strat_categories=tuple(
            lookup.strat_category[category_idx].name
            for category_idx in strat_entry.category_idx_list
            if category_idx in lookup.strat_category
        ),
        strat_time_label=lookup.strat_time.get(strat_entry.time_idx),
        strat_range_code=strat_range_code,
        strat_range_url=build_official_strat_range_url(lookup, strat_range_code),
        illustrator=lookup.illust[raw_row.illust_idx].name,
        cv=lookup.cv[raw_row.cv_idx].name,
        appear_patterns=decode_official_appear_patterns(raw_row, lookup),
        image_keys=OfficialImageKeys(
            card_small_code=raw_row.code,
            card_ds_code=raw_row.ds_code,
            card_face_code=raw_row.face_code,
        ),
    )


def decode_official_base_data(
    base_data: Mapping[str, Sequence[str]],
) -> tuple[OfficialGeneralDecodedRow, ...]:
    lookup = build_official_lookup_tables(base_data)
    return tuple(
        decode_official_general_row(raw_row, lookup)
        for raw_row in parse_official_general_rows(base_data)
    )


def decode_official_appear_patterns(
    raw_row: OfficialGeneralRawRow,
    lookup: OfficialLookupTables,
) -> tuple[OfficialAppearPattern, ...]:
    patterns: list[OfficialAppearPattern] = []
    for pattern_idx in raw_row.appear_pattern_idx:
        pattern_entry = lookup.appear_pattern[pattern_idx]
        way_entry = lookup.way_to_get[pattern_entry.way_to_get_idx]
        patterns.append(
            OfficialAppearPattern(
                start=pattern_entry.start,
                end=pattern_entry.end,
                way=way_entry.name,
                url=pattern_entry.url,
            )
        )
    return tuple(patterns)


def build_official_detail_url(raw_row: OfficialGeneralRawRow) -> str:
    return f"{OFFICIAL_DATALIST_URL}?v=general&s=general&c={raw_row.code}"


def build_official_image_urls(
    raw_row: OfficialGeneralRawRow,
    lookup: OfficialLookupTables,
) -> dict[str, str]:
    # 官网图片地址由 path 表模板和三种资源 key 拼出。
    return {
        "card_small": _build_official_image_url(
            lookup,
            path_code="card_small",
            asset_code=raw_row.code,
        ),
        "card_ds": _build_official_image_url(
            lookup,
            path_code="card_ds",
            asset_code=raw_row.ds_code,
        ),
        "card_face": _build_official_image_url(
            lookup,
            path_code="card_face",
            asset_code=raw_row.face_code,
        ),
    }


def build_official_strat_range_url(
    lookup: OfficialLookupTables,
    range_code: str | None,
) -> str | None:
    # 计略范围图不是每张卡都一定能安全拼出，这里用 None 表示缺失即可。
    if not range_code or "strat_range" not in lookup.path:
        return None
    return _build_official_image_url(
        lookup,
        path_code="strat_range",
        asset_code=range_code,
    )


def parse_official_code_name_entry(values: Sequence[str]) -> OfficialCodeNameEntry:
    _ensure_row_length(values, 2, "code_name")
    return OfficialCodeNameEntry(code=values[0], name=values[1])


def parse_official_code_name_short_name_entry(
    values: Sequence[str],
) -> OfficialCodeNameShortNameEntry:
    _ensure_row_length(values, 3, "code_name_short_name")
    return OfficialCodeNameShortNameEntry(
        code=values[0],
        name=values[1],
        short_name=values[2],
    )


def parse_official_color_entry(values: Sequence[str]) -> OfficialColorEntry:
    _ensure_row_length(values, 5, "color")
    return OfficialColorEntry(
        code=values[0],
        name=values[1],
        red=int(values[2]),
        green=int(values[3]),
        blue=int(values[4]),
    )


def parse_official_cost_entry(values: Sequence[str]) -> OfficialCostEntry:
    _ensure_row_length(values, 3, "cost")
    return OfficialCostEntry(
        code=values[0],
        name=values[1],
        value=int(values[2]),
    )


def parse_official_skill_entry(values: Sequence[str]) -> OfficialSkillEntry:
    _ensure_row_length(values, 5, "skill")
    return OfficialSkillEntry(
        code=values[0],
        name=values[1],
        short_name=values[2],
        caption=values[3],
        by_cost=bool(int(values[4])),
    )


def parse_official_strat_entry(values: Sequence[str]) -> OfficialStratEntry:
    _ensure_row_length(values, 8, "strat")
    return OfficialStratEntry(
        code=values[0],
        name=values[1],
        kana=values[2],
        mp=int(values[3]),
        caption=values[4],
        category_idx_list=_parse_int_array(values[5]),
        range_idx=int(values[6]),
        time_idx=int(values[7]),
    )


def parse_official_illustrator_entry(
    values: Sequence[str],
) -> OfficialIllustratorEntry:
    _ensure_row_length(values, 3, "illust")
    return OfficialIllustratorEntry(
        code=values[0],
        name=values[1],
        view_idx=int(values[2]),
    )


def parse_official_cv_entry(values: Sequence[str]) -> OfficialCvEntry:
    _ensure_row_length(values, 2, "cv")
    return OfficialCvEntry(code=values[0], name=values[1])


def parse_official_path_entry(values: Sequence[str]) -> OfficialPathEntry:
    _ensure_row_length(values, 3, "path")
    return OfficialPathEntry(code=values[0], path=values[1], suffix=values[2])


def parse_official_way_to_get_entry(
    values: Sequence[str],
) -> OfficialWayToGetEntry:
    _ensure_row_length(values, 2, "wayToGet")
    return OfficialWayToGetEntry(name=values[0], help=values[1])


def parse_official_appear_pattern_source_entry(
    values: Sequence[str],
) -> OfficialAppearPatternSourceEntry:
    _ensure_row_length(values, 4, "appearPattern")
    return OfficialAppearPatternSourceEntry(
        start=values[0],
        end=values[1],
        way_to_get_idx=int(values[2]),
        url=values[3],
    )


def _parse_int_array(raw_value: str) -> tuple[int, ...]:
    # 官网会把多值索引压成 `1:3:7` 这种格式；空字符串则表示没有任何关联项。
    if not raw_value:
        return ()

    return tuple(int(part) for part in raw_value.split(":") if part)


def _lookup_skill_name(
    lookup: OfficialLookupTables,
    skill_idx: int,
) -> str:
    if skill_idx < 0:
        return ""
    return lookup.skill[skill_idx].name


def _build_appear_label(appear_num: int, appear_suffix: str) -> str:
    if appear_suffix:
        return f"第{appear_num}弾-{appear_suffix}"
    return f"第{appear_num}弾"


def _build_official_image_url(
    lookup: OfficialLookupTables,
    path_code: str,
    asset_code: str,
) -> str:
    path_entry = lookup.path[path_code]
    return urljoin(
        OFFICIAL_BASE_URL,
        f"{path_entry.path}{asset_code}{path_entry.suffix}",
    )


T = TypeVar("T")


def _build_index_lookup(
    rows: Sequence[str],
    parser: Callable[[Sequence[str]], T],
) -> dict[int, T]:
    # 大多数字典表都还是“按官网原顺序排列”的数组，这里统一转成索引字典。
    return {
        index: parser(row.split(","))
        for index, row in enumerate(rows)
    }


def _build_simple_index_lookup(rows: Sequence[str]) -> dict[int, str]:
    return {
        index: row
        for index, row in enumerate(rows)
    }


def _build_path_lookup(rows: Sequence[str]) -> dict[str, OfficialPathEntry]:
    # path 表更适合按 code 查，例如 `card_ds`、`card_face`，所以这里改成字符串 key。
    items = [
        parse_official_path_entry(row.split(","))
        for row in rows
    ]
    return {item.code: item for item in items}


def _ensure_row_length(
    values: Sequence[str],
    expected_length: int,
    table_name: str,
) -> None:
    # 官网这批表都是“固定字段数”的压缩行，长度不对通常就意味着表结构变了。
    if len(values) != expected_length:
        raise ValueError(
            f"官网 {table_name} 行字段数不匹配，"
            f"期望 {expected_length} 个，实际 {len(values)} 个"
        )
