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

# ポストフロップの行動順（数字が大きいほど後手＝IPで有利）
POSTFLOP_ORDER = {"SB": 0, "BB": 1, "UTG": 2, "HJ": 3, "CO": 4, "BTN": 5}

ALL_DECK = [(r, s) for r in range(2, 15) for s in ("s", "h", "d", "c")]

# 画面の検算ボックスに表示するための履歴リスト
last_analyses: list[str] = []


def _parse_cards(text: str) -> list[tuple[int, str]]:
    """'A♠ K♦', 'AsKd', '10h 9c' などの文字列を [(14, 's'), (13, 'd')] へ変換する。"""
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
    """5枚のカードから役の強さタプルを返す（大きいほど強い）。"""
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
    """ボードのテクスチャ（スート偏り・ペア・ハイカード・タイプA〜D）とランアウト変化を判定する。"""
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

    # ターン・リバーでのランアウト変化（危険カード落下）の検出
    runout_changes: list[str] = []
    if len(board) >= 4:
        prev_board = board[:-1]
        new_card = board[-1]
        prev_suits = Counter(c[1] for c in prev_board)
        prev_ranks = [c[0] for c in prev_board]

        if prev_suits[new_card[1]] == 2:
            runout_changes.append(f"フラッシュ完成カード（{SUIT_JP[new_card[1]]}3枚目）が落下")
        elif prev_suits[new_card[1]] >= 3:
            runout_changes.append(f"ボード4フラッシュ化（{SUIT_JP[new_card[1]]}4枚目・超警戒）")

        if new_card[0] in prev_ranks:
            runout_changes.append(f"ボードペア化（{RANK_JP[new_card[0]]}が重なった）")

        if new_card[0] > max(prev_ranks) and new_card[0] >= 13:
            runout_changes.append(f"強いオーバーカード（{RANK_JP[new_card[0]]}）が落下")

    return {
        "board_type": board_type,
        "suit_texture": suit_texture,
        "is_paired": is_paired,
        "high_card": RANK_JP[high_rank],
        "runout_changes": runout_changes if runout_changes else ["大きなボード変化なし"],
        "has_scary_runout": len(runout_changes) > 0,
    }


def _evaluate_hand_and_draws(
    hero: list[tuple[int, str]],
    board: list[tuple[int, str]],
    street: str,
) -> dict:
    """現在の役・強さランク（Tier 1〜5）・正確なドローアウツを算出する。"""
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

    # 1. 現在の完成役と初期Tier判定
    if cat >= 6:
        names = {8: "ストレートフラッシュ", 7: "フォーカード", 6: "フルハウス"}
        made_name = names[cat]
        tier = 1
    elif cat == 5:
        flush_suit = next(s for s, cnt in Counter(c[1] for c in all_cards).items() if cnt >= 5)
        hero_flush_cards = sorted([c[0] for c in hero if c[1] == flush_suit], reverse=True)
        if not hero_flush_cards:
            made_name = "ボードフラッシュ（自分の手札は使っていない）"
            tier = 4
        elif board_suit_counts[flush_suit] >= 4 and len(hero_flush_cards) == 1:
            top_f = hero_flush_cards[0]
            if top_f >= 13:
                made_name = f"ボード4フラッシュ＋{RANK_JP[top_f]}ハイフラッシュ（強）"
                tier = 1
            elif top_f >= 11:
                made_name = f"ボード4フラッシュ＋{RANK_JP[top_f]}ハイフラッシュ（中程度・警戒）"
                tier = 2
            else:
                made_name = f"ボード4フラッシュ＋{RANK_JP[top_f]}ハイフラッシュ（弱・大ベット警戒）"
                tier = 4
        else:
            made_name = "フラッシュ"
            tier = 1
    elif cat == 4:
        if len(board) == 5 and _best_score(board)[0] >= 4:
            made_name = "ボードストレート（自分の手札は使っていない）"
            tier = 4
        else:
            made_name = "ストレート"
            tier = 1
    elif cat == 3:
        made_name = "セット（ポケットから3カード）" if is_pocket else "トリップス（3カード）"
        tier = 1
    elif cat == 2:
        if len(board) >= 4 and _best_score(board)[0] == 2 and score == _best_score(board):
            made_name = "ボードツーペア（役なし実質ハイカード）"
            tier = 5
        else:
            made_name = "ツーペア"
            tier = 1
    elif cat == 1:
        pair_rank = score[1]
        if pair_rank not in h_ranks:
            made_name = f"ハイカード（ボードに{RANK_JP[pair_rank]}ペアあり）"
            tier = 4 if h_ranks[0] == 14 else 5
        elif is_pocket:
            if pair_rank > max_board:
                made_name = f"オーバーペア（{RANK_JP[pair_rank]}のポケット）"
                tier = 1
            elif pair_rank > second_board:
                made_name = f"セカンドペア相当のポケット（{RANK_JP[pair_rank]}ポケット）"
                tier = 2
            else:
                made_name = f"アンダーペア（{RANK_JP[pair_rank]}ポケット）"
                tier = 4
        else:
            kicker = h_ranks[1] if h_ranks[0] == pair_rank else h_ranks[0]
            if pair_rank == max_board:
                if kicker >= 10:
                    made_name = f"トップペア・強キッカー（キッカー{RANK_JP[kicker]}）"
                    tier = 1
                else:
                    made_name = f"トップペア・弱キッカー（キッカー{RANK_JP[kicker]}）"
                    tier = 2
            elif pair_rank == second_board:
                made_name = f"セカンドペア（{RANK_JP[pair_rank]}ヒット）"
                tier = 2
            else:
                made_name = f"ボトム／サードペア（{RANK_JP[pair_rank]}ヒット）"
                tier = 4
    else:
        if h_ranks[0] == 14:
            made_name = f"Aハイ（キッカー{RANK_JP[h_ranks[1]]}）"
            tier = 4
        else:
            made_name = f"{RANK_JP[h_ranks[0]]}ハイ（役なし）"
            tier = 5

    # 2. ドローとアウツの厳密計算（リバー以外 かつ ストレート/フラッシュ未完成時）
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

            test_cat = _best_score(test_cards)[0]
            if test_cat in (4, 8):
                board_only_cat = _best_score(board + [card])[0] if len(board) + 1 >= 5 else 0
                if board_only_cat < 4:
                    straight_outs.add(card)

        if len(flush_outs) >= 9:
            draw_labels.append(f"フラッシュドロー（{len(flush_outs)}アウツ）")
        if len(straight_outs) >= 8:
            draw_labels.append(f"オープンエンドストレートドロー（{len(straight_outs)}アウツ）")
        elif 5 <= len(straight_outs) <= 7:
            draw_labels.append(f"変則ストレートドロー（{len(straight_outs)}アウツ）")
        elif 1 <= len(straight_outs) <= 4:
            draw_labels.append(f"ガットショットストレートドロー（{len(straight_outs)}アウツ）")

    primary_draw_outs = len(flush_outs | straight_outs)

    if primary_draw_outs >= 8 and tier > 3:
        tier = 3
    elif 4 <= primary_draw_outs <= 7 and tier == 5:
        tier = 4

    overcards = sum(1 for r in h_ranks if r > max_board)

    return {
        "made_hand": made_name,
        "tier": tier,
        "draws": draw_labels if draw_labels else ["主要ドローなし"],
        "primary_draw_outs": primary_draw_outs,
        "overcards_count": overcards,
    }


def _decide_postflop_strategy(
    street: str,
    tier: int,
    outs: int,
    board_info: dict,
    pot_type: str,
    is_ip: bool,
    is_aggressor: bool,
    pot_bb: float,
    eff_stack_bb: float,
    villain_bet_bb: float,
) -> dict:
    """SPR・オッズ・ポット種別・IP/OOP・ランアウト変化を統合して推奨アクションとサイズを確定する。"""
    spr = round(eff_stack_bb / pot_bb, 2) if pot_bb > 0 else 0.0
    pos_adv = "IP（後手・有利）" if is_ip else "OOP（先手・不利）"
    scary = board_info["has_scary_runout"]
    b_type = board_info["board_type"]

    # 相手がベットしてきた場合（ディフェンス判断）
    if villain_bet_bb > 0:
        bet_pct = round((villain_bet_bb / pot_bb) * 100, 1)
        req_eq = round((villain_bet_bb / (pot_bb + 2 * villain_bet_bb)) * 100, 1)
        mult = 4 if street == "flop" else 2
        draw_eq = min(outs * mult, 65) if outs > 0 else 0

        if tier == 1:
            if spr <= 2.5 or bet_pct >= 66:
                action = "レイズ（オールインまでコミット可）"
                size_note = f"SPR {spr} と浅いため、レイズまたはオールイン（残り {eff_stack_bb}BB）で全額取り切る"
            elif scary:
                action = "コール（危険カード落下のためスローダウン）"
                size_note = f"ボードに危険な変化があるため、レイズせず {villain_bet_bb}BB コールで様子を見る"
            else:
                raise_to = min(round(villain_bet_bb * 2.8, 1), eff_stack_bb)
                action = f"レイズ（約 {raise_to}BB へ）"
                size_note = f"相手ベット（{villain_bet_bb}BB）の約2.8倍へバリューレイズ"
        elif tier == 2:
            if bet_pct <= 75 and not (scary and bet_pct >= 60):
                action = "コール"
                size_note = f"中程度の強さのためレイズせず {villain_bet_bb}BB コールでポットを抑える"
            else:
                action = "フォールド寄り"
                size_note = f"ポット比 {bet_pct}% の大きなベット＋危険ボードのため無理に追わない"
        elif tier == 3:
            if draw_eq >= req_eq:
                if is_ip and outs >= 12 and spr >= 3.0 and bet_pct <= 55:
                    raise_to = min(round(villain_bet_bb * 2.8, 1), eff_stack_bb)
                    action = f"コール（または約 {raise_to}BB へセミブラフレイズ）"
                    size_note = f"アウツ {outs}枚（勝率約{draw_eq}% >= 必要{req_eq}%）と十分なコンボドロー"
                else:
                    action = "コール"
                    size_note = f"ドロー勝率約 {draw_eq}% >= 必要勝率 {req_eq}% のためオッズに合う"
            else:
                action = "フォールド"
                size_note = f"ドロー勝率約 {draw_eq}% < 必要勝率 {req_eq}% のためオッズが合わない"
        elif tier == 4:
            if outs >= 4 and draw_eq >= req_eq and bet_pct <= 33:
                action = "コール（小額ベット限定）"
                size_note = f"必要勝率 {req_eq}% と安いため、弱いドローでも1枚見る価値あり"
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

    # 相手がチェック、または自分が先にアクションする場合（ベット／チェック判断）
    if is_aggressor:
        if tier == 1:
            if pot_type == "3bet" or "タイプA" in b_type:
                pct = 33
            elif "タイプC" in b_type:
                pct = 66
            else:
                pct = 50
            bet_amt = min(round(pot_bb * (pct / 100), 1), eff_stack_bb)
            action = f"ベット（ポット{pct}% / 約 {bet_amt}BB）"
            size_note = f"{'3betポット・低SPR' if pot_type == '3bet' else b_type.split('（')[0]} に合わせたバリューベット"
        elif tier == 2:
            action = "チェック"
            size_note = "中程度の強さはポットを大きくせずチェックでショーダウンを目指す"
        elif tier == 3:
            pct = 33 if (pot_type == "3bet" or "タイプA" in b_type) else 50
            bet_amt = min(round(pot_bb * (pct / 100), 1), eff_stack_bb)
            action = f"ベット（セミブラフ・ポット{pct}% / 約 {bet_amt}BB）"
            size_note = f"アウツ {outs}枚の強いドローで主導権を維持"
        elif tier == 4:
            action = "チェック"
            size_note = "弱いペア／Aハイはチェックして安くショーダウンを目指す"
        else:
            if street == "flop" and is_ip and ("タイプA" in b_type or pot_type == "3bet") and not scary:
                bet_amt = min(round(pot_bb * 0.33, 1), eff_stack_bb)
                action = f"小さめCB（ポット33% / 約 {bet_amt}BB）"
                size_note = "IP＋オリジナルレイザー有利のボードのためレンジ全体で安くCB"
            else:
                action = "チェック（ギブアップ）"
                size_note = "危険ボードまたはOOPのため、役なしハンドは無理にブラフしない"
    else:
        # 自分がコール側（ディフェンス側）
        if not is_ip and street == "flop":
            action = "チェック（ドンクベットはしない）"
            size_note = "フロップ先手はオリジナルレイザーに一度アクションを回すのが基本"
        elif tier == 1:
            bet_amt = min(round(pot_bb * 0.60, 1), eff_stack_bb)
            action = f"ベット（ポット60% / 約 {bet_amt}BB）"
            size_note = "相手がチェックで弱さを見せたため強い役でバリューを取る"
        elif tier == 3:
            bet_amt = min(round(pot_bb * 0.50, 1), eff_stack_bb)
            action = f"ベット（セミブラフ・ポット50% / 約 {bet_amt}BB）"
            size_note = f"相手のチェックに対してアウツ {outs}枚のドローで仕掛ける"
        else:
            action = "チェック（チェックバック）"
            size_note = "無料で次のカードを見る、または安全にショーダウンへ向かう"

    return {
        "spr": spr,
        "position_advantage": pos_adv,
        "required_equity_pct": None,
        "draw_equity_pct": min(outs * (4 if street == "flop" else 2), 65) if outs > 0 else 0,
        "recommended_action": action,
        "recommended_size": size_note,
    }


# ============================================================
# メイン統合関数（UI直接呼び出し ＆ AIツール呼び出し共通）
# ============================================================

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
    """手札・ボード・ポット状況から役・Tier・アウツ・IP/OOP・SPR・オッズ・推奨アクションを一括算出する。

    Args:
        hero_hand: 自分の手札2枚（例："K♠ Q♠", "AsKd"）
        board: ボードのカード3〜5枚（例："K♦ 8♣ 3♥"）
        hero_position: 自分のポジション（UTG, HJ, CO, BTN, SB, BB）
        villain_position: 相手のポジション（UTG, HJ, CO, BTN, SB, BB）
        pot_type: ポットの種類（"SRP" または "3bet"）
        is_aggressor: 自分がプリフロップのオリジナルレイザーなら True、コール側なら False
        pot_bb: 現在のポット額（BB）
        eff_stack_bb: 有効スタック（BB）
        villain_bet_bb: 相手の直前のベット額（BB）。相手がチェックまたは自分が先手なら 0.0
    """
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
    hand_info = _evaluate_hand_and_draws(hero, board_cards, street)
    strat_info = _decide_postflop_strategy(
        street=street,
        tier=hand_info["tier"],
        outs=hand_info["primary_draw_outs"],
        board_info=board_info,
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
        f"手札 `{h_str}` / ボード `{b_str}` → 役: **{hand_info['made_hand']}**（Tier