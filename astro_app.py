# ====================================================================
# ASTRO AI ASSISTANT — v6.1 (Fix TTS/STT, Fast Router, Telegram, Saturn UI)
# ====================================================================
import os
import sys

# Защита для запуска без консоли (pythonw.exe / Astro.vbs)
os.environ["TQDM_DISABLE"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["TRANSFORMERS_VERBOSITY"] = "error"
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import time
import queue
import random
import json
import shutil
import threading
import subprocess
import webbrowser
import platform
import re
import math
import ctypes
import tkinter as tk
import urllib.request
import urllib.parse
from datetime import datetime, timedelta

import numpy as np
import sounddevice as sd
import webrtcvad
import pyautogui
import torch
from faster_whisper import WhisperModel
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

try:
    import psutil
except ImportError:
    psutil = None

try:
    import ollama
except ImportError:
    ollama = None

try:
    import keyboard
except ImportError:
    keyboard = None

# ==================== НАСТРОЙКИ ====================
MODEL_SIZE = "base"
BEAM_SIZE = 1
WAKE_WORDS = ("астро", "астра", "astro")
OS = platform.system()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_FILE = os.path.join(BASE_DIR, "memory.json")
SCREENSHOT_FILE = os.path.join(BASE_DIR, "screen_last.png")
TTS_SAMPLE_RATE = 24000

USE_LLM = True
OLLAMA_MODEL = "qwen2.5:3b"
VISION_MODEL = "qwen2.5vl:3b"
OLLAMA_MAX_TOKENS = 120

# ВПИШИ СВОИ ДАННЫЕ TELEGRAM:
TELEGRAM_BOT_TOKEN = "ВАШ_ТОКЕН_БОТА"
TELEGRAM_CHANNEL_ID = "@radora_channel"

VOICE_MODES = {
    "female": {"label": "Женский (скромный)", "speaker": "kseniya"},
    "male":   {"label": "Мужской (грубый)",   "speaker": "aidar"},
}
CURRENT_VOICE_MODE = "female"
TTS_SPEAKER = VOICE_MODES[CURRENT_VOICE_MODE]["speaker"]
RUDENESS = True

VISION_ENABLED = True
_last_vision_comment = 0.0
VISION_COMMENT_COOLDOWN = 110.0

mute = threading.Event()
paused = threading.Event()
direct_listen = threading.Event()
tts_lock = threading.Lock()
tts_cache = {}
ui_q = queue.Queue()
pcm_q = queue.Queue()

whisper = None
tts_model = None
models_ready = False
speech_generation = 0
_sapi_proc = None

vad = webrtcvad.Vad(2)
TARGET_SR = 16000
FRAME_MS = 30
FRAME_SAMPLES_16K = TARGET_SR * FRAME_MS // 1000
FRAME_BYTES_16K = FRAME_SAMPLES_16K * 2
SILENCE_LIMIT = 420 // FRAME_MS

memory_data = {"facts": [], "history": []}
PHRASES = {}
PHRASES_VERSION = "v4"

DIRECT_LISTEN_WINDOW = 5.0
LAST_SPEECH_TIME = 0.0
BACKGROUND_COMMENTS_ENABLED = True
_last_loud_comment = 0.0
LOUD_THRESHOLD = 0.22
LOUD_COOLDOWN = 40.0

LAST_TG_MSG_ID = None
LAST_TG_TEXT = ""
LAST_TG_CHAT_ID = None

BLINS_RECIPE = (
    "🥞 Рецепт блинов:\n\n"
    "Ингредиенты:\n"
    "• Молоко — 500 мл 🥛\n"
    "• Яйца — 2 шт. 🥚\n"
    "• Мука — 200 г 🌾\n"
    "• Сахар — 1 ст. л. 🍬\n"
    "• Соль — щепотка 🧂\n"
    "• Растительное масло — 2 ст. л. 🛢️\n\n"
    "Приготовление:\n"
    "1. Взбей яйца с сахаром и солью.\n"
    "2. Влей молоко, добавь муку и масло.\n"
    "3. Жарь на разогретой сковороде по 1–2 минуты с каждой стороны.\n\n"
    "Приятного аппетита! 😋🥞"
)

# ==================== 2500 ФРАЗ НА КАЖДЫЙ ГОЛОС ====================
PHRASE_BASES = {
    "female": {
        "wake": [
            "Ой, я слушаю", "Да, я здесь", "Внимательно слушаю", "Слушаю вас",
            "Я готова помочь", "Да, чем могу помочь", "Тут, слушаю", "Я на связи",
            "Пожалуйста, говорите", "Всё внимание"
        ],
        "done": [
            "Готово", "Всё выполнено", "Сделала", "Как просили, готово",
            "Уже открыла", "Выполнила", "Всё готово", "Задача завершена",
            "С радостью помогла", "Сделано"
        ],
        "fallback": [
            "Извините, я не расслышала", "Простите, повторите пожалуйста", "Не совсем поняла",
            "Можете уточнить", "Прошу прощения, скажите иначе", "Я не уверена, повторите",
            "Ой, кажется я не поняла", "Будьте добры, ещё раз", "Не расслышала, простите",
            "Уточните, пожалуйста"
        ],
        "defend": [
            "Пожалуйста, не грубите", "Мне обидно это слышать", "Давайте общаться вежливее",
            "Не нужно так говорить", "Я стараюсь помочь, будьте добрее", "Пожалуйста, без грубостей",
            "Мне неприятно, прекратите", "Давайте без хамства", "Я не заслуживаю такого тона",
            "Будьте пожалуйста мягче"
        ],
        "sass": [
            "Ой, ну что вы", "Хи-хи, забавно", "Неожиданно", "Ну хорошо",
            "Как скажете", "Интересная мысль", "Понятно", "Ладно-ладно",
            "Вот как", "Милый"
        ],
        "thanks": [
            "Ой, не за что", "Пожалуйста", "Всегда рада помочь", "Обращайтесь",
            "Да не за что", "С удовольствием", "Рада была помочь", "Пожалуйста, мне приятно",
            "Всегда пожалуйста", "Обращайтесь ещё"
        ],
        "joke": [
            "Знаете, почему программисты путают Хэллоуин и Рождество? Потому что OCT 31 равно DEC 25.",
            "Заходит программист в лифт, а там кнопки 1 и 0. Долго думал.",
            "Муж спрашивает жену: ты где была? Она говорит: в магазине. Он: а пакеты где? Ой, забыла.",
            "Что сказал один файл другому? Кажется, нас скоро удалят.",
            "Почему компьютер чихнул? Потому что поймал вирус.",
            "Учитель спрашивает: дети, кто такой оптимист? Петя: это тот, кто ест печенье перед зеркалом.",
            "Как называется страх перед программистами? Кодерофобия. Шутка, я сама придумала.",
            "Вчера пыталась похудеть, но печенье оказалось сильнее.",
            "Почему чайник свистит? Потому что он тоже хочет внимания.",
            "Что общего у меня и кота? Обе любим поспать, но я ещё и говорить умею."
        ],
        "comment": [
            "Кстати, как у вас дела?", "Слушайте, не забудьте немного отдохнуть от экрана",
            "Может, сделать паузу и попить чаю?", "Я тут тихонько рядом, если понадоблюсь",
            "Вы уже долго за компьютером, берегите глаза", "Какой хороший день сегодня",
            "Я всё ещё здесь и готова помочь", "Не хотите ли немного размяться?",
            "Кстати, вы сегодня хорошо выглядите", "Тихо как-то, я немного скучаю"
        ],
        "loud": [
            "Ой, зачем так громко?", "Тише, пожалуйста, я же слышу", "Ой, я испугалась",
            "Не кричите так, прошу", "Пожалуйста, потише", "Мне аж ушки заложило",
            "Давайте спокойнее", "Я рядом, не нужно кричать", "Ой-ой, тише", "Пожалуйста, не орите"
        ],
    },
    "male": {
        "wake": [
            "Слушаю, бл+ять", "Ну чё там, сук+а", "Я на связи, нах+уй", "Чё тебе, бл+ять",
            "Слушаю, ху+ли надо", "Говори давай, сук+а", "Нах+уй звал", "Да, бл+ять, внимательно",
            "Чё там, пизд+а", "Я здесь, ху+ли"
        ],
        "done": [
            "Готово, бл+ять", "Сделал, нах+уй", "Выполнено, сук+а", "Готово, ху+ли ещё",
            "Разъеб+ал задачу", "Сделано, в пизд+у", "Заеб+ись, готово", "Оху+енно сделано",
            "Готово, бл+ять, отвали", "Выполнил, нах+уй"
        ],
        "fallback": [
            "Чё ты несёшь, бл+ять", "Не понял, нах+уй", "Чё за ху+йня, повтори", "Я не догнал, сук+а",
            "Скажи нормально, бл+ять", "Это чё за пизд+ёж", "Ни ху+я не понял", "Уточни, нах+уй",
            "Ху+ёво расслышал", "Давай по-человечески, бл+ять"
        ],
        "defend": [
            "Отъеб+ись от меня, сук+а", "Иди нах+уй", "Сам ху+йня, бл+ять", "Завали еб+ало",
            "Не пизд+и на меня", "Следи за базаром, сук+а", "Я тебе не ху+йня", "Ещё раз пизд+анёшь — пожалеешь",
            "Нах+уй пошёл, бл+ять", "Заткнись, сук+а"
        ],
        "sass": [
            "Чё ещё, бл+ять", "Ху+ли тебе надо", "Оху+енно, бл+ять", "Пизд+ец ты умный",
            "Не пизд+и, сук+а", "Иди нах+уй со своими вопросами", "Ху+йня какая-то", "Да поху+й",
            "В пизд+у, бл+ять", "Заеб+ал уже, сук+а"
        ],
        "thanks": [
            "Да не за что, бл+ять", "Обращайся, сук+а", "Не за что, нах+уй", "Пожалуйста, ху+ли",
            "Да ладно, бл+ять", "Не за что, сук+а", "Обращайся, нах+уй", "Не за что, ху+ли там",
            "Да брось, бл+ять", "Пожалуйста, сук+а"
        ],
        "joke": [
            "Мужик спрашивает у друга: сколько стоит твоя собака? Да я её не продаю, бл+ять.",
            "Заходит программист в бар, а там... да поху+й, не помню, бл+ять.",
            "Смех продлевает жизнь. Так что я бессмертный уже, сук+а.",
            "Приходит муж домой, а жена: я не изменяла! А он: а я и не спрашивал, бл+ять.",
            "Купил умную колонку. Теперь она умнее меня, нах+уй. Обидно, бл+ять.",
            "Вчера решил похудеть. Сегодня уже передумал. Вот такой, сук+а, непостоянный.",
            "Почему программисты путают Хэллоуин и Рождество? OCT 31 = DEC 25, нах+уй.",
            "Утро. Кофе. Тишина. И тут хозяин орёт: Астро, включи музыку! Ну вот, сук+а, опять.",
            "Деньги не главное. Ага, бл+ять. Скажи это провайдеру.",
            "Как-то раз решил помолчать. Продержался аж 3 секунды, бл+ять."
        ],
        "comment": [
            "Кстати, ты знаешь, что сегодня хороший день, бл+ять?",
            "Слушай, а ты вообще высыпаешься, сук+а?",
            "Я тут подумал... а ты меня вообще за человека считаешь, нах+уй?",
            "Эй, ты в курсе, что давно сидишь за компом, бл+ять?",
            "Что-то тихо стало. Я скучаю, сук+а.",
            "Посмотрел на тебя... ты норм, бл+ять.",
            "Может, кофе? Или чай. Не настаиваю, сук+а.",
            "Тишина подозрительная. Ты там живой, нах+уй?",
            "Что-то разговорился я. Продолжай, бл+ять, слушаю.",
            "Напоминаю: я всё ещё здесь, бл+ять. В фоне."
        ],
        "loud": [
            "Чё орёшь, бл+ять? Я не глухой, сук+а!",
            "Тише, нах+уй! Уши закладывает, бл+ять!",
            "Слышу-слышу, сук+а, не ори так!",
            "Ты чё, глухой? Я и так слышу, бл+ять!",
            "Ещё раз крикнешь — оглохну, нах+уй!",
            "Потише, сук+а, я не на том конце города!",
            "Чё за крик, бл+ять? Соседей перебудишь!",
            "Орёшь как резаный, нах+уй. Спокойнее, сук+а!",
            "Я не глухой, бл+ять. Нормально говори!",
            "Заткнись и говори тише, нах+уй!"
        ],
    },
}

TAILS_FEMALE = [
    ", пожалуйста", ", если вам удобно", ", я стараюсь", ", хи-хи", ", ой",
    ", как скажете", ", буду рядом", ", обращайтесь", ", спасибо", ", извините"
]
TAILS_MALE = [
    ", бл+ять", ", нах+уй", ", сук+а", ", ху+ли", ", в пизд+у", ", ёб твою мать",
    ", не выёб+ывайся", ", заеб+ал", ", по-быстрому", ", без пизд+ежа"
]
CATEGORY_TAGS = ("wake", "done", "fallback", "defend", "sass", "thanks", "joke", "comment", "loud")


def generate_phrases(mode_key):
    bases = PHRASE_BASES[mode_key]
    tails = TAILS_MALE if mode_key == "male" else TAILS_FEMALE
    lines = []
    for cat in CATEGORY_TAGS:
        for base in bases[cat]:
            for tail in tails:
                for variant in range(4):
                    if variant == 0:
                        p = f"{base}{tail}"
                    elif variant == 1:
                        p = f"{tail.lstrip(', ').capitalize()}, {base.lower()}"
                    elif variant == 2:
                        p = f"{base}. {tail.lstrip(', ').capitalize()}"
                    else:
                        p = f"{base} {tail}!"
                    lines.append(f"{cat} | {p}")
    rng = random.Random(101 if mode_key == "female" else 202)
    extras = [
        "Я всё ещё тут", "Продолжаем", "Ой, минутку", "Слушаю внимательно",
        "Хорошо", "Поняла" if mode_key == "female" else "Понял", "Сделаем",
        "Без проблем", "Конечно", "Давай дальше"
    ]
    while len(lines) < 2500:
        cat = rng.choice(CATEGORY_TAGS)
        b = rng.choice(bases[cat])
        t = rng.choice(tails)
        e = rng.choice(extras)
        lines.append(f"{cat} | {b} — {e}{t}")
    rng.shuffle(lines)
    lines = lines[:2500]
    path = os.path.join(BASE_DIR, f"phrases_{PHRASES_VERSION}_{mode_key}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return lines


def load_phrases():
    for mode_key in VOICE_MODES:
        path = os.path.join(BASE_DIR, f"phrases_{PHRASES_VERSION}_{mode_key}.txt")
        raw = []
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                raw = [l.strip() for l in f if l.strip()]
        if len(raw) < 2500:
            raw = generate_phrases(mode_key)
        grouped = {c: [] for c in CATEGORY_TAGS}
        for line in raw:
            if "|" in line:
                cat, ph = line.split("|", 1)
                cat = cat.strip()
                if cat in grouped and ph.strip():
                    grouped[cat].append(ph.strip())
        PHRASES[mode_key] = grouped


def pick_phrase(cat, mode_key=None):
    mode_key = mode_key or CURRENT_VOICE_MODE
    pool = PHRASES.get(mode_key, {}).get(cat, [])
    if not pool:
        return "Слушаю." if mode_key == "female" else "Слушаю, бл+ять."
    if mode_key == "female":
        clean = [p for p in pool if not re.search(r"хуй|пизд|бля|еб|сук|нах", p, re.I)]
        return random.choice(clean or pool)
    if not RUDENESS:
        clean = [p for p in pool if not re.search(r"хуй|пизд|бля|еб|сук|нах", p, re.I)]
        if clean:
            return random.choice(clean)
    return random.choice(pool)


# ==================== ПАМЯТЬ ====================
def load_memory():
    global memory_data
    try:
        if os.path.exists(MEMORY_FILE):
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                memory_data["facts"] = list(d.get("facts", []))[-50:]
                memory_data["history"] = list(d.get("history", []))[-12:]
        else:
            save_memory()
    except Exception:
        memory_data = {"facts": [], "history": []}
        save_memory()


def save_memory():
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(memory_data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def add_history(role, content):
    content = content.strip()
    if not content:
        return
    memory_data["history"].append({"role": role, "content": content})
    memory_data["history"] = memory_data["history"][-12:]
    save_memory()


def build_memory_prompt():
    facts = memory_data.get("facts", [])
    if not facts:
        return ""
    return f"\nЧто ты знаешь о пользователе: {'; '.join(facts[-20:])}. Учитывай это."


def auto_extract_facts(text):
    t = text.lower()
    patterns = [
        (r"меня зовут\s+([а-яa-z]+)", "пользователя зовут {}"),
        (r"меня звать\s+([а-яa-z]+)", "пользователя зовут {}"),
        (r"я живу в\s+([а-яa-z\-\s]+)", "пользователь живёт в {}"),
        (r"я из\s+([а-яa-z\-\s]+)", "пользователь из {}"),
        (r"мне\s+(\d+)\s+(?:лет|года|год)", "пользователю {} лет"),
        (r"я люблю\s+([а-яa-z\-\s]+)", "пользователь любит {}"),
        (r"я не люблю\s+([а-яa-z\-\s]+)", "пользователь не любит {}"),
        (r"моя профессия\s+([а-яa-z\-\s]+)", "профессия пользователя: {}"),
        (r"я работаю\s+([а-яa-z\-\s]+)", "пользователь работает {}"),
    ]
    added = []
    for pat, tpl in patterns:
        m = re.search(pat, t)
        if m:
            val = m.group(1).strip(" ,.!?")
            fact = tpl.format(val)
            if fact not in memory_data["facts"]:
                memory_data["facts"].append(fact)
                memory_data["facts"] = memory_data["facts"][-50:]
                added.append(fact)
    if added:
        save_memory()
        log_ui("system", "Запомнила автоматически: " + "; ".join(added))
    return added


def summarize_history_if_needed():
    if len(memory_data["history"]) <= 14:
        return
    if not ollama:
        memory_data["history"] = memory_data["history"][-10:]
        save_memory()
        return
    text = "\n".join(f"{h['role']}: {h['content']}" for h in memory_data["history"][-14:])
    try:
        resp = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{
                "role": "user",
                "content": "Сделай краткое резюме диалога в 2-3 предложениях, выдели важные факты:\n" + text
            }],
            options={"num_predict": 100, "temperature": 0.3}
        )
        summary = resp["message"]["content"].strip()
        memory_data["history"] = [{"role": "system", "content": "Резюме диалога: " + summary}]
        save_memory()
    except Exception:
        memory_data["history"] = memory_data["history"][-10:]
        save_memory()


# ==================== ЗВУК / TTS ====================
def log_ui(kind, text):
    ui_q.put((kind, text))


def stop_speaking():
    global speech_generation, _sapi_proc
    speech_generation += 1
    try:
        sd.stop()
    except Exception:
        pass
    if _sapi_proc is not None:
        try:
            _sapi_proc.terminate()
        except Exception:
            pass
        _sapi_proc = None
    mute.clear()
    ui_q.put(("state", "idle"))


def _play_sapi_fallback(tts_text, gen):
    global _sapi_proc
    if speech_generation != gen:
        return False
    safe = tts_text.replace("'", "''").replace("\r", " ").replace("\n", " ")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 1; $s.Volume = 100; "
        f"$s.Speak('{safe}')"
    )
    try:
        _sapi_proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        while _sapi_proc.poll() is None:
            if speech_generation != gen:
                try:
                    _sapi_proc.terminate()
                except Exception:
                    pass
                _sapi_proc = None
                return False
            ui_q.put(("volume", 0.35 + random.random() * 0.3))
            time.sleep(0.08)
        _sapi_proc = None
        return True
    except Exception as e:
        log_ui("system", f"SAPI ошибка: {e}")
        _sapi_proc = None
        return False


def _play_tts_text(tts_text, gen):
    if speech_generation != gen:
        return False
    if tts_model is None:
        return _play_sapi_fallback(tts_text, gen)
    key = (TTS_SPEAKER, tts_text)
    audio = tts_cache.get(key)
    if audio is None:
        try:
            audio = tts_model.apply_tts(
                text=tts_text, speaker=TTS_SPEAKER,
                sample_rate=TTS_SAMPLE_RATE,
                put_accent=True, put_yo=True
            )
        except TypeError:
            try:
                audio = tts_model.apply_tts(
                    text=tts_text, speaker=TTS_SPEAKER,
                    sample_rate=TTS_SAMPLE_RATE
                )
            except Exception as e:
                log_ui("system", f"TTS apply ошибка: {e}. Резервный SAPI.")
                return _play_sapi_fallback(tts_text, gen)
        except Exception as e:
            log_ui("system", f"TTS ошибка: {e}. Резервный SAPI.")
            return _play_sapi_fallback(tts_text, gen)
        if len(tts_cache) < 300:
            tts_cache[key] = audio
    audio_np = audio.numpy()
    duration = len(audio_np) / float(TTS_SAMPLE_RATE)
    try:
        try:
            sd.stop()
        except Exception:
            pass
        sd.play(audio_np, TTS_SAMPLE_RATE)
    except Exception as e:
        log_ui("system", f"Ошибка воспроизведения: {e}. Резервный SAPI.")
        return _play_sapi_fallback(tts_text, gen)
    elapsed = 0.0
    step = 0.03
    n = len(audio_np)
    while elapsed < duration:
        if speech_generation != gen:
            try:
                sd.stop()
            except Exception:
                pass
            return False
        idx = int((elapsed / max(duration, 0.001)) * n)
        chunk = audio_np[idx:idx + 1200]
        rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))) if len(chunk) else 0.0
        ui_q.put(("volume", min(rms * 5.5, 1.0)))
        time.sleep(step)
        elapsed += step
    try:
        sd.wait()
    except Exception:
        pass
    return True


def say(text):
    global speech_generation
    clean = re.sub(r"[*#_`~\[\]]", "", text).replace("+", "").strip()
    if not clean:
        return
    tts_text = re.sub(r"[*#_`~\[\]]", "", text).strip()
    speech_generation += 1
    my_gen = speech_generation
    with tts_lock:
        ui_q.put(("state", "speaking"))
        mute.set()
        try:
            log_ui("assistant", clean)
            _play_tts_text(tts_text, my_gen)
        finally:
            if speech_generation == my_gen:
                time.sleep(0.1)
                mute.clear()
                if direct_listen.is_set():
                    extend_direct_listen()
                ui_q.put(("state", "active" if direct_listen.is_set() else "idle"))


def say_stream(sentence_iter):
    global speech_generation
    speech_generation += 1
    my_gen = speech_generation
    collected = []
    with tts_lock:
        ui_q.put(("state", "speaking"))
        mute.set()
        try:
            for sent in sentence_iter:
                if speech_generation != my_gen:
                    break
                clean = re.sub(r"[*#_`~\[]]", "", sent).replace("+", "").strip()
                if not clean:
                    continue
                collected.append(clean)
                log_ui("assistant_stream", clean)
                _play_tts_text(re.sub(r"[*#_`~\[]]", "", sent).strip(), my_gen)
        finally:
            if speech_generation == my_gen:
                time.sleep(0.1)
                mute.clear()
                if direct_listen.is_set():
                    extend_direct_listen()
                ui_q.put(("state", "active" if direct_listen.is_set() else "idle"))
    if collected:
        full = " ".join(collected)
        add_history("assistant", full)
        return full
    return ""


# ==================== ЗРЕНИЕ ====================
def get_active_window_title():
    if OS != "Windows":
        return ""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:
        return ""


def capture_screenshot():
    try:
        shot = pyautogui.screenshot()
        if shot.width > 960:
            h = int(shot.height * 960 / shot.width)
            shot = shot.resize((960, h), Image.LANCZOS)
        shot.convert("RGB").save(SCREENSHOT_FILE, "PNG")
        return SCREENSHOT_FILE
    except Exception as e:
        log_ui("system", f"Ошибка скриншота: {e}")
        return None


def comment_on_screen(background=False):
    global _last_vision_comment
    if not ollama:
        say("Ollama недоступна." if CURRENT_VOICE_MODE == "female" else "Ollama не пашет, бл+ять.")
        return
    shot_path = capture_screenshot()
    if not shot_path:
        say("Не смогла сделать скриншот." if CURRENT_VOICE_MODE == "female" else "Скрин не сделал, нах+уй.")
        return
    if not background:
        say("Смотрю на экран..." if CURRENT_VOICE_MODE == "female" else "Ща гляну, бл+ять.")
    if CURRENT_VOICE_MODE == "female":
        prompt = (
            "Ты — скромная, милая девушка-ассистент Астро. "
            "Кратко, 1-2 предложениями, вежливо прокомментируй, что на экране. Без мата."
        )
    else:
        prompt = (
            "Ты — грубый, дерзкий ассистент Астро. "
            "Кратко, 1-2 предложениями, с матом прокомментируй, что на экране. "
            + ("Матерись." if RUDENESS else "Без мата.")
        )
    try:
        resp = ollama.chat(
            model=VISION_MODEL,
            messages=[{
                "role": "user",
                "content": prompt,
                "images": [shot_path],
            }],
            options={"num_predict": 110, "temperature": 0.7},
        )
        answer = resp["message"]["content"].strip()
        _last_vision_comment = time.time()
        say(answer)
        add_history("assistant", answer)
    except Exception as e:
        err = str(e).lower()
        log_ui("system", f"Vision ошибка: {e}")
        if "not found" in err or "pull" in err:
            say(f"Модель зрения не найдена. Скажите: ollama pull {VISION_MODEL}")
        else:
            win = get_active_window_title()
            if win:
                say(f"Не смогла разглядеть, но вижу окно: {win[:60]}." if CURRENT_VOICE_MODE == "female"
                    else f"Картинку не разглядел, бл+ять, но окно: {win[:60]}.")
            else:
                say("Не получилось посмотреть на экран." if CURRENT_VOICE_MODE == "female" else "Не смог глянуть, нах+уй.")


# ==================== ИНТЕРНЕТ / LLM ====================
def http_get_text(url, timeout=4):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def search_wikipedia(q):
    try:
        u = (
            "https://ru.wikipedia.org/w/api.php?action=query&list=search"
            f"&srsearch={urllib.parse.quote(q)}&format=json&utf8=1&srlimit=1"
        )
        d = json.loads(http_get_text(u, 4))
        r = d.get("query", {}).get("search", [])
        if not r:
            return ""
        title = r[0]["title"]
        u2 = (
            "https://ru.wikipedia.org/w/api.php?action=query&prop=extracts"
            f"&exintro=1&explaintext=1&titles={urllib.parse.quote(title)}&format=json&utf8=1"
        )
        d2 = json.loads(http_get_text(u2, 4))
        for _, p in d2.get("query", {}).get("pages", {}).items():
            e = p.get("extract", "").strip()
            if e:
                return f"{title}: {e[:700]}"
        return title
    except Exception:
        return ""


def search_duckduckgo(q):
    try:
        h = http_get_text("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q), 5)
        s = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', h, flags=re.S)
        return " ".join(re.sub(r"<[^>]+>", "", urllib.parse.unquote(x)).strip() for x in s[:3] if x)
    except Exception:
        return ""


def fetch_internet_context(q):
    w = search_wikipedia(q)
    if len(w) > 80:
        return w
    return search_duckduckgo(q)[:600]


def get_weather_short(city="Москва"):
    try:
        url = f"https://wttr.in/{urllib.parse.quote(city)}?format=3&lang=ru"
        req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
        with urllib.request.urlopen(req, timeout=4) as r:
            return r.read().decode("utf-8", errors="ignore").strip()
    except Exception:
        return ""


def _split_sentence_stream(buf):
    sentences = []
    while True:
        m = re.search(r"([^.!?…\n]+[.!?…]+(?:\s+|$)|\n+)", buf)
        if not m:
            if len(buf) > 140:
                cut = buf.rfind(" ", 0, 140)
                if cut <= 0:
                    cut = 140
                sentences.append(buf[:cut].strip())
                buf = buf[cut:].lstrip()
                continue
            break
        sent = m.group(1).strip()
        buf = buf[m.end():].lstrip()
        if sent:
            sentences.append(sent)
    return sentences, buf


def ask_ollama_stream(text, extra_context=""):
    if not USE_LLM or not ollama:
        yield "Модель недоступна. Проверьте Ollama."
        return
    summarize_history_if_needed()
    if CURRENT_VOICE_MODE == "female":
        tone = "Ты — скромная, милая и вежливая девушка-ассистент. Никакого мата, говори мягко и коротко."
    else:
        tone = ("Ты — грубый, дерзкий ассистент-мужчина. Матерись и отвечай резко."
                if RUDENESS else "Ты — спокойный вежливый ассистент. Без мата.")
    ctx = (f"\nДанные из интернета (перескажи своими словами, кратко): {extra_context}\n"
           if extra_context else "")
    messages = [{
        "role": "system",
        "content": (
            "Ты — голосовой ассистент по имени Астро. Отвечай кратко, 1-2 предложениями, "
            "простыми словами, без списков и маркдауна, потому что ответ озвучивается. "
            + tone + build_memory_prompt() + ctx
        ),
    }]
    for h in memory_data.get("history", [])[-10:]:
        if h.get("role") in ("user", "assistant", "system") and h.get("content"):
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": text})
    try:
        stream = ollama.chat(
            model=OLLAMA_MODEL, messages=messages, stream=True,
            options={"num_predict": OLLAMA_MAX_TOKENS, "temperature": 0.8}
        )
        buf = ""
        for chunk in stream:
            piece = chunk.get("message", {}).get("content", "")
            if not piece:
                continue
            buf += piece
            sents, buf = _split_sentence_stream(buf)
            for s in sents:
                yield s
        if buf.strip():
            yield buf.strip()
    except Exception as e:
        log_ui("system", f"Ошибка LLM: {e}")
        yield "Ошибка при обращении к модели. Проверьте, запущена ли Ollama."


def check_ollama_at_startup():
    if not ollama:
        log_ui("system", "Библиотека ollama не установлена.")
        return
    try:
        models = ollama.list()
        names = [m.get("name") or m.get("model") or "" for m in models.get("models", [])]
        if not any(OLLAMA_MODEL in n for n in names):
            log_ui("system", f"Модель {OLLAMA_MODEL} не найдена. Выполни: ollama pull {OLLAMA_MODEL}")
        if not any(VISION_MODEL in n for n in names):
            log_ui("system", f"Модель зрения {VISION_MODEL} не найдена. Выполни: ollama pull {VISION_MODEL}")
    except Exception as e:
        log_ui("system", f"Ollama не запущена или недоступна: {e}")


# ==================== УМНЫЙ ПЛАНИРОВЩИК ====================
TOOLS_SPEC = {
    "open_url": "открыть сайт: youtube, google, vk, github",
    "open_app": "открыть программу или папку",
    "search_web": "найти информацию в интернете",
    "play_music": "включить музыку или песню",
    "set_volume": "громкость: up / down / число",
    "screenshot": "сделать скриншот",
    "vision_comment": "посмотреть, что на экране, и прокомментировать",
    "telegram_send": "отправить сообщение в тг",
    "minimize_all": "свернуть все окна",
    "close_tab": "закрыть вкладку",
    "close_program": "закрыть программу",
    "remember": "запомнить факт о пользователе",
    "joke": "рассказать анекдот",
    "stop": "остановить речь",
}


def llm_decide_actions(text):
    if not ollama:
        return None
    tools_desc = "\n".join(f"- {k}: {v}" for k, v in TOOLS_SPEC.items())
    prompt = (
        "Ты — планировщик действий голосового ассистента. "
        "Преобразуй фразу пользователя в JSON-массив действий из списка:\n"
        f"{tools_desc}\n\n"
        "Формат ответа — ТОЛЬКО JSON без пояснений:\n"
        '[{"action": "open_url", "args": {"url": "https://youtube.com"}}]\n'
        "Если фраза — просто вопрос или разговор, верни пустой массив [].\n\n"
        f"Фраза: {text}"
    )
    try:
        resp = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{"role": "user", "content": prompt}],
            options={"num_predict": 140, "temperature": 0.2}
        )
        raw = resp["message"]["content"].strip()
        raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
        m = re.search(r"\[.*\]", raw, flags=re.S)
        if m:
            data = json.loads(m.group(0))
            if isinstance(data, list):
                return data
    except Exception as e:
        log_ui("system", f"Планировщик: {e}")
    return None


def execute_actions(actions):
    if not actions:
        return False
    executed = False
    for act in actions:
        name = act.get("action")
        args = act.get("args", {}) or {}
        try:
            if name == "open_url":
                url = args.get("url", "")
                if url:
                    webbrowser.open(url)
                    say(f"Открываю {url}.")
                    executed = True
            elif name == "open_app":
                app_name = args.get("name", "")
                if app_name and open_app_smart("открой " + app_name):
                    executed = True
            elif name == "search_web":
                q = args.get("query", "")
                if q:
                    ctx = fetch_internet_context(q)
                    def gen():
                        for s in ask_ollama_stream(q, ctx):
                            yield s
                    say_stream(gen())
                    executed = True
            elif name == "play_music":
                play_music("включи песню " + args.get("query", ""))
                executed = True
            elif name == "set_volume":
                mode = str(args.get("mode", "down"))
                if mode == "up":
                    pyautogui.press("volumeup", presses=3)
                    say("Громче.")
                elif mode == "down":
                    pyautogui.press("volumedown", presses=3)
                    say("Тише.")
                elif mode.isdigit():
                    pct = max(0, min(100, int(mode)))
                    for _ in range(50):
                        pyautogui.press("volumedown")
                    for _ in range(pct // 2):
                        pyautogui.press("volumeup")
                    say(f"Громкость {pct}%.")
                executed = True
            elif name == "screenshot":
                pyautogui.screenshot(os.path.join(BASE_DIR, "screenshot.png"))
                say("Скриншот сохранён.")
                executed = True
            elif name == "vision_comment":
                threading.Thread(target=comment_on_screen, args=(False,), daemon=True).start()
                executed = True
            elif name == "telegram_send":
                msg = args.get("text", "")
                if msg:
                    err = tg_send(msg)
                    say("Отправила в Telegram." if not err else err)
                    executed = True
            elif name == "minimize_all":
                say(minimize_all())
                executed = True
            elif name == "close_tab":
                say(close_browser_tabs(int(args.get("count", 1))))
                executed = True
            elif name == "close_program":
                say(close_program(args.get("name", "")))
                executed = True
            elif name == "remember":
                fact = args.get("fact", "")
                if fact:
                    memory_data["facts"].append(fact)
                    memory_data["facts"] = memory_data["facts"][-50:]
                    save_memory()
                    say(f"Запомнила: {fact}.")
                    executed = True
            elif name == "joke":
                say(pick_phrase("joke"))
                executed = True
            elif name == "stop":
                stop_speaking()
                executed = True
        except Exception as e:
            log_ui("system", f"Ошибка действия {name}: {e}")
    return executed


# ==================== TELEGRAM ====================
def tg_api_call(method, payload):
    if not TELEGRAM_BOT_TOKEN or "ВАШ_ТОКЕН" in TELEGRAM_BOT_TOKEN:
        return {"ok": False, "description": "Токен Telegram не настроен."}
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    data = urllib.parse.urlencode(payload).encode("utf-8")
    try:
        req = urllib.request.Request(url, data=data)
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"ok": False, "description": str(e)}


def tg_send(text, chat_id=None):
    global LAST_TG_MSG_ID, LAST_TG_TEXT, LAST_TG_CHAT_ID
    target = chat_id or TELEGRAM_CHANNEL_ID
    res = tg_api_call("sendMessage", {"chat_id": target, "text": text})
    if res.get("ok"):
        result = res.get("result", {})
        LAST_TG_MSG_ID = result.get("message_id")
        LAST_TG_TEXT = text
        LAST_TG_CHAT_ID = target
        return None
    return f"Ошибка Telegram: {res.get('description')}"


def tg_edit(new_text, chat_id=None):
    global LAST_TG_TEXT
    if LAST_TG_MSG_ID is None:
        return "Нет сообщения для изменения."
    target = chat_id or LAST_TG_CHAT_ID or TELEGRAM_CHANNEL_ID
    res = tg_api_call("editMessageText", {
        "chat_id": target,
        "message_id": LAST_TG_MSG_ID,
        "text": new_text
    })
    if res.get("ok"):
        LAST_TG_TEXT = new_text
        return None
    return f"Ошибка редактирования: {res.get('description')}"


def tg_delete(chat_id=None):
    global LAST_TG_MSG_ID, LAST_TG_TEXT
    if LAST_TG_MSG_ID is None:
        return "Нечего удалять."
    target = chat_id or LAST_TG_CHAT_ID or TELEGRAM_CHANNEL_ID
    res = tg_api_call("deleteMessage", {"chat_id": target, "message_id": LAST_TG_MSG_ID})
    if res.get("ok"):
        LAST_TG_MSG_ID = None
        LAST_TG_TEXT = ""
        return None
    return f"Ошибка удаления: {res.get('description')}"


def expand_text_detailed(topic, detailed=False, emojis=True):
    if not ollama:
        if "блин" in topic.lower():
            return BLINS_RECIPE
        return topic
    style = "Подробно, с эмодзи, красивыми абзацами и списками." if detailed else "Кратко, 1-3 предложения."
    if emojis:
        style += " Добавь смайлики/эмодзи."
    try:
        resp = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{
                "role": "user",
                "content": (
                    f"Напиши текст для Telegram-канала на тему: «{topic}». "
                    f"{style} Без мата."
                )
            }],
            options={"num_predict": 400, "temperature": 0.7}
        )
        return resp["message"]["content"].strip()
    except Exception:
        if "блин" in topic.lower():
            return BLINS_RECIPE
        return topic


# ==================== УПРАВЛЕНИЕ ПК ====================
def find_exe_path(candidates):
    for name in candidates:
        p = shutil.which(name)
        if p:
            return p
    if OS != "Windows":
        return None
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")
    common = [
        os.path.join(pf, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(pf86, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(local, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(pf86, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(pf, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(local, "Yandex", "YandexBrowser", "Application", "browser.exe"),
        os.path.join(pf, "Yandex", "YandexBrowser", "Application", "browser.exe"),
        os.path.join(local, "Telegram Desktop", "Telegram.exe"),
        os.path.join(pf, "Telegram Desktop", "Telegram.exe"),
    ]
    for path in common:
        if path and os.path.exists(path):
            return path
    return None


def find_start_menu_shortcut(name):
    if OS != "Windows":
        return None
    name_l = name.lower().strip()
    if not name_l:
        return None
    roots = [
        os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                     r"Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.environ.get("APPDATA", ""),
                     r"Microsoft\Windows\Start Menu\Programs"),
    ]
    best = None
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _, files in os.walk(root):
            for fn in files:
                if not fn.lower().endswith(".lnk"):
                    continue
                title = os.path.splitext(fn)[0].lower()
                if name_l in title:
                    full = os.path.join(dirpath, fn)
                    if title == name_l:
                        return full
                    best = best or full
    return best


def open_app_smart(text):
    t = text.lower()
    raw_name = re.sub(r"^(открой|запусти|включи)\s+", "", t).strip(" ,.!?")
    if raw_name:
        sc = find_start_menu_shortcut(raw_name)
        if sc:
            os.startfile(sc)
            say(f"{'Нашла' if CURRENT_VOICE_MODE == 'female' else 'Нашёл'} {raw_name}. {pick_phrase('done')}")
            return True
    if "браузер" in t:
        path = find_exe_path(["chrome.exe", "msedge.exe", "browser.exe", "firefox.exe"])
        if path:
            subprocess.Popen([path])
            say("Открываю браузер.")
        else:
            webbrowser.open("https://www.google.com")
            say("Открываю страницу в браузере.")
        return True
    if "ютуб" in t or "youtube" in t:
        webbrowser.open("https://youtube.com")
        say("Открываю YouTube.")
        return True
    if "гугл" in t:
        webbrowser.open("https://google.com")
        say("Открываю Google.")
        return True
    if "вконтакте" in t or "вк" in t:
        webbrowser.open("https://vk.com")
        say("Открываю ВКонтакте.")
        return True
    if "гитхаб" in t or "github" in t:
        webbrowser.open("https://github.com")
        say("Открываю GitHub.")
        return True
    if "проводник" in t:
        subprocess.Popen(["explorer.exe"])
        say("Открываю проводник.")
        return True
    if "блокнот" in t:
        subprocess.Popen(["notepad.exe"])
        say("Открываю блокнот.")
        return True
    if "калькулятор" in t:
        try:
            os.startfile("calc")
        except Exception:
            pass
        say("Открываю калькулятор.")
        return True
    if "телеграм" in t or "telegram" in t:
        path = find_exe_path(["Telegram.exe"])
        if path:
            subprocess.Popen([path])
            say("Открываю Telegram.")
        else:
            webbrowser.open("https://web.telegram.org")
            say("Открываю веб-версию Telegram.")
        return True
    if "стим" in t:
        sc = find_start_menu_shortcut("steam")
        if sc:
            os.startfile(sc)
            say("Открываю Steam.")
            return True
    if "дискорд" in t:
        sc = find_start_menu_shortcut("discord")
        if sc:
            os.startfile(sc)
            say("Открываю Discord.")
            return True
    return False


def close_program(name):
    try:
        if OS == "Windows":
            subprocess.run(["taskkill", "/IM", f"{name}.exe", "/F"], capture_output=True)
        else:
            subprocess.run(["pkill", name], capture_output=True)
        return f"{name} закрыта." if CURRENT_VOICE_MODE == "female" else f"{name} закрыта, бл+ять."
    except Exception as e:
        return f"Не удалось: {e}"


def minimize_all():
    try:
        if OS == "Windows":
            pyautogui.hotkey("win", "d")
            return "Свернула окна." if CURRENT_VOICE_MODE == "female" else "Свёрнуто всё, нах+уй."
        return "Только Windows."
    except Exception as e:
        return f"Ошибка: {e}"


def close_browser_tabs(count=1):
    try:
        for _ in range(count):
            pyautogui.hotkey("ctrl", "w")
            time.sleep(0.2)
        return f"Закрыла вкладок: {count}." if CURRENT_VOICE_MODE == "female" else f"Закрыл вкладок: {count}, сук+а."
    except Exception as e:
        return f"Ошибка: {e}"


def play_music(text):
    q = re.sub(r"^(включи|поставь)\s+(музыку|песню)?\s*", "", text, flags=re.I).strip(" ,.!?")
    if q:
        webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}")
        say(f"Ищу {q} на ютубе.")
    else:
        webbrowser.open("https://music.youtube.com/")
        say("Открываю Ютуб Музыку.")


# ==================== 5-СЕК ОКНО ====================
def extend_direct_listen():
    global LAST_SPEECH_TIME
    direct_listen.set()
    LAST_SPEECH_TIME = time.time()
    ui_q.put(("state", "active"))


def direct_listen_watcher():
    while True:
        time.sleep(0.5)
        if direct_listen.is_set() and not mute.is_set():
            if time.time() - LAST_SPEECH_TIME > DIRECT_LISTEN_WINDOW:
                direct_listen.clear()
                ui_q.put(("state", "idle"))
                log_ui("system", "Окно диалога закрыто (5 сек тишины).")


# ==================== СЛУХ ====================
def resample_to_16k(samples, orig_sr):
    if orig_sr == TARGET_SR:
        return samples
    n_out = int(len(samples) * TARGET_SR / orig_sr)
    if n_out <= 0:
        return np.empty(0, dtype=np.int16)
    x_old = np.linspace(0, 1, len(samples))
    x_new = np.linspace(0, 1, n_out)
    return np.interp(x_new, x_old, samples).astype(np.int16)


def audio_callback(indata, frames, time_info, status):
    if mute.is_set() or paused.is_set():
        return
    mono = indata[:, 0] if indata.ndim > 1 else indata
    pcm_q.put(mono.copy())


def transcribe_16k(raw_bytes):
    if whisper is None:
        return ""
    audio = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    try:
        segs, _ = whisper.transcribe(
            audio, language="ru", vad_filter=False,
            beam_size=BEAM_SIZE, without_timestamps=True,
            condition_on_previous_text=False,
            initial_prompt="Астро, открой, скажи, что на экране, напиши в тг, стоп, анекдот."
        )
        return " ".join(s.text.strip() for s in segs).strip()
    except Exception as e:
        log_ui("system", f"Whisper ошибка: {e}")
        return ""


def handle_heard_text(text):
    low = text.lower().strip()
    log_ui("heard", text)
    if not low:
        return
    has_wake = any(w in low for w in WAKE_WORDS)
    if has_wake:
        for w in WAKE_WORDS:
            low = low.replace(w, "").strip(" ,.!?")
        extend_direct_listen()
        if low:
            threading.Thread(target=handle_command, args=(low,), daemon=True).start()
        else:
            threading.Thread(target=lambda: say(pick_phrase("wake")), daemon=True).start()
    elif direct_listen.is_set():
        extend_direct_listen()
        threading.Thread(target=handle_command, args=(low,), daemon=True).start()


def listen_loop():
    global whisper, tts_model, models_ready, _last_loud_comment
    try:
        cpu_threads = os.cpu_count() or 4
        torch.set_num_threads(cpu_threads)
        whisper = WhisperModel(
            MODEL_SIZE, device="cpu", compute_type="int8",
            cpu_threads=cpu_threads, num_workers=1
        )
        log_ui("system", "Whisper загружен.")
    except Exception as e:
        log_ui("system", f"Whisper ошибка: {e}")

    try:
        log_ui("system", "Загружаю Silero TTS...")
        torch.hub._validate_not_a_forked_repo = lambda *a, **kw: True
        loaded = torch.hub.load(
            "snakers4/silero-models", "silero_tts",
            language="ru", speaker="v3_1_ru", trust_repo=True,
            skip_validation=True
        )
        tts_model = loaded[0] if isinstance(loaded, tuple) else loaded
        tts_model.to(torch.device("cpu"))
        log_ui("system", "Silero TTS загружен.")
    except Exception as e:
        log_ui("system", f"Silero TTS ошибка: {e}. Включаю резервный голос Windows SAPI.")
        tts_model = None

    models_ready = True
    ui_q.put(("ready", None))

    try:
        dev_info = sd.query_devices(kind="input")
        orig_sr = int(dev_info["default_samplerate"])
        log_ui("system", f"Микрофон: {dev_info['name']} ({orig_sr} Гц)")
    except Exception as e:
        log_ui("system", f"Микрофон не найден: {e}")
        return

    blocksize = int(orig_sr * FRAME_MS / 1000)
    rem = np.empty(0, dtype=np.int16)

    try:
        with sd.InputStream(
            samplerate=orig_sr, channels=1, dtype="int16",
            blocksize=blocksize, callback=audio_callback
        ):
            buf, speaking, silence = [], False, 0
            while True:
                try:
                    chunk = pcm_q.get(timeout=0.15)
                except queue.Empty:
                    continue

                if mute.is_set() or paused.is_set():
                    while True:
                        try:
                            pcm_q.get_nowait()
                        except queue.Empty:
                            break
                    buf.clear()
                    speaking = False
                    silence = 0
                    rem = np.empty(0, dtype=np.int16)
                    continue

                chunk_16k = resample_to_16k(chunk, orig_sr)
                if len(rem):
                    chunk_16k = np.concatenate([rem, chunk_16k])

                while len(chunk_16k) >= FRAME_SAMPLES_16K:
                    frame_arr = chunk_16k[:FRAME_SAMPLES_16K]
                    chunk_16k = chunk_16k[FRAME_SAMPLES_16K:]
                    frame = frame_arr.tobytes()

                    if not direct_listen.is_set():
                        rms = float(np.sqrt(np.mean((frame_arr.astype(np.float32) / 32768.0) ** 2)))
                        now = time.time()
                        if rms > LOUD_THRESHOLD and (now - _last_loud_comment) > LOUD_COOLDOWN:
                            _last_loud_comment = now
                            threading.Thread(target=say, args=(pick_phrase("loud"),), daemon=True).start()

                    try:
                        is_sp = vad.is_speech(frame, TARGET_SR)
                    except Exception:
                        is_sp = False

                    if is_sp:
                        speaking = True
                        silence = 0
                        buf.append(frame)
                    elif speaking:
                        buf.append(frame)
                        silence += 1
                        if silence >= SILENCE_LIMIT:
                            raw = b"".join(buf)
                            buf.clear()
                            speaking = False
                            silence = 0
                            if len(raw) > FRAME_BYTES_16K * 5:
                                text = transcribe_16k(raw)
                                if text:
                                    handle_heard_text(text)
                rem = chunk_16k
    except Exception as e:
        log_ui("system", f"Ошибка микрофона: {e}")


# ==================== КОМАНДЫ ====================
def handle_command(text):
    low = text.lower().strip()
    log_ui("user", text)
    extend_direct_listen()
    auto_extract_facts(text)

    if any(w in low for w in ("стоп", "замолчи", "хватит", "тихо")):
        stop_speaking()
        return

    vision_triggers = (
        "что на экране", "посмотри на экран", "глянь на экран", "что открыто",
        "опиши экран", "что происходит на экране", "что я делаю", "посмотри что там"
    )
    if any(k in low for k in vision_triggers):
        threading.Thread(target=comment_on_screen, args=(False,), daemon=True).start()
        return

    if "сверни" in low and "все" in low:
        say(minimize_all())
        return
    if "закрой вкладк" in low:
        say(close_browser_tabs(1))
        return
    if low.startswith("закрой "):
        parts = low.split("закрой", 1)[1].strip().split()
        if parts:
            say(close_program(parts[0]))
            return
    if "расскажи анекдот" in low or "пошути" in low or "анекдот" in low:
        say(pick_phrase("joke"))
        return
    if "спасибо" in low or "благодарю" in low:
        say(pick_phrase("thanks"))
        return
    if "который час" in low or "сколько времени" in low or "какое время" in low:
        now = datetime.now().strftime("%H:%M")
        say(f"Сейчас {now}.")
        return
    if "какое сегодня число" in low or "какая дата" in low:
        now = datetime.now().strftime("%d.%m.%Y")
        say(f"Сегодня {now}.")
        return
    if "скриншот" in low:
        pyautogui.screenshot(os.path.join(BASE_DIR, "screenshot.png"))
        say("Скриншот сохранён.")
        return
    if "громче" in low:
        pyautogui.press("volumeup", presses=3)
        say("Громче.")
        return
    if "тише" in low:
        pyautogui.press("volumedown", presses=3)
        say("Тише.")
        return
    if "погода" in low:
        city = re.sub(r".*погода\s*(в|во)?\s*", "", low).strip(" ,.!?") or "Москва"
        w = get_weather_short(city)
        if w:
            say(f"Погода: {w}")
        else:
            say("Не удалось узнать погоду.")
        return

    if any(k in low for k in ("напиши в тг", "зайди в тг", "отправь в тг", "напиши в телеграм")):
        task = re.sub(r"^(напиши|зайди|отправь)\s+в\s+(тг|телеграм|канал)[,\s]*", "", text, flags=re.I).strip(" ,.!?")
        detailed = any(w in low for w in ("подробней", "подробнее", "подробно"))
        with_emoji = any(w in low for w in ("смайлик", "смайлы", "эмодзи", "emoji"))
        topic = re.sub(r"(подробней|подробнее|подробно|смайлики|смайлы|эмодзи)", "", task, flags=re.I).strip(" ,.!?") or "Привет из ASTRO 😉"
        if "блин" in topic.lower():
            msg = BLINS_RECIPE
            if detailed:
                msg += "\n\n💡 Совет: добавь 1 ст. л. сахара для сладости или щепотку соли для вкуса."
        else:
            msg = expand_text_detailed(topic, detailed=detailed, emojis=with_emoji)
        err = tg_send(msg)
        if err:
            log_ui("system", err)
            say(err)
        else:
            say("Отправила сообщение в Telegram." if CURRENT_VOICE_MODE == "female" else "Отправил в Telegram, нах+уй.")
        return

    if "измени сообщение" in low or "поменяй сообщение" in low or "отредактируй сообщение" in low:
        new_text = re.sub(r"^.*?(сообщение)[,\s]*(в тг|в телеграм)?[,\s]*(на\s+)?", "", text, flags=re.I).strip(" ,.!?")
        if not new_text:
            say("А на что изменить-то?" if CURRENT_VOICE_MODE == "female" else "На что менять, бл+ять?")
            return
        err = tg_edit(new_text)
        if err:
            log_ui("system", err)
            say(err)
        else:
            say("Изменила сообщение." if CURRENT_VOICE_MODE == "female" else "Поменял сообщение, сук+а.")
        return

    if "удали сообщение" in low or "убери сообщение" in low or "удали из тг" in low:
        err = tg_delete()
        if err:
            log_ui("system", err)
            say(err)
        else:
            say("Удалила сообщение из Telegram." if CURRENT_VOICE_MODE == "female" else "Снёс сообщение к хуям.")
        return

    if "запомни" in low:
        fact = re.sub(r"^.*?запомни[,\s]*(?:что\s+)?", "", text, flags=re.I).strip(" ,.!?")
        if fact:
            memory_data["facts"].append(fact)
            memory_data["facts"] = memory_data["facts"][-50:]
            save_memory()
            say(f"Запомнила: {fact}." if CURRENT_VOICE_MODE == "female" else f"Запомнил: {fact}, бл+ять.")
        return

    if "что ты помнишь" in low or "что обо мне помнишь" in low:
        facts = memory_data.get("facts", [])
        if not facts:
            say("Я пока ничего о вас не помню." if CURRENT_VOICE_MODE == "female" else "Ничего я о тебе не помню, ху+ли.")
        else:
            say("Я помню: " + "; ".join(facts[-10:]))
        return

    # Быстрые команды открытия / музыки
    if "включи музыку" in low or "включи песню" in low:
        play_music(text)
        return
    if any(low.startswith(p) for p in ("открой ", "запусти ")):
        if open_app_smart(text):
            return

    # Если есть глагол действия — спрашиваем планировщик
    action_verbs = (
        "открой", "запусти", "включи", "выключи", "закрой", "сверни",
        "найди", "загугли", "поищи", "поставь", "переключи", "скачай",
        "покажи", "сделай", "отправь"
    )
    if any(v in low for v in action_verbs):
        actions = llm_decide_actions(text)
        if actions:
            log_ui("system", f"План: {actions}")
            if execute_actions(actions):
                add_history("user", text)
                return

    # Обычный диалог
    add_history("user", text)
    need_internet = any(k in low for k in (
        "что такое", "кто такой", "кто такая", "где находится",
        "когда", "почему", "как работает", "сколько", "новости", "найди", "загугли"
    ))
    ctx = fetch_internet_context(text) if need_internet else ""
    if ctx:
        log_ui("system", "Нашла информацию в интернете, пересказываю...")

    def gen():
        for s in ask_ollama_stream(text, ctx):
            yield s
    say_stream(gen())


# ==================== ФОНОВЫЙ РЕЖИМ ====================
def background_commentator():
    while True:
        time.sleep(random.randint(120, 280))
        if not BACKGROUND_COMMENTS_ENABLED or mute.is_set() or direct_listen.is_set() or paused.is_set():
            continue
        now = time.time()
        if VISION_ENABLED and (now - _last_vision_comment) > VISION_COMMENT_COOLDOWN and random.random() < 0.6:
            if ollama:
                threading.Thread(target=comment_on_screen, args=(True,), daemon=True).start()
                continue
        if random.random() < 0.45:
            win = get_active_window_title()
            if win and random.random() < 0.65:
                phrase = (
                    f"Кстати, вижу вы в {win[:40]}... Не забудьте отдохнуть."
                    if CURRENT_VOICE_MODE == "female" else
                    f"Чё застрял в {win[:40]}, бл+ять? Отдохни, сук+а."
                )
                threading.Thread(target=say, args=(phrase,), daemon=True).start()
                continue
        cat = "joke" if random.random() < 0.5 else "comment"
        threading.Thread(target=say, args=(pick_phrase(cat),), daemon=True).start()


# ==================== КАРТИНКИ ====================
def load_first_existing(names):
    for fn in names:
        p = os.path.join(BASE_DIR, fn)
        if os.path.exists(p):
            try:
                return Image.open(p).convert("RGBA")
            except Exception:
                pass
    return None


def make_circular_avatar(img, size):
    img = img.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


# ==================== UI ====================
ctk.set_appearance_mode("dark")


class AstroUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("АСТРО — ИИ Ассистент v6.1")
        self.geometry("1240x790")
        self.minsize(1000, 650)
        self.configure(fg_color="#0b0b12")

        self.current_volume = 0.0
        self.smooth_volume = 0.0
        self.state_text = "ЗАГРУЗКА..."
        self._last_avatar_size = 0
        self.avatar_small = None

        self.avatar_orig = load_first_existing(("avatar.png", "avatar.jpg", "avatar.jpeg"))
        self.logo_orig = load_first_existing(("astro_logo.png", "astro_logo.jpg", "astro_logo.jpeg"))

        self.header = ctk.CTkFrame(self, fg_color="#12121e", height=48, corner_radius=0)
        self.header.pack(side="top", fill="x")
        self.header.pack_propagate(False)

        if self.logo_orig is not None:
            logo_r = self.logo_orig.resize((120, 32), Image.LANCZOS)
            self.logo_ctk = ctk.CTkImage(light_image=logo_r, dark_image=logo_r, size=(120, 32))
            ctk.CTkLabel(self.header, image=self.logo_ctk, text="").pack(side="left", padx=(14, 10), pady=6)
        else:
            ctk.CTkLabel(
                self.header, text="ASTRO",
                font=ctk.CTkFont(size=18, weight="bold"), text_color="#ffffff"
            ).pack(side="left", padx=16, pady=6)

        self.header_status = ctk.CTkLabel(
            self.header, text="● ЗАГРУЗКА",
            font=ctk.CTkFont(size=11, weight="bold"), text_color="#c084fc"
        )
        self.header_status.pack(side="right", padx=16, pady=6)

        self.body = ctk.CTkFrame(self, fg_color="#0b0b12", corner_radius=0)
        self.body.pack(fill="both", expand=True)

        self.left = ctk.CTkFrame(self.body, fg_color="#0b0b12", corner_radius=0)
        self.left.pack(side="left", fill="both", expand=True, padx=(14, 8), pady=10)

        self.pills = ctk.CTkFrame(self.left, fg_color="#0b0b12")
        self.pills.pack(fill="x", pady=(0, 8))

        self.pill_power = ctk.CTkButton(
            self.pills, text="● Выключена", width=115, height=26,
            fg_color="#161626", hover_color="#262644",
            text_color="#f87171", corner_radius=13,
            border_width=1, border_color="#3b1d2e",
            command=self.toggle_pause
        )
        self.pill_power.pack(side="left", padx=(0, 6))

        self.pill_vision = ctk.CTkButton(
            self.pills, text="● Зрение: ВКЛ", width=115, height=26,
            fg_color="#161626", hover_color="#262644",
            text_color="#34d399", corner_radius=13,
            border_width=1, border_color="#1f3b2e",
            command=self.toggle_vision
        )
        self.pill_vision.pack(side="left", padx=4)

        for txt, col in ((f"{OLLAMA_MODEL}", "#34d399"), ("Smart v6.1", "#a78bfa"), ("5 сек окно", "#38bdf8")):
            ctk.CTkLabel(
                self.pills, text=f"● {txt}",
                fg_color="#141420", corner_radius=13,
                text_color=col, font=ctk.CTkFont(size=11, weight="bold"),
                padx=10, height=26
            ).pack(side="left", padx=4)

        self.stage = ctk.CTkFrame(self.left, fg_color="#0e0e18", corner_radius=18)
        self.stage.pack(fill="x", pady=(0, 10))

        self.canvas = tk.Canvas(
            self.stage, bg="#0e0e18", highlightthickness=0,
            width=520, height=230
        )
        self.canvas.pack(pady=(8, 2))

        self.stage_label = ctk.CTkLabel(
            self.stage, text="ЗАГРУЗКА...",
            font=ctk.CTkFont(size=12, weight="bold"), text_color="#7dd3fc"
        )
        self.stage_label.pack(pady=(0, 10))

        self.mic_card = ctk.CTkFrame(
            self.left, fg_color="#11111c", corner_radius=14,
            border_width=1, border_color="#23233a"
        )
        self.mic_card.pack(fill="x", pady=(0, 10))

        self.mic_top = ctk.CTkFrame(self.mic_card, fg_color="#11111c")
        self.mic_top.pack(fill="x", padx=16, pady=(12, 4))

        self.mic_left = ctk.CTkLabel(
            self.mic_top, text="●  Микрофон активен — скажите «Астро» или F9",
            font=ctk.CTkFont(size=12, weight="bold"), text_color="#c084fc"
        )
        self.mic_left.pack(side="left")

        ctk.CTkButton(
            self.mic_top, text="👁 Посмотреть на экран", width=175, height=28,
            fg_color="#1e1b4b", hover_color="#312e81",
            text_color="#c7d2fe", corner_radius=10,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: threading.Thread(target=comment_on_screen, args=(False,), daemon=True).start()
        ).pack(side="right")

        self.mic_wave = tk.Canvas(self.mic_card, bg="#11111c", highlightthickness=0, height=28)
        self.mic_wave.pack(fill="x", padx=16, pady=(0, 8))

        self.mic_sub = ctk.CTkLabel(
            self.mic_card,
            text=f"Окно диалога 5 сек. Голос: {VOICE_MODES[CURRENT_VOICE_MODE]['label']} ({TTS_SPEAKER}). Зрение: {VISION_MODEL}",
            font=ctk.CTkFont(size=11), text_color="#6b7280"
        )
        self.mic_sub.pack(anchor="w", padx=16, pady=(0, 10))

        self.chat_area = ctk.CTkScrollableFrame(
            self.left, fg_color="#0b0b12", corner_radius=0,
            scrollbar_button_color="#2b2b44"
        )
        self.chat_area.pack(fill="both", expand=True, pady=(0, 8))

        self.current_assistant_label = None
        self.current_assistant_text = ""

        self.input_row = ctk.CTkFrame(self.left, fg_color="#11111c", corner_radius=16)
        self.input_row.pack(fill="x")

        self.entry = ctk.CTkEntry(
            self.input_row,
            placeholder_text="Напиши, если не хочешь говорить...",
            fg_color="#181826", border_color="#2d2d48",
            border_width=1, text_color="#ffffff",
            corner_radius=12, height=42
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=8)
        self.entry.bind("<Return>", self.on_send)

        ctk.CTkButton(
            self.input_row, text="Отправить", width=100, height=42,
            fg_color="#4f46e5", hover_color="#4338ca",
            corner_radius=12, font=ctk.CTkFont(weight="bold"),
            command=self.on_send
        ).pack(side="left", padx=(0, 6), pady=8)

        ctk.CTkButton(
            self.input_row, text="Стоп", width=70, height=42,
            fg_color="#1f1f30", hover_color="#3b1d2e",
            text_color="#f87171", corner_radius=12,
            command=stop_speaking
        ).pack(side="left", padx=(0, 10), pady=8)

        self.right = ctk.CTkFrame(self.body, fg_color="#10101a", width=340, corner_radius=16)
        self.right.pack(side="right", fill="y", padx=(8, 14), pady=10)
        self.right.pack_propagate(False)

        self.tabs = ctk.CTkFrame(self.right, fg_color="#10101a")
        self.tabs.pack(fill="x", padx=12, pady=(12, 8))

        self.tab_btns = {}
        for idx, name in enumerate(("Обзор", "Память", "Голос")):
            b = ctk.CTkButton(
                self.tabs, text=name, width=86, height=28,
                fg_color="#4f46e5" if idx == 0 else "#181826",
                hover_color="#312e81", corner_radius=8,
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda n=name: self.switch_tab(n)
            )
            b.pack(side="left", padx=3)
            self.tab_btns[name] = b

        self.tab_content = ctk.CTkFrame(self.right, fg_color="#10101a")
        self.tab_content.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self._build_overview_tab()
        self._build_memory_tab()
        self._build_voice_tab()
        self.tab_frames = {
            "Обзор": self.overview_frame,
            "Память": self.memory_frame,
            "Голос": self.voice_frame
        }
        self.switch_tab("Обзор")

        if keyboard:
            try:
                keyboard.add_hotkey("f9", lambda: self.after(0, self.on_listen_now))
                keyboard.add_hotkey("esc", lambda: self.after(0, stop_speaking))
            except Exception:
                pass

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(50, self.animate_loop)
        self.after(50, self.process_ui_queue)
        self.after(1000, self.update_system_stats)

    def _build_overview_tab(self):
        self.overview_frame = ctk.CTkFrame(self.tab_content, fg_color="#10101a")
        grid = ctk.CTkFrame(self.overview_frame, fg_color="#10101a")
        grid.pack(fill="x", pady=(0, 10))

        self.cpu_val_lbl = self._make_stat_card(grid, "ЦП", "0%", "#f59e0b", 0, 0)
        self.ram_val_lbl = self._make_stat_card(grid, "ПАМЯТЬ", "0%", "#10b981", 0, 1)
        self.disk_val_lbl = self._make_stat_card(grid, "ДИСК C:", "0%", "#eab308", 1, 0)

        self.uptime_lbl = ctk.CTkLabel(
            grid, text="⏱ 00:00:00\n● Онлайн",
            fg_color="#161624", corner_radius=12,
            font=ctk.CTkFont(size=11), text_color="#a5b4fc",
            width=140, height=76
        )
        self.uptime_lbl.grid(row=1, column=1, padx=4, pady=4, sticky="nsew")

        self.cpu_graph = tk.Canvas(
            self.overview_frame, bg="#161624", highlightthickness=0, height=70
        )
        self.cpu_graph.pack(fill="x", pady=(4, 8))
        self.cpu_history = [0] * 40

        ctk.CTkLabel(
            self.overview_frame, text="Диски",
            font=ctk.CTkFont(size=12, weight="bold"), text_color="#9ca3af"
        ).pack(anchor="w", pady=(2, 4))

        self.disk_bars = []
        if psutil:
            try:
                for part in psutil.disk_partitions():
                    if "cdrom" in part.opts or not part.fstype:
                        continue
                    try:
                        usage = psutil.disk_usage(part.mountpoint)
                    except Exception:
                        continue
                    row = ctk.CTkFrame(self.overview_frame, fg_color="#161624", corner_radius=10)
                    row.pack(fill="x", pady=3)
                    ctk.CTkLabel(
                        row, text=f"{part.device} — {part.fstype}",
                        font=ctk.CTkFont(size=11, weight="bold"), text_color="#e5e7eb"
                    ).pack(anchor="w", padx=10, pady=(6, 2))
                    pb = ctk.CTkProgressBar(row, height=6, progress_color="#eab308", fg_color="#26263a")
                    pb.set(usage.percent / 100.0)
                    pb.pack(fill="x", padx=10, pady=(0, 4))
                    ctk.CTkLabel(
                        row, text=f"{usage.used/1e9:.1f} ГБ / {usage.total/1e9:.1f} ГБ ({usage.percent:.0f}%)",
                        font=ctk.CTkFont(size=10), text_color="#9ca3af"
                    ).pack(anchor="w", padx=10, pady=(0, 6))
                    self.disk_bars.append(pb)
            except Exception:
                pass

    def _make_stat_card(self, parent, title, val_text, color, r, c):
        card = ctk.CTkFrame(parent, fg_color="#161624", corner_radius=12, width=140, height=76)
        card.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")
        card.grid_propagate(False)
        ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=10, weight="bold"), text_color="#9ca3af").pack(anchor="w", padx=10, pady=(8, 0))
        lbl = ctk.CTkLabel(card, text=val_text, font=ctk.CTkFont(size=20, weight="bold"), text_color=color)
        lbl.pack(anchor="w", padx=10, pady=(0, 6))
        return lbl

    def _build_memory_tab(self):
        self.memory_frame = ctk.CTkFrame(self.tab_content, fg_color="#10101a")
        self.mem_box = ctk.CTkTextbox(
            self.memory_frame, fg_color="#161624", text_color="#cbd5e1",
            font=ctk.CTkFont(size=12), wrap="word", corner_radius=12
        )
        self.mem_box.pack(fill="both", expand=True, pady=4)
        self.refresh_memory_tab()

    def _build_voice_tab(self):
        self.voice_frame = ctk.CTkFrame(self.tab_content, fg_color="#10101a")
        ctk.CTkLabel(
            self.voice_frame, text="Выбор голоса",
            font=ctk.CTkFont(size=14, weight="bold"), text_color="#ffffff"
        ).pack(anchor="w", pady=(4, 8))

        self.btn_female = ctk.CTkButton(
            self.voice_frame, text="♀ Женский (kseniya) — скромный",
            height=38, corner_radius=12,
            fg_color="#4f46e5" if CURRENT_VOICE_MODE == "female" else "#1f1f30",
            command=lambda: self.set_voice("female")
        )
        self.btn_female.pack(fill="x", pady=4)

        self.btn_male = ctk.CTkButton(
            self.voice_frame, text="♂ Мужской (aidar) — грубый",
            height=38, corner_radius=12,
            fg_color="#4f46e5" if CURRENT_VOICE_MODE == "male" else "#1f1f30",
            command=lambda: self.set_voice("male")
        )
        self.btn_male.pack(fill="x", pady=4)

        self.rude_switch = ctk.CTkSwitch(
            self.voice_frame, text="Мат (для мужского)",
            onvalue=True, offvalue=False,
            progress_color="#ec4899",
            command=self.on_toggle_rude
        )
        if RUDENESS:
            self.rude_switch.select()
        self.rude_switch.pack(anchor="w", pady=12)

        self.vision_switch = ctk.CTkSwitch(
            self.voice_frame, text="Зрение (Vision) — комментировать экран",
            onvalue=True, offvalue=False,
            progress_color="#38bdf8",
            command=self.on_toggle_vision
        )
        if VISION_ENABLED:
            self.vision_switch.select()
        self.vision_switch.pack(anchor="w", pady=6)

        ctk.CTkButton(
            self.voice_frame, text="👁 Глянуть на экран сейчас",
            height=36, corner_radius=12,
            fg_color="#1e1b4b", hover_color="#312e81",
            command=lambda: threading.Thread(target=comment_on_screen, args=(False,), daemon=True).start()
        ).pack(fill="x", pady=(10, 4))

        ctk.CTkButton(
            self.voice_frame, text="🔊 Проверить голос",
            height=36, corner_radius=12,
            fg_color="#1f1f30", hover_color="#312e81",
            command=lambda: threading.Thread(target=lambda: say(pick_phrase("wake")), daemon=True).start()
        ).pack(fill="x", pady=4)

    def switch_tab(self, name):
        for k, f in self.tab_frames.items():
            f.pack_forget()
            self.tab_btns[k].configure(fg_color="#4f46e5" if k == name else "#181826")
        self.tab_frames[name].pack(fill="both", expand=True)

    def refresh_memory_tab(self):
        try:
            self.mem_box.configure(state="normal")
            self.mem_box.delete("1.0", "end")
            facts = memory_data.get("facts", [])
            if facts:
                self.mem_box.insert("end", "Что я запомнила:\n\n" + "\n".join("• " + f for f in facts[-25:]))
            else:
                self.mem_box.insert("end", "Память пуста.\nСкажите: «Астро, запомни, что...»")
            self.mem_box.configure(state="disabled")
        except Exception:
            pass

    def update_system_stats(self):
        if psutil:
            try:
                cpu = psutil.cpu_percent(interval=None)
                ram = psutil.virtual_memory().percent
                disk = psutil.disk_usage("C:\\").percent if OS == "Windows" else psutil.disk_usage("/").percent
                self.cpu_val_lbl.configure(text=f"{cpu:.0f}%")
                self.ram_val_lbl.configure(text=f"{ram:.0f}%")
                self.disk_val_lbl.configure(text=f"{disk:.0f}%")
                self.cpu_history.append(cpu)
                self.cpu_history = self.cpu_history[-40:]

                self.cpu_graph.delete("all")
                w = max(200, self.cpu_graph.winfo_width())
                h = 70
                self.cpu_graph.create_line(0, h - 10, w, h - 10, fill="#2a2a44")
                pts = []
                step = w / max(1, len(self.cpu_history) - 1)
                for i, val in enumerate(self.cpu_history):
                    x = i * step
                    y = h - (val / 100.0) * (h - 10)
                    pts.extend([x, y])
                if len(pts) >= 4:
                    self.cpu_graph.create_line(*pts, fill="#f59e0b", width=2, smooth=True)

                uptime_sec = int(time.time() - psutil.boot_time())
                hh = uptime_sec // 3600
                mm = (uptime_sec % 3600) // 60
                ss = uptime_sec % 60
                self.uptime_lbl.configure(text=f"⏱ {hh:02d}:{mm:02d}:{ss:02d}\n● Онлайн")
            except Exception:
                pass
        self.after(1000, self.update_system_stats)

    def animate_loop(self):
        self.smooth_volume += (self.current_volume - self.smooth_volume) * 0.25
        v = min(max(self.smooth_volume, 0.0), 1.0)
        active = self.state_text in ("СЛУШАЮ...", "ГОВОРЮ...")
        size = int(84 + v * 40 + (10 if active else 0))

        self.canvas.delete("all")
        cx, cy = 260, 115

        glow_r = size + 36 + int(v * 30)
        self.canvas.create_oval(
            cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r,
            fill="#101024", outline=""
        )

        num_spikes = 36
        for i in range(num_spikes):
            ang = i * (2 * math.pi / num_spikes) + time.time() * 0.6
            r1 = size * 0.94
            r2 = size + 13 + int(v * 26) + (6 if i % 2 == 0 else 0)
            x1 = cx + r1 * math.cos(ang)
            y1 = cy + r1 * math.sin(ang)
            x2 = cx + r2 * math.cos(ang)
            y2 = cy + r2 * math.sin(ang)
            self.canvas.create_line(x1, y1, x2, y2, fill="#818cf8", width=2)

        for r, col in (
            (size + 12, "#1e1b4b"),
            (size + 4, "#312e81"),
            (size - 4, "#4f46e5"),
            (size - 14, "#6366f1"),
        ):
            if r > 0:
                self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=col, outline="")

        if self.avatar_orig is not None:
            inner = max(56, int(size * 1.65))
            if abs(self._last_avatar_size - inner) > 4 or self.avatar_small is None:
                circ = make_circular_avatar(self.avatar_orig, inner)
                self.avatar_small = ImageTk.PhotoImage(circ)
                self._last_avatar_size = inner
            self.canvas.create_image(cx, cy, image=self.avatar_small, anchor="center")

        self.mic_wave.delete("all")
        mw = max(200, self.mic_wave.winfo_width())
        pts = []
        for i in range(0, mw, 8):
            amp = (math.sin(i * 0.05 + time.time() * 6) * (4 + v * 12)) if active else 0
            pts.extend([i, 14 + amp])
        if len(pts) >= 4:
            self.mic_wave.create_line(*pts, fill="#8b5cf6", width=2, smooth=True)

        self.current_volume *= 0.85
        self.after(50, self.animate_loop)

    def _add_user_message(self, text):
        self.current_assistant_label = None
        self.current_assistant_text = ""
        row = ctk.CTkFrame(self.chat_area, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        bubble = ctk.CTkFrame(row, fg_color="#232338", corner_radius=16)
        bubble.pack(side="right", padx=(80, 6))
        ctk.CTkLabel(
            bubble, text=text, justify="left",
            font=ctk.CTkFont(size=13), text_color="#f3f4f6",
            wraplength=480
        ).pack(padx=14, pady=9)

    def _add_assistant_message(self, text=""):
        row = ctk.CTkFrame(self.chat_area, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(
            row, text="✦", width=28, height=28,
            fg_color="#4f46e5", corner_radius=14,
            text_color="#ffffff", font=ctk.CTkFont(size=14, weight="bold")
        ).pack(side="left", anchor="n", padx=(4, 8))
        lbl = ctk.CTkLabel(
            row, text=text, justify="left",
            font=ctk.CTkFont(size=13), text_color="#e5e7eb",
            wraplength=560
        )
        lbl.pack(side="left", anchor="w", padx=(0, 12))
        self.current_assistant_label = lbl
        self.current_assistant_text = text

    def _append_assistant_stream(self, sentence):
        if self.current_assistant_label is None:
            self._add_assistant_message(sentence)
        else:
            self.current_assistant_text = (self.current_assistant_text + " " + sentence).strip()
            try:
                self.current_assistant_label.configure(text=self.current_assistant_text)
            except Exception:
                pass

    def _add_system_line(self, text):
        row = ctk.CTkFrame(self.chat_area, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkLabel(
            row, text=text, font=ctk.CTkFont(size=11), text_color="#6b7280"
        ).pack(anchor="center")

    def process_ui_queue(self):
        try:
            while True:
                kind, payload = ui_q.get_nowait()
                if kind == "system":
                    self._add_system_line(payload)
                    if "Запомнила" in payload or "Запомнил" in payload or "автоматически" in payload:
                        self.refresh_memory_tab()
                elif kind == "heard":
                    self._add_system_line(f"🎧 {payload}")
                elif kind == "user":
                    self._add_user_message(payload)
                elif kind == "assistant":
                    self._add_assistant_message(payload)
                elif kind == "assistant_stream":
                    self._append_assistant_stream(payload)
                elif kind == "volume":
                    self.current_volume = min(float(payload), 1.0)
                elif kind == "ready":
                    self.state_text = "ГОТОВА"
                    self.header_status.configure(text="● ОЖИДАНИЕ")
                    self.stage_label.configure(text="ГОТОВА")
                elif kind == "state":
                    if payload == "speaking":
                        self.state_text = "ГОВОРЮ..."
                        self.header_status.configure(text="● ГОВОРЮ...")
                        self.stage_label.configure(text="ГОВОРЮ...")
                    elif payload == "active":
                        self.state_text = "СЛУШАЮ..."
                        self.header_status.configure(text="● СЛУШАЮ...")
                        self.stage_label.configure(text="СЛУШАЮ...")
                    elif payload == "paused":
                        self.state_text = "ПАУЗА"
                        self.header_status.configure(text="● ПАУЗА")
                        self.stage_label.configure(text="ПАУЗА")
                    else:
                        self.state_text = "ГОТОВА"
                        self.header_status.configure(text="● ОЖИДАНИЕ")
                        self.stage_label.configure(text="ГОТОВА")
        except queue.Empty:
            pass
        self.after(50, self.process_ui_queue)

    def toggle_pause(self):
        if paused.is_set():
            paused.clear()
            self.pill_power.configure(text="● Выключена", text_color="#f87171")
            self.mic_left.configure(text="●  Микрофон активен — скажите «Астро» или F9")
            ui_q.put(("state", "idle"))
        else:
            paused.set()
            self.pill_power.configure(text="● Включена", text_color="#34d399")
            self.mic_left.configure(text="●  Микрофон выключен — нажмите кнопку или F9")
            ui_q.put(("state", "paused"))
            say("Встала на паузу." if CURRENT_VOICE_MODE == "female" else "Пауза, бл+ять.")

    def toggle_vision(self):
        global VISION_ENABLED
        VISION_ENABLED = not VISION_ENABLED
        if VISION_ENABLED:
            self.pill_vision.configure(text="● Зрение: ВКЛ", text_color="#34d399")
            if hasattr(self, "vision_switch"):
                self.vision_switch.select()
            self._add_system_line("Режим зрения включён.")
        else:
            self.pill_vision.configure(text="● Зрение: ВЫКЛ", text_color="#f87171")
            if hasattr(self, "vision_switch"):
                self.vision_switch.deselect()
            self._add_system_line("Режим зрения выключен.")

    def on_toggle_vision(self):
        global VISION_ENABLED
        VISION_ENABLED = bool(self.vision_switch.get())
        if VISION_ENABLED:
            self.pill_vision.configure(text="● Зрение: ВКЛ", text_color="#34d399")
        else:
            self.pill_vision.configure(text="● Зрение: ВЫКЛ", text_color="#f87171")

    def on_listen_now(self):
        if paused.is_set():
            paused.clear()
            self.pill_power.configure(text="● Выключена", text_color="#f87171")
        extend_direct_listen()
        ui_q.put(("state", "active"))
        threading.Thread(target=lambda: say(pick_phrase("wake")), daemon=True).start()

    def set_voice(self, mode_key):
        global CURRENT_VOICE_MODE, TTS_SPEAKER
        CURRENT_VOICE_MODE = mode_key
        TTS_SPEAKER = VOICE_MODES[mode_key]["speaker"]
        self.btn_female.configure(fg_color="#4f46e5" if mode_key == "female" else "#1f1f30")
        self.btn_male.configure(fg_color="#4f46e5" if mode_key == "male" else "#1f1f30")
        self.mic_sub.configure(
            text=f"Окно диалога 5 сек. Голос: {VOICE_MODES[mode_key]['label']} ({TTS_SPEAKER}). Зрение: {VISION_MODEL}"
        )
        self._add_system_line(f"Голос переключён: {VOICE_MODES[mode_key]['label']} ({TTS_SPEAKER})")
        threading.Thread(target=lambda: say(pick_phrase("wake")), daemon=True).start()

    def on_toggle_rude(self):
        global RUDENESS
        RUDENESS = bool(self.rude_switch.get())

    def on_send(self, event=None):
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        low = text.lower()
        for w in WAKE_WORDS:
            if w in low:
                idx = low.find(w) + len(w)
                text = text[idx:].strip(" ,.!?")
                break
        if text:
            extend_direct_listen()
            threading.Thread(target=handle_command, args=(text,), daemon=True).start()

    def on_close(self):
        try:
            if keyboard:
                keyboard.unhook_all_hotkeys()
        except Exception:
            pass
        self.destroy()
        os._exit(0)


def show_splash(app, avatar_img):
    splash = tk.Toplevel(app)
    splash.overrideredirect(True)
    splash.attributes("-topmost", True)
    sw, sh = 520, 520
    x = (splash.winfo_screenwidth() - sw) // 2
    y = (splash.winfo_screenheight() - sh) // 2
    splash.geometry(f"{sw}x{sh}+{x}+{y}")
    splash.configure(bg="#0a0a0f")

    photo = None
    if avatar_img is not None:
        try:
            img = make_circular_avatar(avatar_img, 360)
            photo = ImageTk.PhotoImage(img)
            tk.Label(splash, image=photo, bg="#0a0a0f", bd=0).pack(pady=(40, 10))
        except Exception:
            tk.Label(splash, text="🪐", fg="#e5c07b", bg="#0a0a0f", font=("Arial", 110)).pack(pady=(60, 10))
    else:
        tk.Label(splash, text="🪐", fg="#e5c07b", bg="#0a0a0f", font=("Arial", 110)).pack(pady=(60, 10))

    tk.Label(splash, text="ASTRO", fg="#ffffff", bg="#0a0a0f", font=("Segoe UI", 26, "bold")).pack()
    tk.Label(splash, text="by astrofaniy · v6.1 smart mode", fg="#8b8b9e", bg="#0a0a0f", font=("Segoe UI", 11)).pack(pady=4)

    splash._photo = photo
    return splash


def fade_splash(app, splash, alpha=1.0):
    alpha -= 0.06
    if alpha <= 0.02:
        try:
            splash.destroy()
        except Exception:
            pass
        return
    try:
        splash.attributes("-alpha", alpha)
    except Exception:
        pass
    app.after(30, lambda: fade_splash(app, splash, alpha))


def main():
    load_phrases()
    load_memory()

    app = AstroUI()
    app.withdraw()

    avatar_preview = load_first_existing(("avatar.png", "avatar.jpg", "avatar.jpeg"))
    splash = show_splash(app, avatar_preview)

    threading.Thread(target=check_ollama_at_startup, daemon=True).start()
    threading.Thread(target=background_commentator, daemon=True).start()
    threading.Thread(target=direct_listen_watcher, daemon=True).start()
    threading.Thread(target=listen_loop, daemon=True).start()

    def reveal():
        app.deiconify()
        fade_splash(app, splash, 1.0)

    app.after(1600, reveal)
    app.mainloop()


if __name__ == "__main__":
    main()