import re
from collections import Counter
from itertools import combinations

RANK_MAP = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8,
    "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}
SUIT_MAP = {"♠": "s", "♥": "h", "♦": "d", "♣": "c", "s": "s", "h": "h", "d": "d", "c": "c"}
SUIT_JP = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}
RANK_JP = {v: k for k, v in RANK_MAP.items()}

POSTFLOP_ORDER = {"SB": 0, "BB": 1, "UTG": 2, "HJ": 3, "CO": 4, "BTN": 5}
ALL_DECK = [(r, s) for r in range(2, 15) for s in ("s", "h", "d", "c")]

last_analyses: list[str] = []


def _parse_cards(text: str) -> list[tuple[int, str]]:
    cleaned = text.replace("10", "T")
    matches = re.findall(r"([AKQJT2-9])\s*([♠♥♦♣shdc])", cleaned, re.IGNORECASE)
    cards = []
    for r_str, s_str in matches:
        r_val = RANK_MAP[r_str.upper()]
        s_val = SUIT_MAP[s_str.lower() if s_str in "SHDCshdc" else s_str]
        cards.append((r_val, s_val))
    return cards


def _format_card(card: tuple[int, str]) -> str:
    return f"{RANK_JP[card[0]]}{SUIT_JP[card[1]]}"


def _eval_5(cards5: tuple[tuple[int, str], ...]) -> tuple:
    ranks = sorted((c[0] for c in cards5), reverse=True)
    suits = [c[1] for c in cards5]
    is_flush = len(set(suits)) == 1

    unique_ranks = sorted(set(ranks), reverse=True)
    is_straight = False
    straight_high = 0
    if len(unique_ranks) == 5:
        if unique_ranks[0] - unique_ranks[4] == 4:
            is_straight = True
            straight_high = unique_ranks[0]
        elif unique_ranks == [14, 5, 4, 3, 2]:
            is_straight = True
            straight_high = 5

    if is_straight and is_flush:
        return (8, straight_high)

    counts = sorted(((cnt, r) for r, cnt in Counter(ranks).items()), reverse=True)
    if counts[0][0] == 4:
        return (7, counts[0][1], counts[1][1])
    if counts[0][0] == 3 and counts[1][0] == 2:
        return (6, counts[0][1], counts[1][1])
    if is_flush:
        return (5, *ranks)
    if is_straight:
        return (4, straight_high)
    if counts[0][0] == 3:
        return (3, counts[0][1], counts[1][1], counts[2][1])
    if counts[0][0] == 2 and counts[1][0] == 2:
        return (2, counts[0][1], counts[1][1], counts[2][1])
    if counts[0][0] == 2:
        return (1, counts[0][1], counts[1][1], counts[2][1], counts[3][1])
    return (0, *ranks)


def _best_score(cards: list[tuple[int, str]]) -> tuple:
    return max(_eval_5(comb) for comb in combinations(cards, 5))


def _analyze_board(board: list[tuple[int, str]]) -> dict:
    b_ranks = sorted([c[0] for c in board], reverse=True)
    b_suits = [c[1] for c in board]
    suit_counts = Counter(b_suits)
    max_suit_cnt = max(suit_counts.values())

    if max_suit_cnt >= 3:
        suit_texture = "モノトーン（同マーク3枚以上・フラッシュ完成警戒）"
    elif max_suit_cnt == 2:
        suit_texture = "ツートーン（同マーク2枚・フラッシュドローあり）"
    else:
        suit_texture = "レインボー（マークがバラバラ）"

    is_paired = len(set(b_ranks)) < len(b_ranks)
    high_rank = b_ranks[0]

    unique_r = sorted(set(b_ranks))
    is_connected = False
    if len(unique_r) >= 3:
        for i in range(len(unique_r) - 2):
            if unique_r[i + 2] - unique_r[i] <= 4:
                is_connected = True
                break

    if max_suit_cnt >= 3 or is_paired:
        board_type = "タイプD（モノトーン／ペアボード：警戒・チェック頻度高め）"
    elif max_suit_cnt == 2 or is_connected:
        board_type = "タイプC（ウェット／コネクト：ドローが多く保護が必要）"
    elif high_rank >= 13:
        board_type = "タイプA（A/Kハイ・ドライ：オリジナルレイザー有利）"
    else:
        board_type = "タイプB（ミドル〜ロー・ドライ：落ち着いて判断）"

    runout_changes: list[str] = []
    flush_completed_now = False
    four_flush_board = max_suit_cnt >= 4

    if len(board) >= 4:
        prev_board = board[:-1]
        new_card = board[-1]
        prev_suits = Counter(c[1] for c in prev_board)
        prev_ranks = [c[0] for c in prev_board]

        if prev_suits[new_card[1]] == 2:
            runout_changes.append(f"フラッシュ完成カード（{SUIT_JP[new_card[1]]}3枚目）が落下")
            flush_completed_now = True
        elif prev_suits[new_card[1]] >= 3:
            runout_changes.append(f"ボード4フラッシュ化（{SUIT_JP[new_card[1]]}4枚目・超警戒）")
            flush_completed_now = True

        if new_card[0] in prev_ranks:
            runout_changes.append(f"ボードペア化（{RANK_JP[new_card[0]]}が重なった）")

        if new_card[0] > max(prev_ranks) and new_card[0] >= 13:
            runout_changes.append(f"強いオーバーカード（{RANK_JP[new_card[0]]}）が落下")

    return {
        "board_type": board_type,
        "suit_texture": suit_texture,
        "is_paired": is_paired,
        "is_connected": is_connected,
        "high_rank": high_rank,
        "high_card": RANK_JP[high_rank],
        "runout_changes": runout_changes if runout_changes else ["大きなボード変化なし"],
        "has_scary_runout": len(runout_changes) > 0,
        "flush_completed_now": flush_completed_now,
        "four_flush_board": four_flush_board,
    }


def _analyze_matchup_advantage(
    hero_pos: str,
    villain_pos: str,
    pot_type: str,
    is_aggressor: bool,
    board_info: dict,
) -> dict:
    """ポジション対戦構図とボードの噛み合い（レンジアドバンテージ／ナッツアドバンテージ）を判定する。"""
    agg_pos = hero_pos if is_aggressor else villain_pos
    def_pos = villain_pos if is_aggressor else hero_pos

    high_r = board_info["high_rank"]
    is_conn = board_info["is_connected"]
    is_paired = board_info["is_paired"]
    is_mono = "モノトーン" in board_info["suit_texture"]

    # 1. 3betポットの場合
    if pot_type == "3bet":
        agg_is_ip = POSTFLOP_ORDER.get(agg_pos, 5) > POSTFLOP_ORDER.get(def_pos, 0)
        if agg_is_ip:
            label = f"3betポット（{agg_pos} 3bet vs {def_pos} コール・IPアグレッサー）"
            if high_r <= 10 and is_conn:
                return {
                    "matchup_label": label,
                    "board_favor": "互角〜ややアグレッサー有利",
                    "cbet_style": "standard",
                    "matchup_note": f"{agg_pos}の3betレンジに強いペアがあるが、ローコネクトのため{def_pos}にもセット・ツーペアが絡みやすい。",
                }
            return {
                "matchup_label": label,
                "board_favor": "アグレッサー有利",
                "cbet_style": "range_small",
                "matchup_note": f"{agg_pos}側にオーバーペア・AKが集中し後手（IP）も握っているため、レンジ全体で小さめCBが有効。",
            }
        else:
            label = f"3betポット（{agg_pos} 3bet vs {def_pos} コール・OOPアグレッサー）"
            if high_r >= 13 and not is_mono:
                return {
                    "matchup_label": label,
                    "board_favor": "アグレッサー有利",
                    "cbet_style": "range_small",
                    "matchup_note": f"A/Kハイボードは{agg_pos}の3betレンジに圧倒的に有利なため、OOPでも小さめCBを高頻度で打てる。",
                }
            elif high_r <= 10 and is_conn:
                return {
                    "matchup_label": label,
                    "board_favor": "ディフェンダー有利（レンジ逆転ボード）",
                    "cbet_style": "polarized_big",
                    "matchup_note": f"ロー〜ミドルコネクトはIPコーラー（{def_pos}）の中位ポケット・スーコネに刺さりやすく、OOPの{agg_pos}はチェックを増やす。",
                }
            return {
                "matchup_label": label,
                "board_favor": "互角〜ややアグレッサー有利",
                "cbet_style": "standard",
                "matchup_note": f"OOPからの3betポットのため、強い役とドローを中心にバランスよく打つ。",
            }

    # 2. SRP（通常ポット）の場合
    if def_pos == "BB":
        if agg_pos in ("UTG", "HJ"):
            label = f"EP/MPオープン vs BBコール（{agg_pos} vs BB）"
            if high_r <= 8 and is_conn:
                return {
                    "matchup_label": label,
                    "board_favor": "ディフェンダー有利（レンジ逆転ボード）",
                    "cbet_style": "polarized_big",
                    "matchup_note": f"{agg_pos}のレンジには強いペアがあるものの、{high_r}ハイ以下のローコネクトはBB側にツーペア・ストレートが集中するためチェック頻度を増やす。",
                }
            elif is_mono or (is_paired and high_r <= 9):
                return {
                    "matchup_label": label,
                    "board_favor": "互角〜ややディフェンダー有利",
                    "cbet_style": "polarized_big",
                    "matchup_note": "モノトーンまたはローペアボードはBB側にもフラッシュ・トリップスが多いため無理にレンジ全体では打たない。",
                }
            return {
                "matchup_label": label,
                "board_favor": "アグレッサー有利",
                "cbet_style": "range_small",
                "matchup_note": f"{agg_pos}のタイトなレンジにオーバーペア・上位ブロードウェイが集中しているため、小さめCBが広く通る。",
            }
        else:
            # CO / BTN / SB オープン vs BB コール
            label = f"LPオープン vs BBコール（{agg_pos} vs BB）"
            if high_r >= 13 and not is_mono and not is_conn:
                return {
                    "matchup_label": label,
                    "board_favor": "アグレッサー有利",
                    "cbet_style": "range_small",
                    "matchup_note": f"A/Kハイのドライボードは{agg_pos}側に強いトップペア・上位キッカーが集中しており、33%の小さめCBが高頻度で機能する。",
                }
            elif high_r <= 11 and (is_conn or is_mono or (is_paired and high_r <= 8)):
                return {
                    "matchup_label": label,
                    "board_favor": "ディフェンダー有利（レンジ逆転ボード）",
                    "cbet_style": "polarized_big",
                    "matchup_note": f"{agg_pos}の広いレンジに対し、BB側が持つローポケットやコネクターのセット・ツーペアが刺さるボードのため{agg_pos}はチェックを多用する。",
                }
            return {
                "matchup_label": label,
                "board_favor": "互角〜ややアグレッサー有利",
                "cbet_style": "standard",
                "matchup_note": f"{agg_pos}のレンジが広いため、ドライなら小さめ・ウェットなら強い手とドローに絞って打つ。",
            }

    # 3. PFR vs IPコーラー（例：UTG/HJ/CO オープン vs HJ/CO/BTN コール）
    label = f"PFR vs IPコーラー（{agg_pos}オープン vs {def_pos}コール）"
    if high_r >= 13 and not is_mono:
        return {
            "matchup_label": label,
            "board_favor": "アグレッサー有利",
            "cbet_style": "range_small",
            "matchup_note": f"{def_pos}はAA/KK/AKの大半を3betに回しているため上限が抑えられており、A/Kハイボードは{agg_pos}が圧倒的に有利。",
        }
    elif 9 <= high_r <= 12 and is_conn:
        return {
            "matchup_label": label,
            "board_favor": "ディフェンダー有利（レンジ逆転ボード）",
            "cbet_style": "polarized_big",
            "matchup_note": f"Q〜9ハイのコネクトボードはIPコーラー（{def_pos}）の中位ポケットやスーテッドブロードウェイに噛み合いやすく、{agg_pos}はチェック頻度を高める。",
        }
    return {
        "matchup_label": label,
        "board_favor": "互角〜ややアグレッサー有利",
        "cbet_style": "standard",
        "matchup_note": f"{def_pos}のコールレンジに中位ポケットが多く含まれるため、強い役と有効ドローを中心にバランスよく進める。",
    }


def _count_straight_outs(hero: list[tuple[int, str]], board: list[tuple[int, str]]) -> set[tuple[int, str]]:
    all_cards = hero + board
    if _best_score(all_cards)[0] >= 4:
        return set()
    known = set(all_cards)
    unseen = [c for c in ALL_DECK if c not in known]
    s_outs: set[tuple[int, str]] = set()
    for card in unseen:
        test_cards = all_cards + [card]
        test_cat = _best_score(test_cards)[0]
        if test_cat in (4, 8):
            board_only_cat = _best_score(board + [card])[0] if len(board) + 1 >= 5 else 0
            if board_only_cat < 4:
                s_outs.add(card)
    return s_outs


def _evaluate_hand_and_draws(
    hero: list[tuple[int, str]],
    board: list[tuple[int, str]],
    street: str,
) -> dict:
    all_cards = hero + board
    score = _best_score(all_cards)
    cat = score[0]

    b_ranks = sorted([c[0] for c in board], reverse=True)
    b_unique = sorted(set(b_ranks), reverse=True)
    max_board = b_unique[0]
    second_board = b_unique[1] if len(b_unique) >= 2 else 0
    board_suit_counts = Counter(c[1] for c in board)

    h_ranks = sorted([c[0] for c in hero], reverse=True)
    is_pocket = h_ranks[0] == h_ranks[1]

    if cat >= 6:
        names = {8: "ストレートフラッシュ", 7: "フォーカード", 6: "フルハウス"}
        made_name = names[cat]
        tier = "1A"
    elif cat == 5:
        flush_suit = next(s for s, cnt in Counter(c[1] for c in all_cards).items() if cnt >= 5)
        hero_flush_cards = sorted([c[0] for c in hero if c[1] == flush_suit], reverse=True)
        if not hero_flush_cards:
            made_name = "ボードフラッシュ（自分の手札は使っていない）"
            tier = "4"
        elif board_suit_counts[flush_suit] >= 4 and len(hero_flush_cards) == 1:
            top_f = hero_flush_cards[0]
            if top_f >= 13:
                made_name = f"ボード4フラッシュ＋{RANK_JP[top_f]}ハイフラッシュ（強）"
                tier = "1A"
            elif top_f >= 11:
                made_name = f"ボード4フラッシュ＋{RANK_JP[top_f]}ハイフラッシュ（中程度・警戒）"
                tier = "2"
            else:
                made_name = f"ボード4フラッシュ＋{RANK_JP[top_f]}ハイフラッシュ（弱・大ベット警戒）"
                tier = "4"
        else:
            made_name = "フラッシュ"
            tier = "1A"
    elif cat == 4:
        if len(board) == 5 and _best_score(board)[0] >= 4:
            made_name = "ボードストレート（自分の手札は使っていない）"
            tier = "4"
        else:
            made_name = "ストレート"
            tier = "1A"
    elif cat == 3:
        trips_rank = score[1]
        if trips_rank not in h_ranks:
            made_name = f"ハイカード（ボードに{RANK_JP[trips_rank]}の3カードあり）"
            tier = "4" if h_ranks[0] == 14 else "5"
        else:
            made_name = "セット（ポケットから3カード）" if is_pocket else "トリップス（3カード）"
            tier = "1A"
    elif cat == 2:
        if len(board) >= 4 and _best_score(board)[0] == 2 and score == _best_score(board):
            made_name = "ボードツーペア（役なし実質ハイカード）"
            tier = "5"
        else:
            made_name = "ツーペア"
            tier = "1A"
    elif cat == 1:
        pair_rank = score[1]
        if pair_rank not in h_ranks:
            made_name = f"ハイカード（ボードに{RANK_JP[pair_rank]}ペアあり）"
            tier = "4" if h_ranks[0] == 14 else "5"
        elif is_pocket:
            if pair_rank > max_board:
                made_name = f"オーバーペア（{RANK_JP[pair_rank]}のポケット）"
                tier = "1B"
            elif pair_rank > second_board:
                made_name = f"セカンドペア相当のポケット（{RANK_JP[pair_rank]}ポケット）"
                tier = "2"
            else:
                made_name = f"アンダーペア（{RANK_JP[pair_rank]}ポケット）"
                tier = "4"
        else:
            kicker = h_ranks[1] if h_ranks[0] == pair_rank else h_ranks[0]
            if pair_rank == max_board:
                if kicker >= 10:
                    made_name = f"トップペア・強キッカー（キッカー{RANK_JP[kicker]}）"
                    tier = "1B"
                else:
                    made_name = f"トップペア・弱キッカー（キッカー{RANK_JP[kicker]}）"
                    tier = "2"
            elif pair_rank == second_board:
                made_name = f"セカンドペア（{RANK_JP[pair_rank]}ヒット）"
                tier = "2"
            else:
                made_name = f"ボトム／サードペア（{RANK_JP[pair_rank]}ヒット）"
                tier = "4"
    else:
        if h_ranks[0] == 14:
            made_name = f"Aハイ（キッカー{RANK_JP[h_ranks[1]]}）"
            tier = "4"
        else:
            made_name = f"{RANK_JP[h_ranks[0]]}ハイ（役なし）"
            tier = "5"

    flush_outs: set[tuple[int, str]] = set()
    straight_outs: set[tuple[int, str]] = set()
    draw_labels: list[str] = []

    if street in ("flop", "turn") and cat < 4:
        known = set(all_cards)
        unseen = [c for c in ALL_DECK if c not in known]

        for card in unseen:
            test_cards = all_cards + [card]
            for s, cnt in Counter(c[1] for c in test_cards).items():
                if cnt >= 5 and any(h[1] == s for h in hero):
                    flush_outs.add(card)
                    break

        straight_outs = _count_straight_outs(hero, board)

        if len(flush_outs) >= 9:
            draw_labels.append(f"フラッシュドロー（{len(flush_outs)}アウツ）")
        if len(straight_outs) >= 8:
            draw_labels.append(f"オープンエンドストレートドロー（{len(straight_outs)}アウツ）")
        elif 5 <= len(straight_outs) <= 7:
            draw_labels.append(f"変則ストレートドロー（{len(straight_outs)}アウツ）")
        elif 1 <= len(straight_outs) <= 4:
            draw_labels.append(f"ガットショットストレートドロー（{len(straight_outs)}アウツ）")

    primary_draw_outs = len(flush_outs | straight_outs)

    if primary_draw_outs >= 8 and tier in ("4", "5"):
        tier = "3"
    elif 4 <= primary_draw_outs <= 7 and tier == "5":
        tier = "4"

    missed_draw_labels: list[str] = []
    if street == "river" and tier == "5":
        if hero[0][1] == hero[1][1] and board_suit_counts[hero[0][1]] == 2:
            missed_draw_labels.append(f"ミスフラッシュドロー（{SUIT_JP[hero[0][1]]}滑り）")
        turn_s_outs = _count_straight_outs(hero, board[:4])
        if len(turn_s_outs) >= 4:
            missed_draw_labels.append("ミスストレートドロー")

    overcards = sum(1 for r in h_ranks if r > max_board)

    return {
        "made_hand": made_name,
        "hand_category": cat,
        "tier": tier,
        "draws": draw_labels if draw_labels else (missed_draw_labels if missed_draw_labels else ["主要ドローなし"]),
        "primary_draw_outs": primary_draw_outs,
        "overcards_count": overcards,
        "has_missed_draw": len(missed_draw_labels) > 0,
        "missed_draw_details": missed_draw_labels,
    }


def _decide_postflop_strategy(
    street: str,
    hand_info: dict,
    board_info: dict,
    matchup_info: dict,
    pot_type: str,
    is_ip: bool,
    is_aggressor: bool,
    pot_bb: float,
    eff_stack_bb: float,
    villain_bet_bb: float,
) -> dict:
    tier = hand_info["tier"]
    outs = hand_info["primary_draw_outs"]
    cat = hand_info["hand_category"]
    overcards = hand_info["overcards_count"]
    has_missed_draw = hand_info["has_missed_draw"]

    spr = round(eff_stack_bb / pot_bb, 2) if pot_bb > 0 else 0.0
    pos_adv = "IP（後手・有利）" if is_ip else "OOP（先手・不利）"
    scary = board_info["has_scary_runout"]
    b_type = board_info["board_type"]
    cbet_style = matchup_info["cbet_style"]
    defender_favored = "ディフェンダー有利" in matchup_info["board_favor"]

    is_scary_for_hero = scary and not (cat >= 5 and board_info["flush_completed_now"] and not board_info["four_flush_board"])

    # ============================================================
    # パターン1：相手がベットしてきた場合（ディフェンス判断）
    # ============================================================
    if villain_bet_bb > 0:
        bet_pct = round((villain_bet_bb / pot_bb) * 100, 1)
        req_eq = round((villain_bet_bb / (pot_bb + 2 * villain_bet_bb)) * 100, 1)
        mult = 4 if street == "flop" else 2
        draw_eq = min(outs * mult, 65) if outs > 0 else 0

        if tier == "1A":
            if is_scary_for_hero and street in ("turn", "river"):
                action = "コール（危険ボード完成のためスローダウン）"
                size_note = f"ボードに危険な変化があるため、レイズで突っ込まず {villain_bet_bb}BB コールで様子を見る"
            elif spr <= 2.5 or bet_pct >= 66 or street == "river":
                action = "レイズ（オールインまでコミット可）"
                size_note = f"ツーペア以上の強いバリュー（SPR {spr}）のため、レイズまたはオールイン（残り {eff_stack_bb}BB）で取り切る"
            else:
                raise_to = min(round(villain_bet_bb * 2.8, 1), eff_stack_bb)
                action = f"レイズ（約 {raise_to}BB へ）"
                size_note = f"相手ベット（{villain_bet_bb}BB）の約2.8倍へバリューレイズ"

        elif tier == "1B":
            if street == "river":
                if bet_pct <= 80 and not (board_info["four_flush_board"] and bet_pct >= 50):
                    action = "コール（ブラフキャッチ・レイズはしない）"
                    size_note = f"リバーの1ペアはレイズすると強い役にしかコールされないため、{villain_bet_bb}BB コールに留める"
                else:
                    action = "フォールド寄り（大ベット＋危険ボード警戒）"
                    size_note = f"ポット比 {bet_pct}% の大ベットは相手のツーペア以上に負けている可能性が高く無理に追わない"
            elif street == "turn":
                if bet_pct <= 85 and not (board_info["four_flush_board"] and bet_pct >= 60):
                    action = "コール（ポットコントロール）"
                    size_note = f"ターンの1ペアはレイズせず {villain_bet_bb}BB コールでリバーを見る"
                else:
                    action = "フォールド寄り"
                    size_note = f"ポット比 {bet_pct}% の強いベット＋危険ボードのため慎重に降りる"
            else:
                if spr <= 2.0:
                    action = "レイズ（低SPRのためオールインまでコミット可）"
                    size_note = f"SPR {spr} と非常に浅いため、トップペア強キッカー以上は降りずに勝負"
                else:
                    action = "コール"
                    size_note = f"フロップの強い1ペアはまず {villain_bet_bb}BB コールで相手のブラフも残す"

        elif tier == "2":
            max_call_pct = 50 if street == "river" else 66
            if bet_pct <= max_call_pct and not (is_scary_for_hero and bet_pct >= 50):
                action = "コール"
                size_note = f"中程度の強さのためレイズせず {villain_bet_bb}BB コールでポットを抑える"
            else:
                action = "フォールド"
                size_note = f"ポット比 {bet_pct}% の大きなベットに対して中程度の1ペアでは耐えられない"

        elif tier == "3":
            if draw_eq >= req_eq:
                if street == "flop" and outs >= 12 and spr >= 3.0 and bet_pct <= 55 and (is_ip or defender_favored):
                    raise_to = min(round(villain_bet_bb * 2.8, 1), eff_stack_bb)
                    action = f"コール（または約 {raise_to}BB へセミブラフレイズ）"
                    size_note = f"アウツ {outs}枚（勝率約{draw_eq}% >= 必要{req_eq}%）の強力なコンボドロー"
                else:
                    action = "コール"
                    size_note = f"ドロー勝率約 {draw_eq}% >= 必要勝率 {req_eq}% のためオッズに合う"
            else:
                action = "フォールド"
                size_note = f"ドロー勝率約 {draw_eq}% < 必要勝率 {req_eq}% のためオッズが合わない"

        elif tier == "4":
            if street == "flop" and outs >= 4 and draw_eq >= req_eq and bet_pct <= 35:
                action = "コール（小額ベット限定）"
                size_note = f"必要勝率 {req_eq}% と安いため、ガットショット等でも1枚見る価値あり"
            else:
                action = "フォールド"
                size_note = f"弱いショーダウン価値ではポット比 {bet_pct}% のベットに耐えられない"

        else:
            action = "フォールド"
            size_note = "役もドローもないため素直に降りる"

        return {
            "spr": spr,
            "position_advantage": pos_adv,
            "required_equity_pct": req_eq,
            "draw_equity_pct": draw_eq,
            "recommended_action": action,
            "recommended_size": size_note,
        }

    # ============================================================
    # パターン2：相手がチェック、または自分が先手の場合
    # ============================================================
    if street == "flop":
        if is_aggressor:
            # レンジ逆転ボード（ディフェンダー有利）ではチェック頻度を高め、打つ手はポラライズして大きめ（66%）
            if defender_favored:
                if tier == "1A":
                    bet_amt = min(round(pot_bb * 0.66, 1), eff_stack_bb)
                    action = f"ベット（大きめCB・ポット66% / 約 {bet_amt}BB）"
                    size_note = "相手に有利なボードのため、強い役は大きく打ってドローやワンペアから取り切る"
                elif tier == "1B":
                    if is_ip:
                        bet_amt = min(round(pot_bb * 0.66, 1), eff_stack_bb)
                        action = f"ベット（ポット66% / 約 {bet_amt}BB）またはチェック"
                        size_note = "相手にセットやツーペアも多いボードのため、打つなら大きめ・慎重に行くならチェックも有力"
                    else:
                        action = "チェック（レンジ保護）"
                        size_note = "OOPかつ相手に有利なボードのため、1ペアはチェックに回して守りを固める"
                elif tier == "3":
                    bet_amt = min(round(pot_bb * 0.66, 1), eff_stack_bb)
                    action = f"ベット（セミブラフ・ポット66% / 約 {bet_amt}BB）"
                    size_note = f"アウツ {outs}枚の強いドローはポラライズした大きめサイズでプレッシャーをかける"
                else:
                    action = "チェック（レンジ逆転ボードのため無理に打たない）"
                    size_note = "相手のコールレンジに噛み合いやすいボードのため、弱い手や役なしはチェックで諦める"
            else:
                # アグレッサー有利または互角のボード
                if tier in ("1A", "1B"):
                    if cbet_style == "range_small":
                        pct = 33
                    elif "タイプC" in b_type:
                        pct = 66
                    else:
                        pct = 50
                    bet_amt = min(round(pot_bb * (pct / 100), 1), eff_stack_bb)
                    action = f"ベット（ポット{pct}% / 約 {bet_amt}BB）"
                    size_note = f"{matchup_info['matchup_label'].split('（')[0]} のレンジ優位を活かしたバリューベット"
                elif tier == "2":
                    action = "チェック"
                    size_note = "中程度の強さはポットを大きくせずチェックでショーダウンを目指す"
                elif tier == "3":
                    pct = 33 if cbet_style == "range_small" else 50
                    bet_amt = min(round(pot_bb * (pct / 100), 1), eff_stack_bb)
                    action = f"ベット（セミブラフ・ポット{pct}% / 約 {bet_amt}BB）"
                    size_note = f"アウツ {outs}枚の強いドローで主導権を維持"
                elif tier == "4":
                    if cbet_style == "range_small" and is_ip and outs >= 4 and overcards >= 2:
                        bet_amt = min(round(pot_bb * 0.33, 1), eff_stack_bb)
                        action = f"小さめCB（セミブラフ・ポット33% / 約 {bet_amt}BB）"
                        size_note = "レンジ有利ボード＋オーバーカード2枚＋ガットショットのため安くCBを打つ"
                    else:
                        action = "チェック"
                        size_note = "弱いペア／Aハイはチェックして安くショーダウンを目指す"
                else:
                    if cbet_style == "range_small" and not is_scary_for_hero:
                        bet_amt = min(round(pot_bb * 0.33, 1), eff_stack_bb)
                        action = f"小さめCB（レンジCB・ポット33% / 約 {bet_amt}BB）"
                        size_note = "プリフロップのレンジ差で大きく有利なボードのため、レンジ全体で安くCBを打てる"
                    else:
                        action = "チェック（ギブアップ）"
                        size_note = "レンジ全体で打てるボードではないため、役なしハンドは無理にブラフしない"
        else:
            # 自分がコール側（ディフェンス側）
            if not is_ip:
                action = "チェック（ドンクベットはしない）"
                size_note = "フロップ先手はオリジナルレイザーに一度アクションを回すのが基本"
            elif tier in ("1A", "1B"):
                bet_amt = min(round(pot_bb * 0.55, 1), eff_stack_bb)
                action = f"ベット（ポット55% / 約 {bet_amt}BB）"
                size_note = "相手がチェックで弱さを見せたため強い役でバリューを取る"
            elif tier == "3":
                bet_amt = min(round(pot_bb * 0.50, 1), eff_stack_bb)
                action = f"ベット（セミブラフ・ポット50% / 約 {bet_amt}BB）"
                size_note = f"相手のチェックに対してアウツ {outs}枚のドローで仕掛ける"
            else:
                action = "チェック（チェックバック）"
                size_note = "無料で次のカードを見る、または安全にショーダウンへ向かう"

    elif street == "turn":
        pct = 50 if pot_type == "3bet" else 70
        bet_amt = min(round(pot_bb * (pct / 100), 1), eff_stack_bb)

        if tier == "1A":
            action = f"ベット（ダブルバレル・ポット{pct}% / 約 {bet_amt}BB）"
            size_note = "ツーペア以上の強い役のため、リバーのオールインを見据えてサイズを上げて打つ"
        elif tier == "1B":
            if is_scary_for_hero:
                action = "チェック（危険カード落下のためポットコントロール）"
                size_note = "ターンでボードに危険な変化が起きたため、1ペアでは無理に大きくせずチェックで守る"
            elif defender_favored and is_aggressor and not is_ip:
                action = "チェック（レンジ逆転ボードのため慎重に守る）"
                size_note = "相手にツーペアやストレートが多いボードのため、OOPの1ペアはチェックコールに回す"
            elif is_aggressor or is_ip or defender_favored:
                action = f"ベット（バリュー・ポット{pct}% / 約 {bet_amt}BB）"
                size_note = "クリーンなターンカードのため、相手の弱いペアやドローから大きめにバリューを取る"
            else:
                action = "チェック（チェックコール予定）"
                size_note = "OOPの1ペアは無理に先打ちせず、相手のベットを受け止める構えを取る"
        elif tier == "2":
            action = "チェック（ポットコントロール）"
            size_note = "ターンで中程度の1ペアを打ち続けると強い役にしかコールされないためチェック"
        elif tier == "3":
            action = f"ベット（セミブラフ・ポット{pct}% / 約 {bet_amt}BB）"
            size_note = f"アウツ {outs}枚の強いドローのため、相手を降ろす圧力と逆転の両方を狙って打ち続ける"
        elif tier == "4" and is_ip and outs >= 4 and overcards >= 2 and not is_scary_for_hero:
            action = f"ベット（セミブラフ・ポット{pct}% / 約 {bet_amt}BB）"
            size_note = "ガットショット＋オーバーカード2枚の有効アウツがあるため、IPからダブルバレルを継続"
        else:
            action = "チェック（ギブアップ）"
            size_note = "ターンは相手のレンジも強くなっているため、有効なドローがない役なしは打ち続けない"

    else:
        # リバー
        if tier == "1A":
            if board_info["four_flush_board"] and cat < 5:
                bet_amt = min(round(pot_bb * 0.33, 1), eff_stack_bb)
                action = f"小さめバリューベット（ポット33% / 約 {bet_amt}BB）"
                size_note = "ボードに同マーク4枚あるためサイズを抑えてバリューを取り、大きなレイズには降りる"
            elif spr <= 1.2:
                action = f"オールイン（残り {eff_stack_bb}BB）"
                size_note = f"SPR {spr} と残りスタックがポットと同等以下のため、ツーペア以上で全額取り切る"
            else:
                bet_amt = min(round(pot_bb * 0.80, 1), eff_stack_bb)
                action = f"大きめバリューベット（ポット80% / 約 {bet_amt}BB）"
                size_note = "リバーのツーペア以上はポラライズした大きなサイズで相手の1ペアから最大バリューを取る"
        elif tier == "1B":
            if is_ip and not is_scary_for_hero:
                bet_amt = min(round(pot_bb * 0.50, 1), eff_stack_bb)
                action = f"薄めのバリューベット（ポット50% / 約 {bet_amt}BB）"
                size_note = "安全なリバーでIPのため、相手のセカンドペア等からコールをもらう中サイズを打つ"
            else:
                action = "チェック（ショーダウン／チェックコール）"
                size_note = "OOPまたは危険なリバーのため、1ペアでは無理に打たずチェックで安全に勝負する"
        elif tier in ("2", "4"):
            action = "チェック（ショーダウン）"
            size_note = "一定のショーダウン勝率があるため、ブラフに変えずチェックで勝ちに行く"
        else:
            if has_missed_draw and (is_aggressor or is_ip) and spr >= 0.5 and not board_info["four_flush_board"]:
                bet_amt = min(round(pot_bb * 0.75, 1), eff_stack_bb)
                missed_txt = "・".join(hand_info["missed_draw_details"])
                action = f"ブラフベット（ポット75% / 約 {bet_amt}BB）"
                size_note = f"ショーダウンで勝てない「{missed_txt}」のため、相手の弱いペアやAハイを降ろすブラフを打つ"
            else:
                action = "チェック（ギブアップ）"
                size_note = "ショーダウン勝率も適切なブラフ根拠もないため、無理に打たず諦める"

    return {
        "spr": spr,
        "position_advantage": pos_adv,
        "required_equity_pct": None,
        "draw_equity_pct": min(outs * (4 if street == "flop" else 2), 65) if outs > 0 else 0,
        "recommended_action": action,
        "recommended_size": size_note,
    }


def analyze_postflop_full(
    hero_hand: str,
    board: str,
    hero_position: str = "BTN",
    villain_position: str = "BB",
    pot_type: str = "SRP",
    is_aggressor: bool = True,
    pot_bb: float = 6.5,
    eff_stack_bb: float = 97.5,
    villain_bet_bb: float = 0.0,
) -> dict:
    """手札・ボード・ポット状況から役・Tier・アウツ・マッチアップ優位・SPR・オッズ・推奨アクションを一括算出する。"""
    hero = _parse_cards(hero_hand)
    board_cards = _parse_cards(board)

    if len(hero) != 2:
        return {"error": f"自分の手札は2枚で指定してください（入力: '{hero_hand}'）。"}
    if len(board_cards) not in (3, 4, 5):
        return {"error": f"ボードは3枚（フロップ）・4枚（ターン）・5枚（リバー）で指定してください（入力: '{board}'）。"}

    all_cards = hero + board_cards
    if len(set(all_cards)) != len(all_cards):
        return {"error": "手札とボードに同じカードが重複しています。カードを確認してください。"}

    street_map = {3: "flop", 4: "turn", 5: "river"}
    street_jp = {3: "フロップ", 4: "ターン", 5: "リバー"}
    n_board = len(board_cards)
    street = street_map[n_board]

    h_pos = hero_position.upper().strip()
    v_pos = villain_position.upper().strip()
    is_ip = POSTFLOP_ORDER.get(h_pos, 5) > POSTFLOP_ORDER.get(v_pos, 0)
    p_type = "3bet" if "3" in str(pot_type) else "SRP"

    board_info = _analyze_board(board_cards)
    matchup_info = _analyze_matchup_advantage(
        hero_pos=h_pos,
        villain_pos=v_pos,
        pot_type=p_type,
        is_aggressor=is_aggressor,
        board_info=board_info,
    )
    hand_info = _evaluate_hand_and_draws(hero, board_cards, street)
    strat_info = _decide_postflop_strategy(
        street=street,
        hand_info=hand_info,
        board_info=board_info,
        matchup_info=matchup_info,
        pot_type=p_type,
        is_ip=is_ip,
        is_aggressor=is_aggressor,
        pot_bb=pot_bb,
        eff_stack_bb=eff_stack_bb,
        villain_bet_bb=villain_bet_bb,
    )

    h_str = " ".join(_format_card(c) for c in hero)
    b_str = " ".join(_format_card(c) for c in board_cards)
    draws_str = " / ".join(hand_info["draws"])
    runout_str = " / ".join(board_info["runout_changes"])

    log_line = (
        f"**[ポストフロップ統合判定({street_jp[n_board]} / {p_type} / {strat_info['position_advantage']})]** "
        f"構図: `{matchup_info['matchup_label']}`（{matchup_info['board_favor']}） / "
        f"手札 `{h_str}` / ボード `{b_str}` → 役: **{hand_info['made_hand']}**（Tier {hand_info['tier']}） "
        f"/ ドロー: `{draws_str}`（アウツ `{hand_info['primary_draw_outs']}枚`） "
        f"/ SPR `{strat_info['spr']}` / 推奨: **{strat_info['recommended_action']}**"
    )
    if n_board >= 4:
        log_line += f" / ボード変化: `{runout_str}`"
    last_analyses.append(log_line)

    return {
        "street": street_jp[n_board],
        "hero_hand": h_str,
        "board": b_str,
        "pot_type": p_type,
        **board_info,
        **matchup_info,
        **hand_info,
        **strat_info,
    }