# 実行された計算内容を画面で確認するための記録リスト
last_calculations: list[str] = []


def calculate_bet_and_spr(pot_bb: float, effective_stack_bb: float) -> dict:
    """現在のポット額と残りスタックから、SPRと推奨ベット額（33%・66%）を計算する。

    Args:
        pot_bb: 現在のポット額（BB単位）
        effective_stack_bb: 自分と相手のうち少ない方の残りスタック（BB単位）
    """
    if pot_bb <= 0 or effective_stack_bb <= 0:
        return {"error": "ポット額と残りスタックは0より大きい数値で指定してください。"}

    spr = round(effective_stack_bb / pot_bb, 2)
    bet_33 = round(min(pot_bb * 0.33, effective_stack_bb), 1)
    bet_66 = round(min(pot_bb * 0.66, effective_stack_bb), 1)
    is_committed = spr <= 3.0

    result = {
        "pot_bb": pot_bb,
        "effective_stack_bb": effective_stack_bb,
        "spr": spr,
        "bet_33_bb": bet_33,
        "bet_66_bb": bet_66,
        "is_committed_spr": is_committed,
        "spr_advice": (
            "SPRが3以下のため、トップペア以上（Tier 1）はオールインされても降りない基準"
            if is_committed
            else "スタックに余裕があるため、状況に応じて慎重に判断する"
        ),
    }

    last_calculations.append(
        f"**[ベット・SPR計算]** ポット `{pot_bb}BB` / 残りスタック `{effective_stack_bb}BB` "
        f"→ SPR: `{spr}` / 33%額: `{bet_33}BB` / 66%額: `{bet_66}BB`"
    )
    return result


def calculate_call_odds(
    pot_before_bet_bb: float,
    bet_to_call_bb: float,
    outs: int,
    street: str,
) -> dict:
    """相手のベットに対してコールすべきか判断するため、ポットオッズとドロー勝率を計算する。

    Args:
        pot_before_bet_bb: 相手がベットする前のポット額（BB単位）
        bet_to_call_bb: 相手が打ってきたベット額・自分がコールするのに必要な額（BB単位）
        outs: 自分のドローが完成する残りカード枚数（フラッシュドロー=9、オープンエンド=8、ドローなし=0）
        street: 現在のストリート（"flop" または "turn"）
    """
    if pot_before_bet_bb <= 0 or bet_to_call_bb <= 0:
        return {"error": "ポット額とベット額は0より大きい数値で指定してください。"}

    bet_ratio_pct = round((bet_to_call_bb / pot_before_bet_bb) * 100, 1)
    total_pot_after_call = pot_before_bet_bb + (bet_to_call_bb * 2)
    required_equity_pct = round((bet_to_call_bb / total_pot_after_call) * 100, 1)
    mdf_pct = round((pot_before_bet_bb / (pot_before_bet_bb + bet_to_call_bb)) * 100, 1)

    multiplier = 4 if street.lower() == "flop" else 2
    draw_equity_pct = min(outs * multiplier, 100) if outs > 0 else 0
    draw_call_ok = draw_equity_pct >= required_equity_pct if outs > 0 else None

    result = {
        "opponent_bet_ratio_pct": bet_ratio_pct,
        "required_equity_pct": required_equity_pct,
        "mdf_pct": mdf_pct,
        "outs": outs,
        "street": street,
        "draw_equity_pct": draw_equity_pct,
        "draw_call_ok": draw_call_ok,
    }

    log = (
        f"**[オッズ計算]** 元ポット `{pot_before_bet_bb}BB` に対し `{bet_to_call_bb}BB`（ポット比 `{bet_ratio_pct}%`）のベット "
        f"→ 必要勝率: `{required_equity_pct}%`"
    )
    if outs > 0:
        judge = "コール有利" if draw_call_ok else "オッズ不足（フォールド寄り）"
        log += f" / ドロー概算勝率({outs}アウツ): `{draw_equity_pct}%` → **{judge}**"
    last_calculations.append(log)

    return result