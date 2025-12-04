import sqlite3
from datetime import datetime
import pytz
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ==== Config ====
BOT_TOKEN = "8301528097:AAHN01N-txVovo49afw-eBSshrLrFeOj8a4"
TZ = pytz.timezone("Asia/Ho_Chi_Minh")
DB_PATH = "activity.db"

# ==== Danh sách tên hợp lệ ====
VALID_NAMES = [
    "阿杯","王龙","一飞","阮中","孟军","冰雪","阿寿","王芳","玫瑰","柠檬","桃子","胜胜","阮龙","方方","小漫","英勇",
    "啊玉","蛋蛋","小禄","奇异","阿蓝","清扬","旺旺","氏云","家伟","红德","越貞","映容","光荣","俊哲","菠萝","雪丽",
    "张友","祥毅","阮明","英英","橘子","李子","若汐","金麦","兰香","志强","玉秀","小明","黄德","飞飞","阮越","海棠",
    "十二","小虎","幽灵","次次","浩天","心福","健康","八月","欧阳","何芳","小娟","天明","阮英","可乐","重心","黄明",
    "陈皇","九八","春天","黄福","莫辉","文书","小玉","兰金","方源","阿山","中岳","乐乐","小潘","小草","万万","力威",
    "捷豹","北洋","开开","佳琳","兰花","小跌","莫英","青岛","小星","冰萱","阿达","鸿图","黄米","辰林","文交","九九",
    "安安","小军","阿博","胡楠","彩红","甜甜","艳芳","沛旋","庭台","怡佳","亲容"
]

# ==== DB init ====
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT,
            type TEXT CHECK(type IN ('eat','wc','work')),
            start_ts TEXT,
            end_ts TEXT,
            day TEXT
        )
    """)
    conn.commit()
    conn.close()

# ==== Handler tin nhắn ====
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    now = datetime.now(TZ)
    today = now.date().isoformat()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    matched_name = None
    for name in VALID_NAMES:
        if name in text:
            matched_name = name
            break

    if not matched_name:
        conn.close()
        return

    # 上班
    if "上班" in text:
        cur.execute("SELECT COUNT(*) FROM activity WHERE full_name=? AND type='work' AND day=?", (matched_name, today))
        if cur.fetchone()[0] == 0:
            cur.execute("INSERT INTO activity (full_name,type,start_ts,day) VALUES (?,?,?,?)",
                        (matched_name, "work", now.isoformat(), today))
            conn.commit()
            if now.time() > datetime.strptime("07:40", "%H:%M").time():
                await update.message.reply_text(f"🚨 {matched_name} đi làm muộn!")
            else:
                await update.message.reply_text(f"✅ {matched_name} đã chấm công đúng giờ.")
        else:
            await update.message.reply_text(f"📌 {matched_name} đã chấm công hôm nay rồi.")

    # 吃饭 / wc
    elif "吃饭" in text or "wc" in text:
        act_type = "eat" if "吃饭" in text else "wc"
        limit = 3 if act_type == "eat" else 4

        cur.execute(
            "SELECT COUNT(*) FROM activity WHERE full_name=? AND type=? AND day=? AND end_ts IS NOT NULL",
            (matched_name, act_type, today)
        )
        count_done = cur.fetchone()[0]

        if count_done >= limit:
            await update.message.reply_text(f"🚫 {matched_name} đã hết lượt đi {act_type} hôm nay.")
        else:
            cur.execute(
                "INSERT INTO activity (full_name,type,start_ts,day) VALUES (?,?,?,?)",
                (matched_name, act_type, now.isoformat(), today)
            )
            conn.commit()
            remain = max(0, limit - (count_done + 1))

            keyboard = [[InlineKeyboardButton("✅ Tôi đã về", callback_data=f"return_{act_type}_{matched_name}")]]
            reply_markup = InlineKeyboardMarkup(keyboard)

            await update.message.reply_text(
                f"{matched_name} đã đánh thẻ đi {'ăn cơm' if act_type == 'eat' else 'wc'}\n"
                f"Tổng số lượt {act_type} còn lại: {remain}\n"
                f"{'🍽️ Chúc bạn ăn ngon!' if act_type == 'eat' else '🚻 Chúc bạn đi vui vẻ!'}",
                reply_markup=reply_markup
            )

    # 下班
    elif "下班" in text:
        await update.message.reply_text(
            f"🌙 Cảm ơn {matched_name} vì một ngày làm việc chăm chỉ, chúc bạn về nhà ăn ngon ngủ ngon!"
        )

    conn.close()

# ==== Handler nút bấm ====
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return
    await query.answer()

    data = query.data.split("_")
    if len(data) < 3:
        await query.edit_message_text("Dữ liệu nút không hợp lệ.")
        return

    act_type, matched_name = data[1], data[2]
    now = datetime.now(TZ)
    today = now.date().isoformat()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # phiên chưa kết thúc gần nhất
    cur.execute("""
        SELECT id,start_ts FROM activity
        WHERE full_name=? AND type=? AND day=? AND end_ts IS NULL
        ORDER BY start_ts DESC LIMIT 1
    """, (matched_name, act_type, today))
    row = cur.fetchone()

    if not row:
        await query.edit_message_text("Không tìm thấy phiên đang hoạt động để kết thúc.")
        conn.close()
        return

    act_id, start_ts = row
    start_time = datetime.fromisoformat(start_ts)
    duration_sec = (now - start_time).total_seconds()
    duration_min = int(duration_sec // 60)
    duration_remain = int(duration_sec % 60)

    # cập nhật end_ts
    cur.execute("UPDATE activity SET end_ts=? WHERE id=?", (now.isoformat(), act_id))
    conn.commit()

    # tổng thời gian hôm nay
    cur.execute(
        "SELECT start_ts,end_ts FROM activity WHERE full_name=? AND day=? AND end_ts IS NOT NULL",
        (matched_name, today)
    )
    rows_today = cur.fetchall()
    total_today_sec = sum(
        (datetime.fromisoformat(e) - datetime.fromisoformat(s)).total_seconds()
        for s, e in rows_today
    )
    total_today_min = int(total_today_sec // 60)
    total_today_rem = int(total_today_sec % 60)

    # tổng thời gian tuần này (ISO week)
    week_num = now.isocalendar()[1]
    cur.execute(
        "SELECT start_ts,end_ts FROM activity WHERE full_name=? AND end_ts IS NOT NULL",
        (matched_name,)
    )
    rows_all = cur.fetchall()
    total_week_sec = 0
    for s, e in rows_all:
        d_date = datetime.fromisoformat(s).date()
        if d_date.isocalendar()[1] == week_num:
            total_week_sec += (datetime.fromisoformat(e) - datetime.fromisoformat(s)).total_seconds()
    total_week_min = int(total_week_sec // 60)
    total_week_rem = int(total_week_sec % 60)

    # lượt còn lại hôm nay cho loại hiện tại
    limit = 3 if act_type == "eat" else 4
    cur.execute(
        "SELECT COUNT(*) FROM activity WHERE full_name=? AND type=? AND day=? AND end_ts IS NOT NULL",
        (matched_name, act_type, today)
    )
    count_done = cur.fetchone()[0]
    remain = max(0, limit - count_done)

    # kiểm tra muộn
    max_duration = 30 if act_type == "eat" else 10
    late_msg = ""
    if duration_sec > max_duration * 60:
        extra = duration_sec - (max_duration * 60)
        extra_min = int(extra // 60)
        extra_sec = int(extra % 60)
        late_msg = f"\n⚠️ Muộn {extra_min} phút {extra_sec} giây"

    # tên người dùng Telegram bấm nút
    user_telegram_name = query.from_user.username or query.from_user.full_name

    # báo cáo
    msg = (
        f"✅ Thời gian điểm danh lần này: {'ăn cơm' if act_type == 'eat' else 'wc'}\n"
        f"Người trong danh sách: {matched_name}\n"
        f"Người bấm nút: {user_telegram_name}\n"
        f"Tổng thời gian hoạt động lần này: {duration_min} phút {duration_remain} giây{late_msg}\n"
        f"Tổng thời gian hôm nay: {total_today_min} phút {total_today_rem} giây\n"
        f"Tổng thời gian tuần này: {total_week_min} phút {total_week_rem} giây\n"
        f"📌 Lượt {act_type} còn lại hôm nay: {remain}"
    )
    await query.edit_message_text(msg)

    conn.close()

# ==== Main ====
def main():
    init_db()
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())

    app = ApplicationBuilder().token("8301528097:AAHN01N-txVovo49afw-eBSshrLrFeOj8a4").build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(button_handler))
    print("Bot đang chạy...")
    app.run_polling()

if __name__ == "__main__":
    main()