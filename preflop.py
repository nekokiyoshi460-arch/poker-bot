import json
import re
from pathlib import Path

RANKS = "AKQJT98765432"
POS_ORDER = ["UTG", "HJ", "CO", "BTN", "SB", "BB"]
RANGES_FILE = Path("ranges.json")

# 画面の検算ボックスに表示するための履歴リスト
last_lookups: list[str] = []


# ============================================================
# 1. 初期プリフロップデータ（ranges.json がないときに自動生成）
# ============================================================

DEFAULT_RFI: dict[str, dict[str, str]] = {
    "UTG": {"raise": "66+, A4s+, KTs+, QTs+, JTs, T9s, AJo+, KQo", "call": "", "size": "2.5BB"},
    "HJ":  {"raise": "55+, A2s+, K9s+, Q9s+, J9s+, T9s, 98s, ATo+, KJo+, QJo", "call": "", "size": "2.5BB"},
    "CO":  {"raise": "22+, A2s+, K6s+, Q8s+, J8s+, T8s+, 98s, 87s, 76s, 65s, A9o+, KTo+, QTo+, JTo", "call": "", "size": "2.5BB"},
    "BTN": {"raise": "22+, A2s+, K2s+, Q4s+, J6s+, T6s+, 96s+, 86s+, 75s+, 64s+, 54s, A4o+, K8o+, Q9o+, J9o+, T9o, 98o", "call": "", "size": "2.5BB"},
    "SB":  {"raise": "22+, A2s+, K2s+, Q6s+, J7s+, T7s+, 97s+, 86s+, 76s, 65s, 54s, A7o+, K9o+, Q9o+, J9o+, T9o", "call": "", "size": "3.0BB"},
}

DEFAULT_VS_RFI: dict[str, dict[str, str]] = {
    "HJ_vs_UTG":  {"raise": "JJ+, AKs, AQs, A5s, A4s, KQs, AKo", "call": "", "size": "7.5BB（相手の3倍）"},
    "CO_vs_UTG":  {"raise": "JJ+, AKs, AQs, AJs, A5s, A4s, KQs, AKo", "call": "", "size": "7.5BB（相手の3倍）"},
    "CO_vs_HJ":   {"raise": "TT+, AKs, AQs, AJs, A5s, A4s, KQs, KJs, AKo, AQo", "call": "", "size": "7.5BB（相手の3倍）"},
    "BTN_vs_UTG": {"raise": "TT+, AKs, AQs, AJs, A5s, A4s, KQs, KJs, QJs, AKo, AQo", "call": "", "size": "7.5BB（相手の3倍）"},
    "BTN_vs_HJ":  {"raise": "99+, ATs+, A5s, A4s, KJs+, QJs, JTs, AQo+", "call": "", "size": "7.5BB（相手の3倍）"},
    "BTN_vs_CO":  {"raise": "88+, A9s+, A5s, A4s, KTs+, QTs+, JTs, T9s, AJo+, KQo", "call": "", "size": "7.5BB（相手の3倍）"},
    "SB_vs_UTG":  {"raise": "TT+, AJs+, A5s, A4s, KQs, AKo, AQo", "call": "", "size": "10BB（相手の4倍）"},
    "SB_vs_HJ":   {"raise": "99+, ATs+, A5s, A4s, KJs+, QJs, AQo+", "call": "", "size": "10BB（相手の4倍）"},
    "SB_vs_CO":   {"raise": "88+, A9s+, A5s, A4s, KTs+, QTs+, JTs, AJo+, KQo", "call": "", "size": "10BB（相手の4倍）"},
    "SB_vs_BTN":  {"raise": "77+, A7s+, A2s-A5s, K9s+, Q9s+, J9s+, T9s, 98s, ATo+, KJo+, QJo", "call": "", "size": "10BB（相手の4倍）"},
    "BB_vs_UTG":  {"raise": "QQ+, AKs, AQs, A5s, A4s, KQs, AKo", "call": "22-JJ, A2s-A3s, A6s-AJs, K9s-KJs, Q9s+, J9s+, T8s+, 98s, 87s, 76s, 65s, AJo-AQo, KQo", "size": "10BB（相手の4倍）"},
    "BB_vs_HJ":   {"raise": "JJ+, AKs, AQs, A5s, A4s, KQs, KJs, AKo", "call": "22-TT, A2s-A3s, A6s-AJs, K7s-KTs, Q8s+, J8s+, T8s+, 97s+, 87s, 76s, 65s, 54s, ATo-AQo, KJo+", "size": "10BB（相手の4倍）"},
    "BB_vs_CO":   {"raise": "TT+, AJs+, A5s, A4s, KJs+, QJs, AQo+", "call": "22-99, A2s-A3s, A6s-ATs, K5s-KTs, Q7s-QTs, J7s+, T7s+, 97s+, 86s+, 75s+, 65s, 54s, A9o-AJo, KTo+, QTo+, JTo", "size": "10BB（相手の4倍）"},
    "BB_vs_BTN":  {"raise": "99+, ATs+, A5s-A3s, KTs+, QTs+, JTs, AJo+, KQo", "call": "22-88, A2s, A6s-A9s, K2s-K9s, Q4s-Q9s, J6s-J9s, T6s+, 96s+, 85s+, 75s+, 64s+, 54s, A5o-ATo, K8o-KJo, Q9o+, J9o+, T9o, 98o", "size": "10BB（相手の4倍）"},
    "BB_vs_SB":   {"raise": "88+, A9s+, A5s-A4s, KTs+, QTs+, JTs, ATo+, KQo", "call": "22-77, A2s-A3s, A6s-A8s, K2s-K9s, Q4s-Q9s, J6s-J9s, T6s+, 96s+, 85s+, 75s+, 64s+, 54s, A4o-A9o, K8o-KJo, Q8o+, J8o+, T8o+, 98o", "size": "9BB（相手の3倍）"},
}

DEFAULT_VS_3BET: dict[str, dict[str, str]] = {
    "UTG_vs_HJ":  {"raise": "KK+, AKs, AKo, A5s", "call": "TT-QQ, AQs, AJs, KQs", "size": "18BB（約2.4倍）"},
    "UTG_vs_CO":  {"raise": "KK+, AKs, AKo, A5s", "call": "TT-QQ, AQs, AJs, KQs", "size": "18BB（約2.4倍）"},
    "UTG_vs_BTN": {"raise": "KK+, AKs, AKo, A5s", "call": "TT-QQ, AQs, AJs, KQs", "size": "18BB（約2.4倍）"},
    "UTG_vs_SB":  {"raise": "QQ+, AKs, AKo, A5s", "call": "88-JJ, AQs, AJs, ATs, KQs, KJs, QJs", "size": "22BB（約2.2倍）"},
    "UTG_vs_BB":  {"raise": "QQ+, AKs, AKo, A5s", "call": "88-JJ, AQs, AJs, ATs, KQs, KJs, QJs", "size": "22BB（約2.2倍）"},
    "HJ_vs_CO":   {"raise": "QQ+, AKs, AKo, A5s", "call": "99-JJ, AQs, AJs, KQs, KJs", "size": "18BB（約2.4倍）"},
    "HJ_vs_BTN":  {"raise": "QQ+, AKs, AKo, A5s", "call": "99-JJ, AQs, AJs, KQs, KJs", "size": "18BB（約2.4倍）"},
    "HJ_vs_SB":   {"raise": "QQ+, AKs, AKo, A5s", "call": "77-JJ, AQs, AJs, ATs, KQs, KJs, QJs, JTs", "size": "22BB（約2.2倍）"},
    "HJ_vs_BB":   {"raise": "QQ+, AKs, AKo, A5s", "call": "77-JJ, AQs, AJs, ATs, KQs, KJs, QJs, JTs", "size": "22BB（約2.2倍）"},
    "CO_vs_BTN":  {"raise": "QQ+, AKs, AKo, A5s, A4s", "call": "88-JJ, ATs-AQs, KJs+, QJs, JTs, AQo", "size": "18BB（約2.4倍）"},
    "CO_vs_SB":   {"raise": "JJ+, AKs, AKo, A5s, A4s", "call": "66-TT, ATs-AQs, KTs+, QTs+, JTs, T9s, AQo", "size": "22BB（約2.2倍）"},
    "CO_vs_BB":   {"raise": "JJ+, AKs, AKo, A5s, A4s", "call": "66-TT, ATs-AQs, KTs+, QTs+, JTs, T9s, AQo", "size": "22BB（約2.2倍）"},
    "BTN_vs_SB":  {"raise": "JJ+, AQs+, AKo, A5s, A4s, KQs", "call": "55-TT, A9s-AJs, KTs-KJs, QTs+, J9s+, T9s, 98s, AQo, AJo, KQo", "size": "22BB（約2.2倍）"},
    "BTN_vs_BB":  {"raise": "JJ+, AQs+, AKo, A5s, A4s, KQs", "call": "55-TT, A9s-AJs, KTs-KJs, QTs+, J9s+, T9s, 98s, AQo, AJo, KQo", "size": "22BB（約2.2倍）"},
    "SB_vs_BB":   {"raise": "JJ+, AQs+, AKo, A5s, A4s, KQs", "call": "77-TT, ATs-AJs, KTs-KJs, QTs+, JTs, T9s, AQo", "size": "21BB（約2.3倍）"},
}

DEFAULT_VS_4BET: dict[str, dict[str, str]] = {
    "standard": {"raise": "KK+, AKs, AKo", "call": "QQ, JJ, AQs", "size": "オールイン（100BB）"},
    "late":     {"raise": "QQ+, AKs, AKo", "call": "JJ, TT, AQs, AJs, KQs", "size": "オールイン（100BB）"},
}


# ============================================================
# 2. 13x13グリッド・コンボ計算・JSON読み書きユーティリティ
# ============================================================

def get_13x13_matrix() -> list[list[str]]:
    """GTO Wizard標準の13×13ハンド配列（右上=スーテッド、左下=オフスート）を返す。"""
    matrix = []
    for r in range(13):
        row = []
        for c in range(13):
            if r == c:
                row.append(f"{RANKS[r]}{RANKS[c]}")
            elif r < c:
                row.append(f"{RANKS[r]}{RANKS[c]}s")
            else:
                row.append(f"{RANKS[c]}{RANKS[r]}o")
        matrix.append(row)
    return matrix


def expand_range(range_str: str) -> list[str]:
    """'66+, A5s+, A2s-A5s, KQo' のような文字列を個別ハンドのリストに展開する。"""
    hands: set[str] = set()
    if not range_str:
        return []

    for raw in range_str.split(","):
        t = raw.strip()
        if not t:
            continue

        if "-" in t:
            left, right = t.split("-", 1)
            if len(left) == 2 and len(right) == 2 and left[0] == left[1] and right[0] == right[1]:
                i1, i2 = RANKS.index(left[0]), RANKS.index(right[0])
                for i in range(min(i1, i2), max(i1, i2) + 1):
                    hands.add(RANKS[i] * 2)
            elif len(left) == 3 and len(right) == 3 and left[0] == right[0] and left[2] == right[2]:
                hi_char, suit = left[0], left[2]
                i1, i2 = RANKS.index(left[1]), RANKS.index(right[1])
                for i in range(min(i1, i2), max(i1, i2) + 1):
                    hands.add(f"{hi_char}{RANKS[i]}{suit}")
            continue

        if len(t) == 3 and t[0] == t[1] and t[2] == "+":
            idx = RANKS.index(t[0])
            for i in range(0, idx + 1):
                hands.add(RANKS[i] * 2)
            continue

        if len(t) == 4 and t[3] == "+" and t[2] in ("s", "o"):
            hi, lo, suit = RANKS.index(t[0]), RANKS.index(t[1]), t[2]
            for i in range(hi + 1, lo + 1):
                hands.add(f"{RANKS[hi]}{RANKS[i]}{suit}")
            continue

        if len(t) == 2 and t[0] == t[1]:
            hands.add(t)
        elif len(t) == 3 and t[2] in ("s", "o"):
            i1, i2 = RANKS.index(t[0]), RANKS.index(t[1])
            hi, lo = (t[0], t[1]) if i1 < i2 else (t[1], t[0])
            hands.add(f"{hi}{lo}{t[2]}")

    return sorted(hands)


def _build_default_data() -> dict:
    def convert(table: dict[str, dict[str, str]]) -> dict:
        out = {}
        for k, v in table.items():
            raise_list = expand_range(v.get("raise", ""))
            call_list = [h for h in expand_range(v.get("call", "")) if h not in raise_list]
            out[k] = {"raise": raise_list, "call": call_list, "size": v.get("size", "")}
        return out

    return {
        "rfi": convert(DEFAULT_RFI),
        "vs_rfi": convert(DEFAULT_VS_RFI),
        "vs_3bet": convert(DEFAULT_VS_3BET),
        "vs_4bet": convert(DEFAULT_VS_4BET),
    }


def load_ranges() -> dict:
    """ranges.json を読み込む。初回は初期データから自動作成する。"""
    if not RANGES_FILE.exists():
        data = _build_default_data()
        save_ranges(data)
        return data
    return json.loads(RANGES_FILE.read_text(encoding="utf-8"))


def save_ranges(data: dict) -> None:
    """編集したレンジデータを ranges.json に即座に保存する。"""
    RANGES_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def reset_spot_to_default(category: str, spot_key: str) -> dict:
    """特定のスポットだけを初期値に戻して保存する。"""
    data = load_ranges()
    default = _build_default_data()
    if category in default and spot_key in default[category]:
        data[category][spot_key] = default[category][spot_key]
        save_ranges(data)
    return data


def calc_range_stats(raise_list: list[str], call_list: list[str]) -> dict:
    """全1326コンボに対するレイズ・コール・フォールドの割合(%)を計算する。"""
    def combos(hand: str) -> int:
        if len(hand) == 2:
            return 6
        return 4 if hand.endswith("s") else 12

    r_combos = sum(combos(h) for h in set(raise_list))
    c_combos = sum(combos(h) for h in set(call_list) - set(raise_list))
    f_combos = 1326 - r_combos - c_combos
    return {
        "raise_pct": round(r_combos / 1326 * 100, 1),
        "call_pct": round(c_combos / 1326 * 100, 1),
        "fold_pct": round(f_combos / 1326 * 100, 1),
        "play_pct": round((r_combos + c_combos) / 1326 * 100, 1),
    }


# ============================================================
# 3. 表記の正規化＆AIから呼び出される検索関数
# ============================================================

def _normalize_pos(pos: str) -> str:
    p = pos.strip().upper()
    aliases = {
        "LJ": "UTG", "LOJACK": "UTG", "EP": "UTG",
        "MP": "HJ", "HIJACK": "HJ",
        "CUTOFF": "CO",
        "BU": "BTN", "D": "BTN", "DEALER": "BTN", "BUTTON": "BTN",
    }
    return aliases.get(p, p)


def _normalize_hand(raw_hand: str) -> str | None:
    s = raw_hand.strip().replace("10", "T").replace(" ", "").replace(",", "")

    m_cards = re.fullmatch(
        r"([AKQJT2-9])([♠♥♦♣shdc])([AKQJT2-9])([♠♥♦♣shdc])", s, re.IGNORECASE
    )
    if m_cards:
        r1, s1, r2, s2 = m_cards.groups()
        r1, r2 = r1.upper(), r2.upper()
        suit_map = {"♠": "s", "♥": "h", "♦": "d", "♣": "c"}
        s1 = suit_map.get(s1, s1.lower())
        s2 = suit_map.get(s2, s2.lower())
        if r1 == r2:
            return f"{r1}{r2}"
        hi, lo = (r1, r2) if RANKS.index(r1) < RANKS.index(r2) else (r2, r1)
        return f"{hi}{lo}{'s' if s1 == s2 else 'o'}"

    m_short = re.fullmatch(r"([AKQJT2-9])([AKQJT2-9])([so])?", s, re.IGNORECASE)
    if m_short:
        r1, r2, so = m_short.groups()
        r1, r2 = r1.upper(), r2.upper()
        if r1 == r2:
            return f"{r1}{r2}"
        hi, lo = (r1, r2) if RANKS.index(r1) < RANKS.index(r2) else (r2, r1)
        return f"{hi}{lo}{so.lower()}" if so else f"{hi}{lo}"

    return None


def _judge_in_spot(hand: str, spot: dict, raise_label: str) -> tuple[str, str]:
    if hand in set(spot.get("raise", [])):
        return raise_label, spot.get("size", "")
    if hand in set(spot.get("call", [])):
        return "コール（Call）", ""
    return "フォールド（Fold）", ""


def lookup_preflop_action(
    situation: str,
    hero_position: str,
    hand: str,
    villain_position: str = "",
) -> dict:
    """最新の ranges.json（ユーザーが13x13表で編集したデータ）から、自分のハンドの正解アクションを検索する。

    Args:
        situation: 状況の種類（"rfi" / "vs_rfi" / "vs_3bet" / "vs_4bet"）
        hero_position: 自分のポジション（"UTG", "HJ", "CO", "BTN", "SB", "BB"）
        hand: 自分の手札（例："AKs", "AJo", "77", "A♠ K♦"）
        villain_position: 相手のポジション（situationが"rfi"以外のときに指定）
    """
    data = load_ranges()  # 呼び出すたびに最新の ranges.json を読み込む
    sit = situation.strip().lower()
    hero = _normalize_pos(hero_position)
    villain = _normalize_pos(villain_position) if villain_position else ""
    norm_hand = _normalize_hand(hand)

    if hero not in POS_ORDER:
        return {"error": f"自分のポジション '{hero_position}' が無効です。UTG/HJ/CO/BTN/SB/BBで指定してください。"}
    if not norm_hand:
        return {"error": f"手札 '{hand}' を認識できませんでした。AKs、AJo、77などの形式で指定してください。"}

    if sit == "rfi":
        if hero == "BB":
            return {"action": "チェック（すでに全員フォールドならBBの勝利）", "spot": "RFI (BB)"}
        spot = data["rfi"][hero]
        raise_label = "オープンレイズ（Raise）"
        spot_desc = f"RFI / 自分:{hero}"
    elif sit == "vs_rfi":
        key = f"{hero}_vs_{villain}"
        if key not in data["vs_rfi"]:
            return {"error": f"vs_rfiの組み合わせ（{key}）は存在しません。ポジションを確認してください。"}
        spot = data["vs_rfi"][key]
        raise_label = "3bet（リレイズ）"
        spot_desc = f"vsオープン / 自分:{hero} vs 相手:{villain}"
    elif sit == "vs_3bet":
        key = f"{hero}_vs_{villain}"
        if key not in data["vs_3bet"]:
            return {"error": f"vs_3betの組み合わせ（{key}）は存在しません。ポジションを確認してください。"}
        spot = data["vs_3bet"][key]
        raise_label = "4bet（リレイズ）"
        spot_desc = f"vs 3bet / 自分:{hero} vs 相手:{villain}"
    elif sit == "vs_4bet":
        late = hero in ("CO", "BTN", "SB", "BB") and villain in ("CO", "BTN", "SB", "BB")
        spot = data["vs_4bet"]["late" if late else "standard"]
        raise_label = "5betオールイン"
        spot_desc = f"vs 4bet / 自分:{hero} vs 相手:{villain or '不明'}"
    else:
        return {"error": f"situation '{situation}' は無効です。rfi / vs_rfi / vs_3bet / vs_4bet から選んでください。"}

    # マーク指定抜け（例："AT"）の場合はスーテッド・オフスート両方判定
    if len(norm_hand) == 2 and norm_hand[0] != norm_hand[1]:
        act_s, size_s = _judge_in_spot(norm_hand + "s", spot, raise_label)
        act_o, size_o = _judge_in_spot(norm_hand + "o", spot, raise_label)
        if act_s == act_o:
            last_lookups.append(f"**[プリフロップ表(最新)]** {spot_desc} / 手札 `{norm_hand}`(s/o共通) → **{act_s}** {size_s}")
            return {
                "spot": spot_desc,
                "hand": norm_hand,
                "action": act_s,
                "recommended_size": size_s,
                "note": "同じマーク（スーテッド）でも違うマーク（オフスート）でも同じアクションになります。",
            }
        last_lookups.append(
            f"**[プリフロップ表(最新)]** {spot_desc} / 手札 `{norm_hand}` → "
            f"スーテッド:`{act_s}` / オフスート:`{act_o}`"
        )
        return {
            "spot": spot_desc,
            "hand": norm_hand,
            "suited_action": f"{act_s} {size_s}".strip(),
            "offsuit_action": f"{act_o} {size_o}".strip(),
            "note": "同じマーク（スーテッド）か違うマーク（オフスート）かで答えが変わるため、両方わかりやすく伝えること。",
        }

    action, size = _judge_in_spot(norm_hand, spot, raise_label)
    last_lookups.append(f"**[プリフロップ表(最新)]** {spot_desc} / 手札 `{norm_hand}` → **{action}** {size}")
    return {
        "spot": spot_desc,
        "hand": norm_hand,
        "action": action,
        "recommended_size": size,
        "strict_rule": (
            f"ユーザー設定レンジの絶対的な正解は『{action} {size}』です。"
            "一般的なポーカーの常識でフォールド等へ書き換えず、必ずこのactionをそのまま結論として回答してください。"
        ),
    }