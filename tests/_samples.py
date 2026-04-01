from __future__ import annotations

import json

from apps.crawler.wiki import WIKI_INDEX_URL


def build_official_base_data(
    *,
    name: str = "池内蔵太",
    strength: int = 3,
    strat_caption: str = "武力が上がる",
    wiki_url: str = "https://w.atwiki.jp/eiketsu-taisen/pages/63.html",
) -> tuple[str, dict[str, list[str]]]:
    base_data = {
        "color": [
            "blue,蒼,0,0,255",
        ],
        "period": [
            "edo,江戸･幕末",
        ],
        "generalAppearFilterGroup": [
            "normal,通常",
        ],
        "indexInitial": [
            "蒼",
        ],
        "cardType": [
            "normal,通常,通常",
        ],
        "cost": [
            "1,1.0,10",
        ],
        "generalRarity": [
            "n,ノーマル,N",
        ],
        "unitType": [
            "ken,剣豪",
        ],
        "skill": [
            "fort,防柵,柵,防柵を持つ,0",
            "spirit,気合,気,気合を持つ,0",
        ],
        "strat": [
            f"strat1,気合戦法,きあいせんぽう,3,{strat_caption},0,0,0",
        ],
        "stratCategory": [
            "strengthen,強化",
        ],
        "stratTime": [
            "知力時間",
        ],
        "stratRange": [
            "range-code",
        ],
        "illust": [
            "ill1,チーコ,0",
        ],
        "cv": [
            "cv1,榎木淳弥",
        ],
        "appearPattern": [
            f"22/03/10,,0,{wiki_url}",
        ],
        "wayToGet": [
            "武将獲得,通常排出",
        ],
        "path": [
            "card_small,general/card_small/,.jpg",
            "card_ds,general/card_ds/,.jpg",
            "card_face,general/avatar/,.png",
            "strat_range,strat/range/icon/,.png",
        ],
        "general": [
            ",".join(
                [
                    "small-code",
                    "ds-code",
                    "face-code",
                    name,
                    "いけくらた",
                    "0",
                    "0",
                    "1",
                    "1",
                    "0",
                    "0",
                    "0",
                    "1",
                    "0",
                    "0",
                    "0",
                    "42",
                    str(strength),
                    "1",
                    "0",
                    "1",
                    "-1",
                    "0",
                    "0",
                    "0",
                    "0",
                ]
            ),
        ],
    }
    return json.dumps(base_data, ensure_ascii=False, sort_keys=True), base_data


def build_wiki_index_html(
    *,
    card_code: str = "蒼001",
    name: str = "池内蔵太",
    wiki_url: str = "https://w.atwiki.jp/eiketsu-taisen/pages/63.html",
) -> str:
    relative_url = wiki_url.replace("https://w.atwiki.jp", "")
    return f"""
    <html>
      <body>
        <div id="wikibody">
          <table>
            <tr>
              <th>No.</th>
              <th>勢力</th>
              <th>時代</th>
              <th>レア</th>
              <th>武将名</th>
              <th>コスト</th>
            </tr>
            <tr>
              <td>{card_code}</td>
              <td>蒼</td>
              <td>江戸･幕末</td>
              <td>ノーマル</td>
              <td><a href="{relative_url}">{name}</a></td>
              <td>1.0</td>
            </tr>
          </table>
        </div>
      </body>
    </html>
    """


def build_wiki_detail_html(
    *,
    card_code: str = "蒼001",
    name: str = "池内蔵太",
) -> str:
    return f"""
    <html>
      <body>
        <div id="wikibody">
          <h2>カードリスト &gt; 蒼 &gt; 第1弾 &gt; {card_code}_{name}</h2>
          <div>勢力 蒼\n武将名 {name}\nコスト 1.0</div>
          <blockquote>計略内容</blockquote>
          <div>武力が上がる。</div>
          <blockquote>調整履歴</blockquote>
          <table>
            <tr><td>修正Ver.</td><td>変更点</td></tr>
            <tr><td>Ver.1.0</td><td>初出</td></tr>
          </table>
          <blockquote>所感</blockquote>
          <div>扱いやすいカード。</div>
          <blockquote>解説</blockquote>
          <div>幕末の人物。</div>
          <blockquote>台詞</blockquote>
          <table>
            <tr><td>開幕</td><td>行くぞ</td></tr>
          </table>
          <blockquote>贈り物の特殊演出</blockquote>
          <div>坂本龍馬に反応する。</div>
          <div>最終更新：2026年03月29日 10:00</div>
        </div>
      </body>
    </html>
    """


def build_official_variant_base_data() -> tuple[str, dict[str, list[str]]]:
    base_data = {
        "color": [
            "red,緋,255,0,0",
        ],
        "period": [
            "sangoku,三国志",
        ],
        "generalAppearFilterGroup": [
            "normal,通常",
        ],
        "indexInitial": [
            "緋",
            "EX",
            "PL",
        ],
        "cardType": [
            "normal,通常,通常",
            "ex,EX,EX",
            "pl,PL,PL",
        ],
        "cost": [
            "25,2.5,25",
            "30,3.0,30",
        ],
        "generalRarity": [
            "er,英傑レア,ER",
            "sr,スーパーレア,SR",
        ],
        "unitType": [
            "horse,騎兵",
        ],
        "skill": [
            "ambush,伏兵,伏,伏兵を持つ,0",
            "glory,昂揚,昂,昂揚を持つ,0",
            "tech,技巧,巧,技巧を持つ,0",
            "revive,復活,復,復活を持つ,0",
        ],
        "strat": [
            "gobu,魏武の大号令,ぎぶのだいごうれい,6,緋の味方の武力が上がり、自身は効果中に撤退すると復活時間が減少する,0,0,0",
            "hasha,覇者の求心,はしゃのきゅうしん,6,緋の味方の武力が上がる。さらに対象が三国志の味方であれば、移動速度が上がる,0,0,0",
        ],
        "stratCategory": [
            "all,全体強化",
        ],
        "stratTime": [
            "知力時間",
        ],
        "stratRange": [
            "variant-range-code",
        ],
        "illust": [
            "ill1,獅子猿,0",
        ],
        "cv": [
            "cv1,服巻浩司",
        ],
        "appearPattern": [
            "22/03/10,,0,https://example.invalid/variant",
        ],
        "wayToGet": [
            "武将獲得,通常排出",
        ],
        "path": [
            "card_small,general/card_small/,.jpg",
            "card_ds,general/card_ds/,.jpg",
            "card_face,general/avatar/,.png",
            "strat_range,strat/range/icon/,.png",
        ],
        "general": [
            ",".join(
                [
                    "base-small",
                    "base-ds",
                    "base-face",
                    "曹操",
                    "そうそう",
                    "0",
                    "0",
                    "1",
                    "1",
                    "0",
                    "0",
                    "0",
                    "21",
                    "0",
                    "0",
                    "0",
                    "200",
                    "7",
                    "10",
                    "0",
                    "1",
                    "2",
                    "0",
                    "0",
                    "0",
                    "0",
                ]
            ),
            ",".join(
                [
                    "ex-small",
                    "ex-ds",
                    "ex-face",
                    "曹操",
                    "そうそう",
                    "0",
                    "0",
                    "1",
                    "1",
                    "0",
                    "1",
                    "1",
                    "13",
                    "0",
                    "0",
                    "0",
                    "200",
                    "7",
                    "10",
                    "0",
                    "1",
                    "2",
                    "0",
                    "0",
                    "0",
                    "0",
                ]
            ),
            ",".join(
                [
                    "pl-small",
                    "pl-ds",
                    "pl-face",
                    "曹操",
                    "そうそう",
                    "0",
                    "0",
                    "1",
                    "1",
                    "0",
                    "2",
                    "2",
                    "83",
                    "0",
                    "0",
                    "0",
                    "200",
                    "7",
                    "10",
                    "0",
                    "1",
                    "2",
                    "0",
                    "0",
                    "0",
                    "0",
                ]
            ),
            ",".join(
                [
                    "ex2-small",
                    "ex2-ds",
                    "ex2-face",
                    "曹操",
                    "そうそう",
                    "0",
                    "0",
                    "1",
                    "1",
                    "0",
                    "1",
                    "1",
                    "121",
                    "1",
                    "1",
                    "0",
                    "200",
                    "8",
                    "10",
                    "0",
                    "3",
                    "1",
                    "1",
                    "0",
                    "0",
                    "0",
                ]
            ),
        ],
    }
    return json.dumps(base_data, ensure_ascii=False, sort_keys=True), base_data


__all__ = [
    "WIKI_INDEX_URL",
    "build_official_base_data",
    "build_official_variant_base_data",
    "build_wiki_detail_html",
    "build_wiki_index_html",
]
