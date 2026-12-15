import inspect
import os
import time
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import ClientError, ServerError

import calc
import postflop
import preflop

st.set_page_config(page_title="ポーカー初心者GTOサポートBot", page_icon="♠️", layout="wide")
st.markdown('<meta name="google" content="notranslate">', unsafe_allow_html=True)

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY") or st.secrets.get("GEMINI_API_KEY", "")
client = genai.Client(api_key=api_key)

RANKS_LIST = ["A", "K", "Q", "J", "T", "9", "8", "7", "6", "5", "4", "3", "2"]
SUITS_LIST = ["♠", "♥", "♦", "♣"]
POS_LIST = ["UTG", "HJ", "CO", "BTN", "SB", "BB"]


def get_admin_password() -> str:
    """ローカル(.env)またはクラウド(st.secrets)から管理者パスワードを取得する。"""
    pw = os.getenv("ADMIN_PASSWORD", "")
    if not pw:
        try:
            pw = st.secrets.get("ADMIN_PASSWORD", "")
        except Exception:
            pw = ""
    return pw


RULES_TEXT = Path("rules.md").read_text(encoding="utf-8")

SYSTEM_INSTRUCTION = f"""
あなたはポーカー初心者向けのGTO簡易戦略コーチです。
必ず提供された【Python判定結果】および【ツール・簡易GTOルール表】だけを根拠にして回答してください。
エクスプロイト（相手の癖や傾向を読む調整）は一切提案しないでください。

【回答のルール】
1. 結論（推奨アクションと具体的なBB数やポット比サイズ）を最初に1行で伝える。
2. プリフロップの判定結果が提示された場合、その `action` と `recommended_size` が絶対的な正解であり、たとえ弱い手であってもポーカーの一般常識で勝手に書き換えてはならない。相手がリンプ（1BBコール参加）してきた場面（`vs_limp`）は、自分のオープンレンジ（BBはCOオープン基準）のハンドで3.5BBへアイソレーションレイズする。
3. マーク（スート）が指定されておらず結果が分かれる場合は、次の形式で箇条書きにする：
   - **同じマーク（スーテッド）の場合：** ○○
   - **違うマーク（オフスート）の場合：** ○○
4. フロップ以降の自由質問では、必ず `analyze_postflop_full` を1回呼び出して役・Tier・アウツ・IP/OOP・SPR・オッズ・推奨アクションを一括確定させてから答えること（自分で暗算しない）。
5. 理由は専門用語（ポラライズ、レンジアドバンテージ、EV、MDF、SPRなど）をそのまま使わず、初心者にも分かる自然な日本語で2〜3行にまとめる。
6. 自由質問に判断必須の情報が抜けている場合のみ、足りない情報だけを短く聞き返す。

---
{RULES_TEXT}
"""


def _safe_preflop_lookup(hero_pos: str, hand: str, sit_code: str, villain_pos: str = "") -> dict:
    """preflop.lookup_preflop_action の引数定義に合わせて安全に直接実行する。"""
    sig = inspect.signature(preflop.lookup_preflop_action)
    kwargs = {}
    for name in sig.parameters:
        if "hero" in name or name == "position":
            kwargs[name] = hero_pos
        elif "villain" in name or "opponent" in name:
            kwargs[name] = villain_pos
        elif "hand" in name or "card" in name:
            kwargs[name] = hand
        elif "sit" in name or "cat" in name or "spot" in name:
            kwargs[name] = sit_code
    return preflop.lookup_preflop_action(**kwargs)


def _stream_gemini_text(contents_list: list, sys_inst: str):
    """ツール不要の1往復呼び出しをストリーミングで出力するジェネレータ。"""
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    last_err = None
    for model_name in models_to_try:
        try:
            stream = client.models.generate_content_stream(
                model=model_name,
                contents=contents_list,
                config=types.GenerateContentConfig(
                    system_instruction=sys_inst,
                ),
            )
            for chunk in stream:
                if chunk.text:
                    yield chunk.text
            return
        except ServerError as e:
            last_err = e
            if "503" in str(e):
                time.sleep(1.5)
                continue
            raise
        except ClientError as e:
            last_err = e
            if "429" in str(e):
                yield "⚠️ 現在アクセスが集中しています。数秒おいてもう一度お試しください。"
                return
            raise
    if last_err:
        yield "⚠️ 現在Google側のサーバーが混雑しています。数秒おいてもう一度送信してください。"


# ============================================================
# サイドバー：会話リセット ＆ 管理者ロック解除
# ============================================================
if "is_admin" not in st.session_state:
    st.session_state.is_admin = False

with st.sidebar:
    if st.button("新しいハンドを相談（会話リセット）", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    with st.expander("🔐 管理者設定（レンジ編集ロック）"):
        admin_pw = get_admin_password()
        if not admin_pw:
            st.caption("現在「閲覧専用モード」に固定されています。")
        elif st.session_state.is_admin:
            st.success("編集ロック解除中（変更は自動保存されます）")
            if st.button("編集をロックして閲覧専用に戻す", use_container_width=True):
                st.session_state.is_admin = False
                st.rerun()
        else:
            st.caption("現在は他人が編集できない閲覧専用状態です。")
            input_pw = st.text_input("管理者パスワード", type="password", key="admin_pw_input")
            if st.button("ロック解除", use_container_width=True):
                if input_pw == admin_pw:
                    st.session_state.is_admin = True
                    st.rerun()
                else:
                    st.error("パスワードが違います")

# ============================================================
# メイン画面
# ============================================================
st.title("ポーカー初心者GTOサポートBot")

tab_label_range = (
    "📊 プリフロップ表の編集（ロック解除中）"
    if st.session_state.is_admin
    else "📊 プリフロップ表の確認（閲覧専用）"
)

mode = st.radio(
    "モード切替",
    ["💬 チャット相談", tab_label_range],
    horizontal=True,
    label_visibility="collapsed",
)

# ============================================================
# モード1：チャット相談（高速ボタン入力UI ＋ 自由チャット欄）
# ============================================================
if mode == "💬 チャット相談":
    if "messages" not in st.session_state:
        st.session_state.messages = []

    ui_submitted_data = None

    with st.expander("🃏 ハンド状況を入力して相談する（ボタン選択式・高速判定）", expanded=True):
        street = st.radio(
            "現在のストリート",
            ["プリフロップ", "フロップ", "ターン", "リバー"],
            horizontal=True,
        )

        if street == "プリフロップ":
            col_p1, col_p2 = st.columns(2)
            with col_p1:
                hero_pos = st.selectbox("自分のポジション", POS_LIST, index=3)
            with col_p2:
                eff_stack = st.number_input("有効スタック（BB）", min_value=1.0, max_value=500.0, value=100.0, step=0.5)
            pot_type = "SRP"
        else:
            col_p1, col_p2, col_p3 = st.columns(3)
            with col_p1:
                hero_pos = st.selectbox("自分のポジション", POS_LIST, index=3)
            with col_p2:
                pot_type_label = st.selectbox("ポットの種類", ["通常ポット（SRP）", "3betポット"])
                pot_type = "3bet" if "3bet" in pot_type_label else "SRP"
            with col_p3:
                eff_stack = st.number_input(
                    "有効スタック（BB）",
                    min_value=1.0,
                    max_value=500.0,
                    value=97.5 if pot_type == "SRP" else 90.0,
                    step=0.5,
                )

        st.markdown("**自分の手札**")
        hc1, hc2 = st.columns(2)
        with hc1:
            c1_a, c1_b = st.columns(2)
            h1_r = c1_a.selectbox("1枚目 数字", RANKS_LIST, index=0, key="h1_r")
            h1_s = c1_b.selectbox("1枚目 マーク", SUITS_LIST, index=0, key="h1_s")
        with hc2:
            c2_a, c2_b = st.columns(2)
            h2_r = c2_a.selectbox("2枚目 数字", RANKS_LIST, index=1, key="h2_r")
            h2_s = c2_b.selectbox("2枚目 マーク", SUITS_LIST, index=0, key="h2_s")
        hero_card1 = f"{h1_r}{h1_s}"
        hero_card2 = f"{h2_r}{h2_s}"

        board_cards: list[str] = []
        situation_text = ""
        pf_params = {}
        post_params = {}

        if street == "プリフロップ":
            st.markdown("**プリフロップの状況**")
            hero_idx = POS_LIST.index(hero_pos)

            sit_options = []
            if hero_pos != "BB":
                sit_options.append("誰もレイズしていない（オープン判断 / RFI）")
            if hero_idx > 0:
                sit_options.append("相手がリンプ（1BBコール）してきた（vs Limp）")
                sit_options.append("相手がオープンレイズした（vs RFI）")
            if hero_pos != "BB":
                sit_options.append("自分のオープンに相手が3betしてきた（vs 3bet）")
            sit_options.append("自分の3betに相手が4betしてきた（vs 4bet）")

            pf_sit = st.selectbox("シチュエーション", sit_options)

            if "RFI）" in pf_sit and "vs" not in pf_sit:
                villain_pos = ""
                sit_code = "rfi"
                situation_text = f"プリフロップ / RFI / 自分: {hero_pos} / 手札: {hero_card1} {hero_card2} / スタック: {eff_stack}BB"
            elif "vs Limp" in pf_sit:
                valid_villains = POS_LIST[:hero_idx]
                villain_pos = st.selectbox("リンプしてきた相手のポジション", valid_villains)
                sit_code = "vs_limp"
                situation_text = f"プリフロップ / vs {villain_pos}リンプ（1BBコール参加） / 自分: {hero_pos} / 手札: {hero_card1} {hero_card2} / スタック: {eff_stack}BB"
            elif "vs RFI" in pf_sit:
                valid_villains = POS_LIST[:hero_idx]
                villain_pos = st.selectbox("オープンした相手のポジション", valid_villains)
                sit_code = "vs_rfi"
                situation_text = f"プリフロップ / vs {villain_pos}オープン / 自分: {hero_pos} / 手札: {hero_card1} {hero_card2} / スタック: {eff_stack}BB"
            elif "vs 3bet" in pf_sit:
                valid_villains = POS_LIST[hero_idx + 1 :]
                villain_pos = st.selectbox("3betしてきた相手のポジション", valid_villains)
                sit_code = "vs_3bet"
                situation_text = f"プリフロップ / vs {villain_pos} 3bet / 自分: {hero_pos} / 手札: {hero_card1} {hero_card2} / スタック: {eff_stack}BB"
            else:
                valid_villains = [p for p in POS_LIST if p != hero_pos]
                villain_pos = st.selectbox("4betしてきた相手のポジション", valid_villains)
                sit_code = "vs_4bet"
                situation_text = f"プリフロップ / vs {villain_pos} 4bet / 自分: {hero_pos} / 手札: {hero_card1} {hero_card2} / スタック: {eff_stack}BB"

            pf_params = {
                "hero_pos": hero_pos,
                "hand": f"{hero_card1} {hero_card2}",
                "sit_code": sit_code,
                "villain_pos": villain_pos,
            }

        else:
            st.markdown("**ボードカード**")
            fc1, fc2, fc3 = st.columns(3)
            with fc1:
                b1_a, b1_b = st.columns(2)
                f1_r = b1_a.selectbox("F1 数字", RANKS_LIST, index=1, key="f1_r")
                f1_s = b1_b.selectbox("F1 マーク", SUITS_LIST, index=2, key="f1_s")
            with fc2:
                b2_a, b2_b = st.columns(2)
                f2_r = b2_a.selectbox("F2 数字", RANKS_LIST, index=6, key="f2_r")
                f2_s = b2_b.selectbox("F2 マーク", SUITS_LIST, index=3, key="f2_s")
            with fc3:
                b3_a, b3_b = st.columns(2)
                f3_r = b3_a.selectbox("F3 数字", RANKS_LIST, index=11, key="f3_r")
                f3_s = b3_b.selectbox("F3 マーク", SUITS_LIST, index=1, key="f3_s")
            board_cards.extend([f"{f1_r}{f1_s}", f"{f2_r}{f2_s}", f"{f3_r}{f3_s}"])

            if street in ("ターン", "リバー"):
                tr1, tr2 = st.columns(2)
                with tr1:
                    t_a, t_b = st.columns(2)
                    t_r = t_a.selectbox("ターン 数字", RANKS_LIST, index=8, key="t_r")
                    t_s = t_b.selectbox("ターン マーク", SUITS_LIST, index=0, key="t_s")
                    board_cards.append(f"{t_r}{t_s}")
                if street == "リバー":
                    with tr2:
                        r_a, r_b = st.columns(2)
                        rv_r = r_a.selectbox("リバー 数字", RANKS_LIST, index=12, key="rv_r")
                        rv_s = r_b.selectbox("リバー マーク", SUITS_LIST, index=2, key="rv_s")
                        board_cards.append(f"{rv_r}{rv_s}")

            st.markdown("**ポットとアクション状況**")
            pc1, pc2, pc3 = st.columns(3)
            with pc1:
                valid_villains = [p for p in POS_LIST if p != hero_pos]
                villain_pos = st.selectbox("相手のポジション", valid_villains, index=len(valid_villains) - 1)
            with pc2:
                default_pot = 6.5 if pot_type == "SRP" else 20.5
                pot_bb = st.number_input("現在のポット額（BB）", min_value=0.5, max_value=500.0, value=default_pot, step=0.5)
            with pc3:
                aggressor_label = st.selectbox(
                    "プリフロップの主導権",
                    ["自分がオリジナルレイザー", "自分がコール側（ディフェンス）"],
                )
                is_aggressor = "オリジナル" in aggressor_label

            ac1, ac2 = st.columns(2)
            with ac1:
                villain_act = st.radio(
                    "相手の直前のアクション",
                    ["チェック（または自分が先手）", "ベットしてきた"],
                    horizontal=True,
                )
            villain_bet_bb = 0.0
            with ac2:
                if villain_act == "ベットしてきた":
                    villain_bet_bb = st.number_input(
                        "相手のベット額（BB）",
                        min_value=0.5,
                        max_value=500.0,
                        value=round(pot_bb * 0.33, 1),
                        step=0.5,
                    )

            act_desc = (
                f"相手が {villain_bet_bb}BB ベット（元ポット {pot_bb}BB）"
                if villain_act == "ベットしてきた"
                else f"相手チェック（ポット {pot_bb}BB）"
            )
            situation_text = (
                f"{street}（{pot_type}） / 自分: {hero_pos} vs 相手: {villain_pos}（{aggressor_label}） / "
                f"手札: {hero_card1} {hero_card2} / ボード: {' '.join(board_cards)} / "
                f"スタック: {eff_stack}BB / {act_desc}"
            )
            post_params = {
                "hero_hand": f"{hero_card1} {hero_card2}",
                "board": " ".join(board_cards),
                "hero_position": hero_pos,
                "villain_position": villain_pos,
                "pot_type": pot_type,
                "is_aggressor": is_aggressor,
                "pot_bb": pot_bb,
                "eff_stack_bb": eff_stack,
                "villain_bet_bb": villain_bet_bb,
            }

        all_cards = [hero_card1, hero_card2] + board_cards
        has_duplicate = len(set(all_cards)) != len(all_cards)

        btn_col1, btn_col2 = st.columns([2, 3])
        with btn_col1:
            reset_before_send = st.checkbox("新しいハンドとして送信（前の履歴をリセット）", value=True)
        with btn_col2:
            submitted = st.button("🚀 この状況でAIコーチに相談する", type="primary", use_container_width=True)

        if submitted:
            if has_duplicate:
                st.error("⚠️ 同じカード（数字とマークの組み合わせ）が重複しています。別のカードに変更してください。")
            else:
                if reset_before_send:
                    st.session_state.messages = []
                ui_submitted_data = {
                    "street": street,
                    "situation_text": situation_text,
                    "pf_params": pf_params,
                    "post_params": post_params,
                }

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("logs"):
                with st.expander("Python判定・計算の実行結果（検算用）"):
                    for item in msg["logs"]:
                        st.markdown(f"- {item}")

    if ui_submitted_data is not None:
        user_display = f"【状況入力】{ui_submitted_data['situation_text']}"
        st.session_state.messages.append({"role": "user", "content": user_display})
        with st.chat_message("user"):
            st.markdown(user_display)

        preflop.last_lookups.clear()
        postflop.last_analyses.clear()
        calc.last_calculations.clear()

        if ui_submitted_data["street"] == "プリフロップ":
            py_result = _safe_preflop_lookup(**ui_submitted_data["pf_params"])
        else:
            py_result = postflop.analyze_postflop_full(**ui_submitted_data["post_params"])

        logs_used = (
            list(preflop.last_lookups)
            + list(postflop.last_analyses)
            + list(calc.last_calculations)
        )

        history = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part.from_text(text=m["content"])],
            )
            for m in st.session_state.messages[:-1]
        ]
        grounded_prompt = (
            f"{user_display}\n\n"
            f"【Pythonエンジンによる確定判定結果】\n{py_result}\n\n"
            "上記の確定判定結果の結論・数値・サイズを一切変えずに、初心者にも分かりやすく1行目の結論と2〜3行の理由で回答してください。"
        )
        history.append(types.Content(role="user", parts=[types.Part.from_text(text=grounded_prompt)]))

        with st.chat_message("assistant"):
            reply = st.write_stream(_stream_gemini_text(history, SYSTEM_INSTRUCTION))
            if logs_used:
                with st.expander("Python判定・計算の実行結果（検算用）"):
                    for item in logs_used:
                        st.markdown(f"- {item}")

        st.session_state.messages.append(
            {"role": "assistant", "content": reply, "logs": logs_used}
        )

    chat_prompt = st.chat_input("追加の質問や自由入力（例：UTGがリンプしてきてBTNでAJo、どうする？）")
    if chat_prompt:
        st.session_state.messages.append({"role": "user", "content": chat_prompt})
        with st.chat_message("user"):
            st.markdown(chat_prompt)

        history = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part.from_text(text=m["content"])],
            )
            for m in st.session_state.messages
        ]

        models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
        reply = None

        with st.spinner("状況を確認＆統合計算中..."):
            for model_name in models_to_try:
                try:
                    preflop.last_lookups.clear()
                    postflop.last_analyses.clear()
                    calc.last_calculations.clear()

                    response = client.models.generate_content(
                        model=model_name,
                        contents=history,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_INSTRUCTION,
                            tools=[
                                preflop.lookup_preflop_action,
                                postflop.analyze_postflop_full,
                            ],
                        ),
                    )
                    reply = response.text or "回答を生成できませんでした。"
                    break
                except ServerError as e:
                    if "503" in str(e):
                        time.sleep(1.5)
                        continue
                    raise
                except ClientError as e:
                    if "429" in str(e):
                        reply = "⚠️ 現在アクセスが集中しています。数秒おいてもう一度お試しください。"
                        break
                    raise

        if reply is None:
            st.warning("現在Google側のサーバーが大変混雑しています。数秒おいてもう一度送信してください。")
        else:
            logs_used = (
                list(preflop.last_lookups)
                + list(postflop.last_analyses)
                + list(calc.last_calculations)
            )
            st.session_state.messages.append(
                {"role": "assistant", "content": reply, "logs": logs_used}
            )

            with st.chat_message("assistant"):
                st.markdown(reply)
                if logs_used:
                    with st.expander("Python判定・計算の実行結果（検算用）"):
                        for item in logs_used:
                            st.markdown(f"- {item}")


# ============================================================
# モード2：13×13 プリフロップ表（通常は閲覧専用 / 管理者のみ編集可能）
# ============================================================
else:
    ranges = preflop.load_ranges()

    CATEGORY_LABELS = {
        "rfi": "RFI（オープンレイズ）",
        "vs_limp": "vs Limp（リンプに対する3.5BBレイズ）",
        "vs_rfi": "vs RFI（相手のオープンに対する対応）",
        "vs_3bet": "vs 3bet（自分のオープンに3betされた対応）",
        "vs_4bet": "vs 4bet（自分の3betに4betされた対応）",
    }

    col_cat, col_spot = st.columns(2)
    with col_cat:
        category = st.selectbox(
            "状況カテゴリ",
            options=[k for k in CATEGORY_LABELS.keys() if k in ranges],
            format_func=lambda k: CATEGORY_LABELS[k],
        )
    with col_spot:
        spot_keys = list(ranges[category].keys())
        spot_key = st.selectbox("ポジション・スポット", options=spot_keys)

    spot = ranges[category][spot_key]
    raise_set = set(spot["raise"])
    call_set = set(spot["call"])
    stats = preflop.calc_range_stats(spot["raise"], spot["call"])

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("🟥 レイズ", f"{stats['raise_pct']}%")
    m2.metric("🟩 コール", f"{stats['call_pct']}%")
    m3.metric("⬜ フォールド（BBはチェック）" if category == "vs_limp" else "⬜ フォールド", f"{stats['fold_pct']}%")
    m4.metric("推奨レイズ額", spot.get("size", "-"))

    matrix = preflop.get_13x13_matrix()

    # パターンA：通常ユーザー（閲覧専用・編集不可）
    if not st.session_state.is_admin:
        table_html = [
            """
            <style>
            .gto-grid {
                width: 100%;
                max-width: 720px;
                border-collapse: collapse;
                table-layout: fixed;
                margin-top: 0.5rem;
                user-select: none;
            }
            .gto-grid td {
                border: 1px solid #ffffff;
                text-align: center;
                padding: 8px 2px;
                font-size: 13px;
                font-weight: 700;
                border-radius: 3px;
            }
            .cell-raise { background-color: #d9534f; color: #ffffff; }
            .cell-call  { background-color: #3da35d; color: #ffffff; }
            .cell-fold  { background-color: #eceff1; color: #455a64; }
            </style>
            <table class="gto-grid">
            """
        ]
        for row in matrix:
            table_html.append("<tr>")
            for hand in row:
                if hand in raise_set:
                    cls = "cell-raise"
                elif hand in call_set:
                    cls = "cell-call"
                else:
                    cls = "cell-fold"
                table_html.append(f'<td class="{cls}">{hand}</td>')
            table_html.append("</tr>")
        table_html.append("</table>")

        st.markdown("".join(table_html), unsafe_allow_html=True)
        st.caption("※右上＝スーテッド（s）、左下＝オフスート（o）、対角線＝ポケットペア。この表は閲覧専用に固定されています。")

    # パターンB：管理者（ロック解除中のみクリック編集可能）
    else:
        brush_options = ["🟥 レイズ（塗る / 消す）", "⬜ フォールドにする"]
        if category not in ("rfi", "vs_limp"):
            brush_options.insert(1, "🟩 コール（塗る / 消す）")

        brush = st.radio(
            "マスをクリックしたときの操作（クリックすると即座に保存されます）",
            brush_options,
            horizontal=True,
        )

        css_rules = [
            """
            div[class*="st-key-cell_"] button {
                width: 100% !important;
                padding: 0.15rem 0 !important;
                min-height: 2.1rem !important;
                font-size: 0.78rem !important;
                font-weight: 700 !important;
                border-radius: 4px !important;
                line-height: 1.1 !important;
            }
            """
        ]
        for row in matrix:
            for hand in row:
                if hand in raise_set:
                    css_rules.append(
                        f".st-key-cell_{hand} button {{"
                        "background-color: #d9534f !important; color: #ffffff !important; border: 1px solid #b52b27 !important;}"
                    )
                elif hand in call_set:
                    css_rules.append(
                        f".st-key-cell_{hand} button {{"
                        "background-color: #3da35d !important; color: #ffffff !important; border: 1px solid #2b7a44 !important;}"
                    )
                else:
                    css_rules.append(
                        f".st-key-cell_{hand} button {{"
                        "background-color: #eceff1 !important; color: #37474f !important; border: 1px solid #cfd8dc !important;}"
                    )
        st.markdown(f"<style>{''.join(css_rules)}</style>", unsafe_allow_html=True)

        for r in range(13):
            cols = st.columns(13, gap="small")
            for c in range(13):
                hand = matrix[r][c]
                if cols[c].button(hand, key=f"cell_{hand}"):
                    if brush.startswith("🟥"):
                        if hand in raise_set:
                            raise_set.remove(hand)
                        else:
                            raise_set.add(hand)
                            call_set.discard(hand)
                    elif brush.startswith("🟩"):
                        if hand in call_set:
                            call_set.remove(hand)
                        else:
                            call_set.add(hand)
                            raise_set.discard(hand)
                    else:
                        raise_set.discard(hand)
                        call_set.discard(hand)

                    spot["raise"] = sorted(raise_set)
                    spot["call"] = sorted(call_set)
                    preflop.save_ranges(ranges)
                    st.rerun()

        st.caption("※右上＝スーテッド（s）、左下＝オフスート（o）、対角線＝ポケットペア。")

        with st.expander("⚙️ 補助ツール（推奨サイズの変更 / 短縮記法で一括反映 / 初期値リセット）"):
            new_size = st.text_input("推奨レイズ額の表記", value=spot.get("size", ""))
            if st.button("レイズ額を保存"):
                spot["size"] = new_size
                preflop.save_ranges(ranges)
                st.success(f"推奨レイズ額を「{new_size}」に更新しました。")
                st.rerun()

            if category == "vs_limp":
                st.divider()
                if st.button("最新のRFI（オープン）レンジを全ポジションのvs Limpへ同期する"):
                    preflop.sync_vs_limp_with_rfi()
                    st.success("最新のRFIレンジを vs Limp（3.5BB）へ同期しました。")
                    st.rerun()

            st.divider()
            st.markdown("**短縮記法でまとめて反映**（例：`66+, A5s+, KTs+, AJo+`）")
            bulk_raise = st.text_input("レイズに追加・上書きするレンジ（空欄なら変更なし）", key="bulk_r")
            bulk_call = ""
            if category not in ("rfi", "vs_limp"):
                bulk_call = st.text_input("コールに上書きするレンジ（空欄なら変更なし）", key="bulk_c")
            if st.button("短縮記法で上書き保存"):
                if bulk_raise.strip():
                    spot["raise"] = preflop.expand_range(bulk_raise)
                if bulk_call.strip():
                    r_tmp = set(spot["raise"])
                    spot["call"] = [h for h in preflop.expand_range(bulk_call) if h not in r_tmp]
                preflop.save_ranges(ranges)
                st.success("レンジを上書き保存しました。")
                st.rerun()

            st.divider()
            if st.button("このスポットだけ初期値に戻す"):
                preflop.reset_spot_to_default(category, spot_key)
                st.success("初期レンジに戻しました。")
                st.rerun()