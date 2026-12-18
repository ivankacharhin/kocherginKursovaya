# -*- coding: utf-8 -*-
"""
Telegram-бот для тестирования знаний (викторина).

Возможности:
  * вопросы читаются из файла questions.json;
  * вопросы и варианты ответов перемешиваются при каждом прохождении;
  * ответы выбираются кнопками под сообщением;
  * после каждого ответа бот показывает, верно ли ответил пользователь;
  * результаты сохраняются в файл results.json;
  * команда /top показывает таблицу лучших результатов.

Запуск:
  1. pip install pyTelegramBotAPI
  2. Вставить токен от @BotFather в переменную TOKEN (или задать BOT_TOKEN).
  3. python bot.py
"""

import json
import os
import random
from datetime import datetime

import telebot
from telebot import types

# ---------------------------------------------------------------------------
# Настройки
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
QUESTIONS_FILE = os.path.join(BASE_DIR, "questions.json")
RESULTS_FILE = os.path.join(BASE_DIR, "results.json")

# Токен можно вставить прямо сюда или передать через переменную окружения.
TOKEN = os.getenv("BOT_TOKEN", "8975125949:AAFe6KCn21gqPXvp9htuZ2oJURWyrbBmEiw")

TOP_SIZE = 10  # сколько строк показывать в таблице лучших результатов

bot = telebot.TeleBot(TOKEN)

# Текущие прохождения теста: chat_id -> словарь с состоянием.
# Хранится только в памяти, после перезапуска бота обнуляется.
sessions = {}


# ---------------------------------------------------------------------------
# Работа с файлами
# ---------------------------------------------------------------------------

def load_questions():
    """Читает список вопросов из questions.json."""
    with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_results():
    """Читает сохранённые результаты. Если файла ещё нет, возвращает []."""
    if not os.path.exists(RESULTS_FILE):
        return []
    with open(RESULTS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_results(results):
    """Записывает результаты в results.json."""
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


def add_result(user_id, name, score, total):
    """Добавляет новый результат в файл."""
    results = load_results()
    results.append({
        "user_id": user_id,
        "name": name,
        "score": score,
        "total": total,
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
    })
    save_results(results)


def get_top(limit=TOP_SIZE):
    """
    Возвращает таблицу лучших результатов: у каждого пользователя
    берётся его лучшая попытка, затем список сортируется по убыванию баллов.
    """
    best = {}
    for item in load_results():
        uid = item["user_id"]
        if uid not in best or item["score"] > best[uid]["score"]:
            best[uid] = item
    ranking = sorted(best.values(), key=lambda r: r["score"], reverse=True)
    return ranking[:limit]


# ---------------------------------------------------------------------------
# Логика викторины
# ---------------------------------------------------------------------------

def get_grade_text(score, total):
    """Возвращает комментарий к результату в зависимости от процента."""
    percent = score / total * 100
    if percent == 100:
        return "Отлично! Безупречный результат! 🏆"
    if percent >= 70:
        return "Хороший результат! 👍"
    if percent >= 40:
        return "Неплохо, но есть что повторить. 📚"
    return "Стоит ещё подучить материал. 💪"


def start_quiz(chat_id, user):
    """Создаёт новое прохождение теста и задаёт первый вопрос."""
    questions = load_questions()
    random.shuffle(questions)  # случайный порядок вопросов
    sessions[chat_id] = {
        "questions": questions,
        "current": 0,      # номер текущего вопроса
        "score": 0,        # число правильных ответов
        "options": [],     # перемешанные варианты текущего вопроса
        "user_id": user.id,
        "name": user.first_name or user.username or "Аноним",
    }
    send_question(chat_id)


def send_question(chat_id):
    """Отправляет пользователю текущий вопрос с кнопками-вариантами."""
    session = sessions[chat_id]
    number = session["current"]
    total = len(session["questions"])

    # Все вопросы пройдены: подводим итог
    if number >= total:
        finish_quiz(chat_id)
        return

    question = session["questions"][number]

    # Собираем варианты в виде пар (текст, правильный ли) и перемешиваем
    options = [
        (text, index == question["answer"])
        for index, text in enumerate(question["options"])
    ]
    random.shuffle(options)
    session["options"] = options

    # Каждому варианту соответствует кнопка. В callback_data зашиты
    # номер вопроса и номер варианта: "ans:<вопрос>:<вариант>".
    markup = types.InlineKeyboardMarkup()
    for i, (text, _) in enumerate(options):
        markup.add(types.InlineKeyboardButton(
            text, callback_data="ans:{}:{}".format(number, i)))

    bot.send_message(
        chat_id,
        "Вопрос {} из {}\n\n{}".format(number + 1, total, question["question"]),
        reply_markup=markup,
    )


def finish_quiz(chat_id):
    """Показывает итог, сохраняет результат и предлагает пройти ещё раз."""
    session = sessions.pop(chat_id)
    score = session["score"]
    total = len(session["questions"])

    add_result(session["user_id"], session["name"], score, total)

    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton(
        "🔄 Пройти ещё раз", callback_data="start_quiz"))

    bot.send_message(
        chat_id,
        "Тест завершён!\n\nВаш результат: {} из {} ({}%)\n{}\n\n"
        "Таблица лидеров: /top".format(
            score, total, round(score / total * 100),
            get_grade_text(score, total)),
        reply_markup=markup,
    )


# ---------------------------------------------------------------------------
# Обработчики команд
# ---------------------------------------------------------------------------

@bot.message_handler(commands=["start"])
def handle_start(message):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton(
        "▶️ Начать тест", callback_data="start_quiz"))
    bot.send_message(
        message.chat.id,
        "Привет, {}! 👋\n\nЯ бот-викторина по основам программирования. "
        "Отвечайте на вопросы, нажимая на кнопки, и набирайте баллы.\n\n"
        "Команды:\n"
        "/quiz — начать тест\n"
        "/top — таблица лучших результатов\n"
        "/help — помощь".format(message.from_user.first_name or "друг"),
        reply_markup=markup,
    )


@bot.message_handler(commands=["help"])
def handle_help(message):
    bot.send_message(
        message.chat.id,
        "Как это работает:\n"
        "• /quiz — начать тест (вопросы идут в случайном порядке);\n"
        "• под каждым вопросом нажмите кнопку с ответом;\n"
        "• в конце вы увидите результат, он попадёт в таблицу /top.\n\n"
        "Если начать тест заново посреди прохождения, прогресс сбросится.",
    )


@bot.message_handler(commands=["quiz"])
def handle_quiz(message):
    start_quiz(message.chat.id, message.from_user)


@bot.message_handler(commands=["top"])
def handle_top(message):
    ranking = get_top()
    if not ranking:
        bot.send_message(
            message.chat.id,
            "Пока никто не прошёл тест. Станьте первым: /quiz")
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 Лучшие результаты:\n"]
    for place, item in enumerate(ranking, start=1):
        mark = medals[place - 1] if place <= 3 else "{}.".format(place)
        lines.append("{} {} — {} из {}".format(
            mark, item["name"], item["score"], item["total"]))
    bot.send_message(message.chat.id, "\n".join(lines))


# ---------------------------------------------------------------------------
# Обработчики нажатий на кнопки
# ---------------------------------------------------------------------------

@bot.callback_query_handler(func=lambda call: call.data == "start_quiz")
def handle_start_button(call):
    bot.answer_callback_query(call.id)
    start_quiz(call.message.chat.id, call.from_user)


@bot.callback_query_handler(func=lambda call: call.data.startswith("ans:"))
def handle_answer(call):
    chat_id = call.message.chat.id
    session = sessions.get(chat_id)

    # Разбираем callback_data вида "ans:<номер вопроса>:<номер варианта>"
    _, q_number, o_number = call.data.split(":")
    q_number, o_number = int(q_number), int(o_number)

    # Защита от нажатий на старые кнопки (после перезапуска или /quiz)
    if session is None or q_number != session["current"]:
        bot.answer_callback_query(call.id, "Этот вопрос уже неактуален.")
        return

    question = session["questions"][q_number]
    chosen_text, is_correct = session["options"][o_number]

    if is_correct:
        session["score"] += 1
        verdict = "✅ Верно!"
    else:
        right_text = next(t for t, ok in session["options"] if ok)
        verdict = "❌ Неверно. Правильный ответ: {}".format(right_text)

    bot.answer_callback_query(call.id)

    # Заменяем сообщение с вопросом: убираем кнопки и показываем вердикт
    bot.edit_message_text(
        "Вопрос {} из {}\n\n{}\n\nВы ответили: {}\n{}".format(
            q_number + 1, len(session["questions"]),
            question["question"], chosen_text, verdict),
        chat_id,
        call.message.message_id,
    )

    # Переходим к следующему вопросу
    session["current"] += 1
    send_question(chat_id)


# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if TOKEN == "ВСТАВЬТЕ_ТОКЕН_СЮДА":
        raise SystemExit("Укажите токен бота в переменной TOKEN (файл bot.py).")
    print("Бот запущен. Для остановки нажмите Ctrl+C.")
    bot.infinity_polling()
