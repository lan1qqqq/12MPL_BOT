import telebot
from telebot import types
import datetime
import os
import json
import time

# ------------------------ НАСТРОЙКИ ------------------------
BOT_TOKEN = "8228619766:AAHMP5TAFamUHi_shtqQhx5gBikZ_mdCl-4"
ADMIN_ID = 1400742236

bot = telebot.TeleBot(BOT_TOKEN)

# ------------------------ ПАПКИ И ФАЙЛЫ ------------------------
SCHEDULE_DIR = "schedules"
CHANGES_DIR = "changes"
os.makedirs(SCHEDULE_DIR, exist_ok=True)
os.makedirs(CHANGES_DIR, exist_ok=True)

USERS_FILE = "users.json"
CALLS_FILE = "calls.jpg"  
MENU_FILE = "menu.jpg"    

CHANGES_FILE = os.path.join(CHANGES_DIR, "current.jpg")

# Классы
CLASSES = ["10А", "10Б"]

# ------------------------ Вспомогательные функции ------------------------
def load_users():
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_users(users):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, ensure_ascii=False, indent=2)

def append_log(text):
    try:
        with open("bot.log", "a", encoding="utf-8") as lf:
            lf.write(f"{datetime.datetime.now().isoformat()} {text}\n")
    except:
        pass

def notify_all_users_changes(file_path, batch_delay=0.12, dry_run=False):
    users = load_users()
    if not users:
        append_log("Broadcast aborted: users.json пустой")
        return 0, list(users.keys())

    sent = 0
    failed = []

    for uid_str in list(users.keys()):
        try:
            chat_id = int(uid_str)
        except:
            failed.append(uid_str)
            append_log(f"Invalid uid in users.json: {uid_str}")
            continue

        if dry_run:
            append_log(f"Dry-run: would send to {chat_id}")
            continue

        try:
            bot.send_message(chat_id, "❗Новые изменения…")
            with open(file_path, "rb") as imgf:
                bot.send_photo(chat_id, imgf)
            sent += 1
            append_log(f"Sent changes to {chat_id}")
            time.sleep(batch_delay)
        except Exception as e:
            failed.append(uid_str)
            append_log(f"Send error to {uid_str}: {repr(e)}")
            continue

    return sent, failed

# ------------------------ СТАРТ ------------------------
@bot.message_handler(commands=['start'])
def start(message):
    users = load_users()
    user_id = str(message.from_user.id)
    if user_id not in users:
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        for c in CLASSES:
            markup.add(c)
        bot.send_message(message.chat.id, "Привет! Выбери свой класс:", reply_markup=markup)
        bot.register_next_step_handler(message, set_class)
    else:
        main_menu(message)

def set_class(message):
    user_id = str(message.from_user.id)
    if message.text not in CLASSES:
        bot.send_message(message.chat.id, "Пожалуйста, выбери класс из кнопок.")
        return
    users = load_users()
    users[user_id] = message.text
    save_users(users)
    bot.send_message(message.chat.id, f"Ты выбрал класс {message.text}.")
    main_menu(message)

# ------------------------ ОСНОВНОЕ МЕНЮ ------------------------
def main_menu(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("📋 Расписание", "🔔 Звонки")
    markup.add("🍽 Школьное меню", "❗ Изменения")
    if message.from_user.id == ADMIN_ID:
        markup.add("📷 Загрузить изменения", "🍽 Загрузить меню","📢 Отправить объявление")
    bot.send_message(message.chat.id, "Выбери действие:", reply_markup=markup)

# ------------------------ РАСПИСАНИЕ (с кнопкой "Вся неделя") ------------------------
@bot.message_handler(func=lambda m: m.text == "📋 Расписание")
def show_schedule(message):
    users = load_users()
    user_id = str(message.from_user.id)
    if user_id not in users:
        bot.send_message(message.chat.id, "Сначала выбери класс через /start")
        return

    cls = users[user_id]
    now = datetime.datetime.now()
    today_weekday = now.weekday()  # 0-Пн ... 6-Вс
    day_names = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]

    if today_weekday == 6:  # воскресенье
        bot.send_message(message.chat.id, "Сегодня воскресенье — расписания нет.")
        return

    # label для второй кнопки
    if today_weekday == 5:  # суббота
        tomorrow_label = "Понедельник"
    else:
        tomorrow_label = "Завтра"

    # клавиатура с тремя кнопками
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    # добавим в одну строку или в разных — как удобно; ставим в одну строку две первые и затем третью
    markup.add("Сегодня", tomorrow_label)
    markup.add("Вся неделя")
    bot.send_message(message.chat.id, "Выбери день:", reply_markup=markup)

    bot.register_next_step_handler(message, handle_schedule_choice, cls, today_weekday, tomorrow_label)

def handle_schedule_choice(message, cls, today_weekday, tomorrow_label):
    choice = (message.text or "").strip()
    day_names = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]

    # путь к файлу расписания
    file_path = os.path.join(SCHEDULE_DIR, f"{cls}.txt")
    if not os.path.exists(file_path):
        bot.send_message(message.chat.id, f"Расписание для класса {cls} ещё не добавлено!")
        main_menu(message)
        return

    # читаем файл единожды
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            lines = [line.rstrip("\n") for line in f.readlines()]
    except Exception as e:
        bot.send_message(message.chat.id, "Ошибка при чтении файла расписания.")
        append_log(f"Read schedule error for {cls}: {repr(e)}")
        main_menu(message)
        return

    # вспомог: извлечь блок по имени дня
    def get_block_for(day_name):
        schedule_lines = []
        current_block = None
        for line in lines:
            striped = line.strip()
            if not striped:
                continue
            if striped.startswith("#"):
                current_block = striped[1:].strip()
                continue
            if current_block == day_name:
                schedule_lines.append(striped)
        return schedule_lines

    # Если запрос — "Вся неделя"
    if choice == "Вся неделя":
        parts = []
        for dn in day_names:
            block = get_block_for(dn)
            if block:
                parts.append(f"*{dn}:*\n" + "\n".join(block))
            else:
                parts.append(f"*{dn}:* — нет расписания")
        text = "📋 Расписание на всю неделю для класса " + cls + ":\n\n" + "\n\n".join(parts)
        # Отправим с Markdown (или без — если предполагается plain text)
        try:
            bot.send_message(message.chat.id, text, parse_mode="Markdown")
        except:
            # fallback plain text
            bot.send_message(message.chat.id, text.replace("*", ""))
        main_menu(message)
        return

    # Если "Сегодня" или "Завтра"/"Понедельник"
    if choice == "Сегодня":
        target_index = today_weekday
    elif choice == tomorrow_label:
        if today_weekday == 5:  # суббота ->SS понедельник
            target_index = 0
        else:
            target_index = today_weekday + 1
    else:
        bot.send_message(message.chat.id, "Нажми одну из кнопок: Сегодня / Завтра / Вся неделя.")
        main_menu(message)
        return

    # проверка на диапазон (0..5)
    if target_index < 0 or target_index > 5:
        bot.send_message(message.chat.id, "На этот день расписания нет (выходной или недоступный день).")
        main_menu(message)
        return

    target_name = day_names[target_index]
    schedule_lines = get_block_for(target_name)

    if schedule_lines:
        bot.send_message(message.chat.id, f"📋 Расписание для {cls} на {target_name}:\n\n" + "\n".join(schedule_lines))
    else:
        bot.send_message(message.chat.id, f"На {target_name} расписание ещё не заполнено.")

    main_menu(message)

# ------------------------ ИЗМЕНЕНИЯ ------------------------
@bot.message_handler(func=lambda m: m.text == "❗ Изменения")
def show_changes(message):
    if os.path.exists(CHANGES_FILE):
        try:
            bot.send_photo(message.chat.id, open(CHANGES_FILE, "rb"))
        except Exception as e:
            bot.send_message(message.chat.id, "Ошибка при отправке файла изменений.")
            append_log(f"send changes error: {repr(e)}")
    else:
        bot.send_message(message.chat.id, "Изменений пока нет.")

# ------------------------ ЗВОНКИ ------------------------
@bot.message_handler(func=lambda m: m.text == "🔔 Звонки")
def show_calls(message):
    if os.path.exists(CALLS_FILE):
        try:
            bot.send_photo(message.chat.id, open(CALLS_FILE, "rb"))
        except Exception:
            bot.send_message(message.chat.id, "Ошибка при отправке звонков.")
    else:
        bot.send_message(message.chat.id, "Звонки ещё не добавлены!")

# ------------------------ ШКОЛЬНОЕ МЕНЮ ------------------------
@bot.message_handler(func=lambda m: m.text == "🍽 Школьное меню")
def show_menu(message):
    if os.path.exists(MENU_FILE):
        try:
            bot.send_photo(message.chat.id, open(MENU_FILE, "rb"))
        except Exception:
            bot.send_message(message.chat.id, "Ошибка при отправке меню.")
    else:
        bot.send_message(message.chat.id, "Меню ещё не загружено.")

# ------------------------ АДМИН: загрузка изменений (с авто-уведомлением) ------------------
@bot.message_handler(func=lambda m: m.text == "📷 Загрузить изменения")
def load_changes(message):
    if message.from_user.id != ADMIN_ID:
        return
    bot.send_message(message.chat.id, "Отправь фото изменений:")
    bot.register_next_step_handler(message, save_changes_and_broadcast)

def save_changes_and_broadcast(message):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.photo:
        bot.send_message(message.chat.id, "Нужно фото!")
        return

    try:
        file_id = message.photo[-1].file_id
        file_info = bot.get_file(file_id)
        downloaded = bot.download_file(file_info.file_path)
        with open(CHANGES_FILE, "wb") as f:
            f.write(downloaded)
    except Exception as e:
        bot.send_message(message.chat.id, "Ошибка при сохранении фото изменений.")
        append_log(f"Save changes error: {repr(e)}")
        return

    bot.send_message(message.chat.id, "✅ Изменения обновлены! Начинаю рассылку ученикам...")

    sent, failed = notify_all_users_changes(CHANGES_FILE, batch_delay=0.12, dry_run=False)
    bot.send_message(message.chat.id, f"Рассылка завершена. Отправлено: {sent}. Ошибки: {len(failed)}.")
    append_log(f"Broadcast finished. Sent: {sent}. Failed count: {len(failed)}. Failed: {failed}")

# ------------------------ АДМИН: загрузка меню ------------------------
@bot.message_handler(func=lambda m: m.text == "🍽 Загрузить меню")
def load_menu(message):
    if message.from_user.id != ADMIN_ID:
        return
    bot.send_message(message.chat.id, "Отправь фото меню:")
    bot.register_next_step_handler(message, save_menu)

def save_menu(message):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.photo:
        bot.send_message(message.chat.id, "Нужно фото!")
        return
    file_id = message.photo[-1].file_id
    file_info = bot.get_file(file_id)
    downloaded = bot.download_file(file_info.file_path)
    with open(MENU_FILE, "wb") as f:
        f.write(downloaded)
    bot.send_message(message.chat.id, "✅ Меню сохранено!")

# ------------------------ АДМИН: отправка объявления ------------------------
@bot.message_handler(func=lambda m: m.text == "📢 Отправить объявление")
def ask_announcement(message):
    if message.from_user.id != ADMIN_ID:
        return
    bot.send_message(message.chat.id, "Напиши текст объявления, и я отправлю его всем пользователям:")
    bot.register_next_step_handler(message, send_announcement_to_all)

def send_announcement_to_all(message):
    if message.from_user.id != ADMIN_ID:
        return
    
    text = message.text
    users = load_users()
    if not users:
        bot.send_message(message.chat.id, "❗ Нет зарегистрированных пользователей.")
        return
    
    sent = 0
    failed = 0

    for uid in users.keys():
        try:
            bot.send_message(int(uid), f"📢 <b>Объявление:</b>\n\n{text}", parse_mode="HTML")
            sent += 1
        except:
            failed += 1
    
    bot.send_message(message.chat.id, f"✅ Рассылка завершена!\n📬 Доставлено: {sent}\n⚠ Ошибок: {failed}")

# ------------------------ Запуск бота ------------------------
bot.polling(none_stop=True)
