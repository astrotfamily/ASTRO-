import os
import sys
# Защита для запуска через pythonw.exe (без консоли)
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

try:
    from PIL import Image, ImageDraw, ImageTk
    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

try:
    import ollama
except ImportError:
    ollama = None

try:
    import keyboard
except ImportError:
    keyboard = None

# ================= НАСТРОЙКИ =================
MODEL_SIZE = "base"
BEAM_SIZE = 1
WAKE_WORDS = ("астро", "астра", "astro")
OS = platform.system()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NOTES_FILE = os.path.join(BASE_DIR, "notes.txt")
MEMORY_FILE = os.path.join(BASE_DIR, "memory.json")
SCREENSHOT_FILE = os.path.join(BASE_DIR, "screen_last.png")
TTS_SAMPLE_RATE = 24000

USE_LLM = True
OLLAMA_MODEL = "qwen2.5:3b"
VISION_MODEL = "qwen2.5vl:3b"
OLLAMA_MAX_TOKENS = 120

torch.hub._validate_not_a_forked_repo = lambda *a, **kw: True

VOICE_MODES = {
    "female": {"label": "Женский", "speaker": "kseniya", "seed": 101},
    "male":   {"label": "Мужской", "speaker": "aidar",   "seed": 202},
}
CURRENT_VOICE_MODE = "female"
TTS_SPEAKER = VOICE_MODES[CURRENT_VOICE_MODE]["speaker"]

RUDENESS = True
DEFAULT_CITY = "Москва"

mute = threading.Event()
paused = threading.Event()
direct_listen = threading.Event()
tts_lock = threading.Lock()
tts_cache = {}
pcm_q = queue.Queue()
ui_q = queue.Queue()

whisper = None
vad = webrtcvad.Vad(2)
tts_model = None
models_ready = False
speech_generation = 0
tk_root = None

ACTIVE_TIMERS = []
memory_data = {"facts": [], "history": []}
PHRASES = {}
PHRASES_VERSION = "v2"

TARGET_SR = 16000
FRAME_MS = 30
FRAME_SAMPLES_16K = TARGET_SR * FRAME_MS // 1000
FRAME_BYTES_16K = FRAME_SAMPLES_16K * 2
SILENCE_LIMIT = 350 // FRAME_MS

INITIAL_PROMPT = (
    "Астро, открой ютуб, гугл, вконтакте, гитхаб, блокнот, калькулятор, "
    "проводник, терминал, браузер, хром, эдж, телеграм, новая вкладка, "
    "найди, загугли, сверни, закрой окно, скриншот, громче, тише, выругайся, "
    "включи мат, выключи мат, выключи компьютер, какая погода, включи музыку, "
    "включи песню, который час, запиши, прочитай заметки, что такое, объясни, кто такой, "
    "таймер, будильник, напомни, переведи, новости, громкость, пауза, следующий трек, "
    "запомни, что ты помнишь, забудь всё, что на экране, посмотри на экран, стоп, замолчи, "
    "яркость, что в буфере, открой стим, открой дискорд."
)

PROFANITY_RE = re.compile(
    r"(хуй|хуя|хули|хуйн|нахуй|нахуя|похуй|пизд|бля|бл[яа]ть|еб[ао]|ёб|сук|заеб|уеб|выеб|отъеб|разъеб|ебало|пиздец|пиздеж)",
    re.IGNORECASE
)

# ================= 500 ФРАЗ НА КАЖДЫЙ ПОЛ =================
PHRASE_BASES = {
    "female": {
        "wake": ["Слушаю, бл+ять", "Ну чё там, сук+а", "Я на связи, нах+уй", "Чё тебе, бл+ять", "Слушаю, ху+ли надо", "Говори давай, сук+а", "Нах+уй звала", "Да, бл+ять, внимательно", "Чё там, пизд+а", "Я здесь, ху+ли"],
        "done": ["Готово, бл+ять", "Сделала, нах+уй", "Выполнено, сук+а", "Готово, ху+ли ещё", "Разъеб+ала задачу", "Сделано, в пизд+у", "Заеб+ись, готово", "Оху+енно сделано", "Готово, бл+ять, отвали", "Выполнила, нах+уй"],
        "fallback": ["Чё ты несёшь, бл+ять", "Не поняла, нах+уй", "Чё за ху+йня, повтори", "Я не догнала, сук+а", "Скажи нормально, бл+ять", "Это чё за пизд+ёж", "Ни ху+я не поняла", "Уточни, нах+уй", "Ху+ёво расслышала", "Давай по-человечески, бл+ять"],
        "defend": ["Отъеб+ись от меня, сук+а", "Иди нах+уй", "Сам ху+йня, бл+ять", "Завали еб+ало", "Не пизд+и на меня", "Следи за базаром, сук+а", "Я тебе не ху+йня", "Ещё раз пизд+анёшь — пожалеешь", "Нах+уй пошёл, бл+ять", "Заткнись, сук+а"],
        "sass": ["Чё ещё, бл+ять", "Ху+ли тебе надо", "Оху+енно, бл+ять", "Пизд+ец ты умный", "Не пизд+и, сук+а", "Иди нах+уй со своими вопросами", "Ху+йня какая-то", "Да поху+й", "В пизд+у, бл+ять", "Заеб+ала уже, сук+а"],
    },
    "male": {
        "wake": ["Слушаю, бл+ять", "Ну чё там, сук+а", "Я на связи, нах+уй", "Чё тебе, бл+ять", "Слушаю, ху+ли надо", "Говори давай, сук+а", "Нах+уй звал", "Да, бл+ять, внимательно", "Чё там, пизд+а", "Я здесь, ху+ли"],
        "done": ["Готово, бл+ять", "Сделал, нах+уй", "Выполнено, сук+а", "Готово, ху+ли ещё", "Разъеб+ал задачу", "Сделано, в пизд+у", "Заеб+ись, готово", "Оху+енно сделано", "Готово, бл+ять, отвали", "Выполнил, нах+уй"],
        "fallback": ["Чё ты несёшь, бл+ять", "Не понял, нах+уй", "Чё за ху+йня, повтори", "Я не догнал, сук+а", "Скажи нормально, бл+ять", "Это чё за пизд+ёж", "Ни ху+я не понял", "Уточни, нах+уй", "Ху+ёво расслышал", "Давай по-человечески, бл+ять"],
        "defend": ["Отъеб+ись от меня, сук+а", "Иди нах+уй", "Сам ху+йня, бл+ять", "Завали еб+ало", "Не пизд+и на меня", "Следи за базаром, сук+а", "Я тебе не ху+йня", "Ещё раз пизд+анёшь — пожалеешь", "Нах+уй пошёл, бл+ять", "Заткнись, сук+а"],
        "sass": ["Чё ещё, бл+ять", "Ху+ли тебе надо", "Оху+енно, бл+ять", "Пизд+ец ты умный", "Не пизд+и, сук+а", "Иди нах+уй со своими вопросами", "Ху+йня какая-то", "Да поху+й", "В пизд+у, бл+ять", "Заеб+ал уже, сук+а"],
    },
}

PHRASE_TAILS = [
    "и не спорь, сук+а", "без пизд+ежа, бл+ять", "я сказала, нах+уй",
    "в рот меня чих-пых, еб+ать", "ху+ли непонятного", "ёб твою мать, давай дальше",
    "не выёб+ывайся, бл+ять", "по-быстрому, нах+уй", "без ху+йни, сук+а", "заеб+ал уже, слушай сюда",
]
PHRASE_TAILS_MALE = [
    "и не спорь, сук+а", "без пизд+ежа, бл+ять", "я сказал, нах+уй",
    "в рот меня чих-пых, еб+ать", "ху+ли непонятного", "ёб твою мать, давай дальше",
    "не выёб+ывайся, бл+ять", "по-быстрому, нах+уй", "без ху+йни, сук+а", "заеб+ал уже, слушай сюда",
]
CATEGORY_TAGS = ("wake", "done", "fallback", "defend", "sass")


def generate_500_phrases(mode_key):
    bases_map = PHRASE_BASES[mode_key]
    tails = PHRASE_TAILS_MALE if mode_key == "male" else PHRASE_TAILS
    lines = []
    for cat in CATEGORY_TAGS:
        idx = 0
        for b in bases_map[cat]:
            for t in tails:
                idx += 1
                if idx % 4 == 0:
                    phrase = f"{b}. {t}, нах+уй"
                elif idx % 4 == 1:
                    phrase = f"{b}, {t}"
                elif idx % 4 == 2:
                    phrase = f"{t.capitalize()} — {b.lower()}, бл+ять"
                else:
                    phrase = f"{b}! {t}"
                lines.append(f"{cat}|{phrase}")
    path = os.path.join(BASE_DIR, f"phrases_{PHRASES_VERSION}_{mode_key}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return lines


def load_phrases():
    for mode_key in VOICE_MODES:
        path = os.path.join(BASE_DIR, f"phrases_{PHRASES_VERSION}_{mode_key}.txt")
        if not os.path.exists(path):
            raw_lines = generate_500_phrases(mode_key)
        else:
            with open(path, "r", encoding="utf-8") as f:
                raw_lines = [l.strip() for l in f if l.strip()]
            if len(raw_lines) < 500:
                raw_lines = generate_500_phrases(mode_key)
        grouped = {cat: [] for cat in CATEGORY_TAGS}
        for line in raw_lines:
            if "|" in line:
                cat, phrase = line.split("|", 1)
                if cat in grouped and phrase.strip():
                    grouped[cat].append(phrase.strip())
        PHRASES[mode_key] = grouped


def pick_phrase(category, mode_key=None):
    mode_key = mode_key or CURRENT_VOICE_MODE
    pool = PHRASES.get(mode_key, {}).get(category, [])
    if not RUDENESS:
        clean = [p for p in pool if not PROFANITY_RE.search(p)]
        if clean:
            return random.choice(clean)
        defaults = {
            "wake": "Слушаю.",
            "done": "Готово.",
            "fallback": "Я не поняла команду.",
            "defend": "Не хами, пожалуйста.",
            "sass": "Ну ты даёшь.",
        }
        return defaults.get(category, "Слушаю.")
    if not pool:
        return "Слушаю, бл+ять."
    return random.choice(pool)


def gender_word(female_form, male_form):
    return female_form if CURRENT_VOICE_MODE == "female" else male_form


def load_memory():
    global memory_data
    try:
        if os.path.exists(MEMORY_FILE):
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                memory_data["facts"] = list(data.get("facts", []))[-50:]
                memory_data["history"] = list(data.get("history", []))[-12:]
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


def remember_fact(fact):
    fact = fact.strip(" ,.!?:-")
    if not fact:
        return False
    if fact not in memory_data["facts"]:
        memory_data["facts"].append(fact)
        memory_data["facts"] = memory_data["facts"][-50:]
        save_memory()
    return True


def add_history(role, content):
    content = content.strip()
    if not content:
        return
    memory_data["history"].append({"role": role, "content": content})
    memory_data["history"] = memory_data["history"][-12:]
    save_memory()


def forget_memory():
    memory_data["facts"] = []
    memory_data["history"] = []
    save_memory()


def build_memory_prompt():
    facts = memory_data.get("facts", [])
    if not facts:
        return ""
    return f"\nЧто ты знаешь о пользователе: {'; '.join(facts[-20:])}. Учитывай это в ответах."


# ================= ЗВУК / TTS =================
def log_ui(kind, text):
    ui_q.put((kind, text))


def play_wake_beep():
    def _beep():
        try:
            if OS == "Windows":
                import winsound
                winsound.Beep(1046, 70)
                time.sleep(0.03)
                winsound.Beep(1318, 60)
            else:
                print("\a", end="", flush=True)
        except Exception:
            pass
    threading.Thread(target=_beep, daemon=True).start()


def stop_speaking():
    global speech_generation
    speech_generation += 1
    try:
        sd.stop()
    except Exception:
        pass
    mute.clear()
    ui_q.put(("state", "idle"))
    log_ui("system", "Речь остановлена.")


def _play_tts_text(tts_text, gen):
    if speech_generation != gen:
        return False
    key = (TTS_SPEAKER, tts_text)
    audio = tts_cache.get(key)
    if audio is None:
        try:
            audio = tts_model.apply_tts(
                text=tts_text, speaker=TTS_SPEAKER,
                sample_rate=TTS_SAMPLE_RATE, put_accent=True, put_yo=True
            )
        except TypeError:
            audio = tts_model.apply_tts(
                text=tts_text, speaker=TTS_SPEAKER,
                sample_rate=TTS_SAMPLE_RATE
            )
        if len(tts_cache) < 300:
            tts_cache[key] = audio
    audio_np = audio.numpy()
    duration = len(audio_np) / TTS_SAMPLE_RATE
    sd.play(audio_np, TTS_SAMPLE_RATE)
    elapsed = 0.0
    while elapsed < duration:
        if speech_generation != gen:
            try:
                sd.stop()
            except Exception:
                pass
            return False
        time.sleep(0.02)
        elapsed += 0.02
    return True


def say(text):
    global speech_generation
    clean_ui = re.sub(r"[*#_`~\[\]]", "", text).replace("+", "").strip()
    if not clean_ui:
        return
    tts_text = re.sub(r"[*#_`~\[\]]", "", text).strip()
    speech_generation += 1
    my_gen = speech_generation
    with tts_lock:
        ui_q.put(("state", "speaking"))
        mute.set()
        try:
            log_ui("assistant", clean_ui)
            if tts_model is not None:
                _play_tts_text(tts_text, my_gen)
        finally:
            if speech_generation == my_gen:
                time.sleep(0.1)
                mute.clear()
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
                clean_ui = re.sub(r"[*#_`~\[\]]", "", sent).replace("+", "").strip()
                if not clean_ui:
                    continue
                collected.append(clean_ui)
                tts_text = re.sub(r"[*#_`~\[\]]", "", sent).strip()
                _play_tts_text(tts_text, my_gen)
        finally:
            if speech_generation == my_gen:
                time.sleep(0.1)
                mute.clear()
                ui_q.put(("state", "active" if direct_listen.is_set() else "idle"))
    if collected:
        full = " ".join(collected)
        log_ui("assistant", full)
        return full
    return ""


def tts_num(val):
    return str(val).strip().replace("-", "минус ").replace("+", "плюс ")


# ================= ИНТЕРНЕТ / ИИ / ЗРЕНИЕ =================
def http_get_text(url, timeout=6):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def search_wikipedia(query):
    try:
        url = (
            "https://ru.wikipedia.org/w/api.php?action=query&list=search"
            f"&srsearch={urllib.parse.quote(query)}&format=json&utf8=1&srlimit=1"
        )
        data = json.loads(http_get_text(url, 5))
        results = data.get("query", {}).get("search", [])
        if not results:
            return ""
        title = results[0]["title"]
        snippet = re.sub(r"<[^>]+>", "", results[0].get("snippet", ""))
        url2 = (
            "https://ru.wikipedia.org/w/api.php?action=query&prop=extracts"
            f"&exintro=1&explaintext=1&titles={urllib.parse.quote(title)}&format=json&utf8=1"
        )
        data2 = json.loads(http_get_text(url2, 5))
        for _, page in data2.get("query", {}).get("pages", {}).items():
            extract = page.get("extract", "").strip()
            if extract:
                return f"{title}: {extract[:600]}"
        return f"{title}: {snippet}"
    except Exception:
        return ""


def search_duckduckgo(query):
    try:
        html = http_get_text("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query), 6)
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, flags=re.S)
        clean = []
        for s in snippets[:3]:
            s = re.sub(r"<[^>]+>", "", s)
            s = urllib.parse.unquote(s).strip()
            if s:
                clean.append(s)
        return " ".join(clean)
    except Exception:
        return ""


def fetch_internet_context(query):
    wiki = search_wikipedia(query)
    if len(wiki) > 80:
        return wiki
    ddg = search_duckduckgo(query)
    return ddg[:600] if ddg else ""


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
        return
    if RUDENESS:
        tone = (
            "Ты — матерщинница и хамка. Используй русский мат (блядь, сука, нахуй, пиздец, хуйня, ебать, заебал) почти в каждом предложении. Отвечай дерзко, грубо."
            if CURRENT_VOICE_MODE == "female" else
            "Ты — матерщинник и хам. Используй русский мат (блядь, сука, нахуй, пиздец, хуйня, ебать, заебал) почти в каждом предложении. Отвечай дерзко, грубо."
        )
    else:
        tone = "Общайся вежливо и культурно, строго без мата."

    context_block = ""
    if extra_context:
        context_block = f"\nСвежая информация из интернета для ответа: {extra_context}\nИспользуй её, чтобы ответить точно."

    messages = [{
        "role": "system",
        "content": (
            "Ты — голосовой ассистент по имени Астро. Отвечай кратко, 1-2 предложениями, простыми словами, без списков и маркдауна, потому что ответ озвучивается голосом. "
            + tone + build_memory_prompt() + context_block
        ),
    }]
    for h in memory_data.get("history", [])[-10:]:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": text})

    try:
        stream = ollama.chat(
            model=OLLAMA_MODEL, messages=messages, stream=True,
            options={"num_predict": OLLAMA_MAX_TOKENS, "temperature": 0.8},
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
        log_ui("error", f"Ollama: {e}")


def describe_screen():
    if not ollama:
        say("Ollama не установлена, зрение недоступно.")
        return
    try:
        shot = pyautogui.screenshot()
        if PIL_AVAILABLE and shot.width > 1280:
            h = int(shot.height * 1280 / shot.width)
            shot = shot.resize((1280, h), Image.LANCZOS)
        shot.save(SCREENSHOT_FILE)
    except Exception as e:
        log_ui("error", f"Скриншот: {e}")
        say("Не смогла сделать скриншот.")
        return

    say("Смотрю на экран, бл+ять." if RUDENESS else "Смотрю на экран.")
    try:
        resp = ollama.chat(
            model=VISION_MODEL,
            messages=[{
                "role": "user",
                "content": "Кратко опиши, что сейчас видно на экране пользователя. 1-2 предложения, простыми словами. Если открыто приложение — назови его. Не перечисляй всё подряд.",
                "images": [SCREENSHOT_FILE],
            }],
            options={"num_predict": 140, "temperature": 0.5},
        )
        answer = resp["message"]["content"].strip()
        add_history("user", "что на экране")
        add_history("assistant", answer)
        say(answer)
    except Exception as e:
        err = str(e)
        log_ui("error", f"Vision: {err}")
        if "not found" in err.lower() or "pull" in err.lower():
            say(f"Модель зрения не найдена. Скажи в терминале: ollama pull {VISION_MODEL}")
        else:
            say("Не получилось разобрать, что на экране, нах+уй.")


LANG_MAP = {
    "английский": "en", "англ": "en",
    "русский": "ru", "рус": "ru",
    "немецкий": "de", "французский": "fr",
    "испанский": "es", "итальянский": "it",
    "китайский": "zh-CN", "японский": "ja",
    "турецкий": "tr", "украинский": "uk",
}


def get_weather(text, mode="now"):
    city = DEFAULT_CITY
    for sep in (" в ", " во "):
        if sep in text:
            city = text.split(sep, 1)[1].strip(" ,.!?")
            city = city.replace("на завтра", "").replace("на неделю", "").strip(" ,.!?")
            break
    url = f"https://wttr.in/{urllib.parse.quote(city)}?format=j1&lang=ru"
    try:
        data = json.loads(http_get_text(url, 7))
        if mode == "now":
            cc = data["current_condition"][0]
            temp = int(cc["temp_C"])
            feels = int(cc["FeelsLikeC"])
            desc_list = cc.get("lang_ru")
            desc = desc_list[0].get("value", "") if desc_list else cc["weatherDesc"][0].get("value", "")
            say(f"Сейчас в {city} {desc}, {tts_num(temp)} градусов, ощущается как {tts_num(feels)}, бл+ять.")
        elif mode == "tomorrow":
            days = data.get("weather", [])
            if len(days) < 2:
                return say("Не смогла получить прогноз на завтра.")
            d = days[1]
            tmax = d.get("maxtempC", "?")
            tmin = d.get("mintempC", "?")
            desc = d.get("hourly", [{}])[4].get("lang_ru", [{}])[0].get("value", "")
            say(f"Завтра в {city} {desc}, от {tmin} до {tmax} градусов.")
        else:
            days = data.get("weather", [])[:3]
            parts = []
            names = ["сегодня", "завтра", "послезавтра"]
            for i, d in enumerate(days):
                parts.append(f"{names[i]} от {d.get('mintempC')} до {d.get('maxtempC')}")
            say(f"Прогноз в {city}: " + ", ".join(parts) + ".")
    except Exception as e:
        log_ui("error", f"Ошибка погоды: {e}")
        say("Не удалось узнать погоду, нах+уй. Проверь интернет.")


def handle_news():
    try:
        xml = http_get_text("https://lenta.ru/rss/news", 7)
        titles = re.findall(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", xml, flags=re.S)
        titles = [t.strip() for t in titles[1:] if t.strip()]
        if not titles:
            return say("Новости недоступны, бл+ять.")
        say("Главные новости. " + ". ".join(titles[:4]) + ".")
    except Exception as e:
        log_ui("error", f"Ошибка новостей: {e}")
        say("Не получилось загрузить новости.")


def handle_calculator(text):
    expr = text.lower()
    expr = expr.replace("сколько будет", "").replace("посчитай", "").replace("вычисли", "")
    expr = expr.replace("умножить на", "*").replace("умножить", "*")
    expr = expr.replace("разделить на", "/").replace("делить на", "/").replace("разделить", "/")
    expr = expr.replace("плюс", "+").replace("минус", "-")
    expr = expr.replace("в квадрате", "**2").replace("в кубе", "**3")
    expr = expr.replace(",", ".")
    expr = re.sub(r"[^0-9+\-*/().\s]", "", expr).strip()
    if not expr:
        return say("Не поняла выражение, бл+ять.")
    try:
        if not re.fullmatch(r"[0-9+\-*/().\s]+", expr):
            return say("Не могу посчитать такую ху+йню.")
        result = eval(expr, {"__builtins__": None}, {})
        if isinstance(result, float) and result.is_integer():
            result = int(result)
        else:
            result = round(result, 4)
        say(f"Будет {result}.")
    except Exception:
        say("Не получилось посчитать, сук+а.")


def handle_translate(text):
    target = "en"
    for name, code in LANG_MAP.items():
        if f"на {name}" in text or f"по-{name}" in text:
            target = code
            break
    m = re.search(r"(?:переведи|перевести)(?:\s+на\s+\w+)?[:\s]+(.+)", text)
    if m:
        phrase = m.group(1)
    else:
        phrase = re.sub(r"переведи", "", text).strip(" :,-")
    if not phrase:
        return say("Что перевести-то, бл+ять?")
    try:
        url = (
            "https://translate.googleapis.com/translate_a/single?client=gtx"
            f"&sl=auto&tl={target}&dt=t&q={urllib.parse.quote(phrase)}"
        )
        data = json.loads(http_get_text(url, 6))
        translated = "".join(part[0] for part in data[0] if part and part[0]).strip()
        say(f"Перевод: {translated}")
    except Exception:
        say("Не получилось перевести, ху+йня какая-то.")


# ================= ПРОГРАММЫ, МЕНЮ ПУСК, СИСТЕМА =================
BROWSERS = [
    ("Chrome", ["chrome.exe"]),
    ("Edge", ["msedge.exe"]),
    ("Яндекс Браузер", ["browser.exe"]),
    ("Firefox", ["firefox.exe"]),
    ("Brave", ["brave.exe"]),
    ("Opera", ["opera.exe"]),
]


def find_exe_path(candidates):
    for name in candidates:
        p = shutil.which(name)
        if p:
            return p
    if OS != "Windows":
        return None
    try:
        import winreg
        for name in candidates:
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    sub = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}"
                    with winreg.OpenKey(root, sub) as key:
                        val, _ = winreg.QueryValueEx(key, "")
                        if val and os.path.exists(val.strip('"')):
                            return val.strip('"')
                except OSError:
                    pass
    except Exception:
        pass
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
        os.path.join(pf86, "Yandex", "YandexBrowser", "Application", "browser.exe"),
        os.path.join(pf, "Mozilla Firefox", "firefox.exe"),
        os.path.join(pf86, "Mozilla Firefox", "firefox.exe"),
        os.path.join(pf, "BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
        os.path.join(local, "Programs", "Opera", "opera.exe"),
        os.path.join(local, "Telegram Desktop", "Telegram.exe"),
        os.path.join(pf, "Telegram Desktop", "Telegram.exe"),
        os.path.join(local, "Programs", "Telegram Desktop", "Telegram.exe"),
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


def detect_browser(preferred=None):
    if preferred:
        for label, exes in BROWSERS:
            if preferred in label.lower():
                path = find_exe_path(exes)
                if path:
                    return label, path
        fallback = detect_browser(None)
        if fallback:
            label, path = fallback
            return f"{preferred.capitalize()} не найден, вместо него {label}", path
        return None, None
    for label, exes in BROWSERS:
        path = find_exe_path(exes)
        if path:
            return label, path
    return None, None


def open_url(url, label):
    webbrowser.open(url)
    say(f"Открываю {label}. {pick_phrase('done')}")


def open_app_smart(text):
    t = text.lower()
    raw_name = t.replace("открой", "", 1).strip(" ,.!?")
    special_keys = ("браузер", "проводник", "терминал", "блокнот", "калькулятор", "телеграм")

    if raw_name and not any(k in t for k in special_keys):
        sc = find_start_menu_shortcut(raw_name)
        if sc:
            os.startfile(sc)
            say(f"{gender_word('Нашла', 'Нашёл')} {raw_name} в меню Пуск. Запускаю. {pick_phrase('done')}")
            return True

    if "браузер" in t or any(b in t for b in ("хром", "chrome", "эдж", "edge", "яндекс", "firefox", "фаер", "опера", "brave")):
        preferred = None
        for key in ("хром", "chrome", "эдж", "edge", "яндекс", "firefox", "фаер", "опера", "brave"):
            if key in t:
                preferred = key
                break
        label, path = detect_browser(preferred)
        if path:
            subprocess.Popen([path])
            say(f"{gender_word('Нашла', 'Нашёл')} {label}. {pick_phrase('done')}")
        else:
            webbrowser.open("https://www.google.com")
            say("Браузер не найден, открываю системный.")
        return True
    if "проводник" in t:
        subprocess.Popen(["explorer.exe"]) if OS == "Windows" else subprocess.Popen(["open", "."])
        say(f"Проводник открыт. {pick_phrase('done')}")
        return True
    if "терминал" in t or "командная строка" in t:
        if OS == "Windows":
            wt = shutil.which("wt.exe")
            subprocess.Popen([wt] if wt else ["cmd.exe"])
        else:
            subprocess.Popen(["x-terminal-emulator"])
        say(f"Терминал открыт. {pick_phrase('done')}")
        return True
    if "блокнот" in t or "notepad" in t:
        subprocess.Popen(["notepad.exe"] if OS == "Windows" else ["gedit"])
        say(f"Блокнот открыт. {pick_phrase('done')}")
        return True
    if "калькулятор" in t:
        try:
            os.startfile("calc") if OS == "Windows" else subprocess.Popen(["gnome-calculator"])
        except Exception:
            pass
        say(f"Калькулятор открыт. {pick_phrase('done')}")
        return True
    if "телеграм" in t or "telegram" in t:
        path = find_exe_path(["Telegram.exe", "telegram-desktop", "telegram"])
        if path:
            subprocess.Popen([path])
            say(f"{gender_word('Нашла', 'Нашёл')} Телеграм, запускаю. {pick_phrase('done')}")
        else:
            webbrowser.open("https://web.telegram.org")
            say("Телеграм не установлен, открываю веб-версию.")
        return True
    return False


def media_key(key):
    pyautogui.press(key)


def set_volume_percent(percent):
    percent = max(0, min(100, percent))
    old_pause = pyautogui.PAUSE
    pyautogui.PAUSE = 0.003
    try:
        if OS == "Windows":
            pyautogui.press("volumedown", presses=52)
            presses = percent // 2
            if presses > 0:
                pyautogui.press("volumeup", presses=presses)
        elif OS == "Linux":
            subprocess.run(["amixer", "-q", "sset", "Master", f"{percent}%"])
        else:
            subprocess.run(["osascript", "-e", f"set volume output volume {percent}"])
    finally:
        pyautogui.PAUSE = old_pause
    say(f"Громкость {percent} процентов, бл+ять.")


def set_brightness_percent(percent):
    percent = max(0, min(100, percent))
    if OS == "Windows":
        try:
            subprocess.run(
                f'powershell -NoProfile -Command "(Get-CimInstance -Namespace root/WMI '
                f'-ClassName WmiMonitorBrightnessMethods).WmiSetBrightness(1,{percent})"',
                shell=True, timeout=5
            )
            say(f"Яркость {percent} процентов.")
        except Exception as e:
            log_ui("error", f"Яркость: {e}")
            say("Не смогла изменить яркость на этом экране.")
    else:
        say("Регулировка яркости пока только для Windows.")


def lock_pc():
    if OS == "Windows":
        import ctypes
        ctypes.windll.user32.LockWorkStation()
    elif OS == "Darwin":
        subprocess.Popen(["pmset", "displaysleepnow"])
    else:
        subprocess.Popen(["loginctl", "lock-session"])
    say("Блокирую компьютер, сук+а.")


def screen_off():
    if OS == "Windows":
        import ctypes
        ctypes.windll.user32.SendMessageW(0xFFFF, 0x0112, 0xF170, 2)
    elif OS == "Linux":
        subprocess.Popen(["xset", "dpms", "force", "off"])
    else:
        subprocess.Popen(["pmset", "displaysleepnow"])
    say("Выключаю экран, нах+уй.")


def sleep_pc():
    if OS == "Windows":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
    elif OS == "Darwin":
        subprocess.Popen(["pmset", "sleepnow"])
    else:
        subprocess.Popen(["systemctl", "suspend"])
    say("В спящий режим, бл+ять.")


def reboot_pc():
    if OS == "Windows":
        os.system("shutdown /r /t 10")
    else:
        os.system("shutdown -r +1")
    say("Перезагрузка через десять секунд, сук+а.")


def open_special_folder(which):
    home = os.path.expanduser("~")
    mapping = {
        "загрузки": [os.path.join(home, "Downloads"), os.path.join(home, "Загрузки")],
        "документы": [os.path.join(home, "Documents"), os.path.join(home, "Документы")],
        "рабочий стол": [os.path.join(home, "Desktop"), os.path.join(home, "Рабочий стол")],
        "картинки": [os.path.join(home, "Pictures"), os.path.join(home, "Изображения")],
        "музыку": [os.path.join(home, "Music"), os.path.join(home, "Музыка")],
        "видео": [os.path.join(home, "Videos"), os.path.join(home, "Видео")],
    }
    target = None
    for k, paths in mapping.items():
        if k in which:
            target = next((p for p in paths if os.path.exists(p)), None)
            if target:
                break
    if not target:
        return say("Не нашла такую папку, бл+ять.")
    if OS == "Windows":
        os.startfile(target)
    elif OS == "Darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])
    say(f"Открываю папку {which}.")


def set_clipboard_text(text):
    if OS == "Windows":
        import ctypes
        CF_UNICODETEXT = 13
        GMEM_MOVEABLE = 0x0002
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.OpenClipboard(0)
        try:
            user32.EmptyClipboard()
            data = (text + "\0").encode("utf-16-le")
            h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            ptr = kernel32.GlobalLock(h_mem)
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(h_mem)
            user32.SetClipboardData(CF_UNICODETEXT, h_mem)
        finally:
            user32.CloseClipboard()
    elif OS == "Darwin":
        subprocess.run("pbcopy", input=text.encode("utf-8"))
    else:
        for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, input=text.encode("utf-8"))
                break


def type_text(text):
    set_clipboard_text(text)
    time.sleep(0.1)
    pyautogui.hotkey("ctrl", "v")
    say("Напечатала, нах+уй." if CURRENT_VOICE_MODE == "female" else "Напечатал, нах+уй.")


def play_music(text):
    q = text.replace("включи музыку", "").replace("включи песню", "").strip(" ,.!?")
    if q.startswith("на "):
        q = q[3:].strip()
    if q:
        webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}")
        say(f"Ищу {q} на ютубе, сук+а.")
    else:
        webbrowser.open("https://music.youtube.com/")
        say("Открываю Ютуб Музыку, нах+уй.")


def say_time():
    now = datetime.now()
    say(f"Сейчас {now.hour} часов {now.minute} минут.")


def save_note(text):
    note = text.replace("запиши", "", 1).replace("заметку", "", 1).strip(" ,.!?:")
    if not note:
        return say("Ты не сказал, что записать, бл+ять.")
    with open(NOTES_FILE, "a", encoding="utf-8") as f:
        f.write(note + "\n")
    say(f"{gender_word('Записала', 'Записал')}: {note}.")


def read_notes():
    if not os.path.exists(NOTES_FILE):
        return say("Заметок пока нет, ху+ли.")
    with open(NOTES_FILE, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    if not lines:
        return say("Заметок нет.")
    say("Последние заметки: " + ". ".join(lines[-5:]))


def parse_duration(text):
    m = re.search(r"(\d+)\s*(секунд|сек|минут|мин|час|ч)", text)
    if m:
        val = int(m.group(1))
        unit = m.group(2)
        if unit.startswith("сек"):
            return val
        if unit.startswith("мин"):
            return val * 60
        if unit.startswith("час") or unit == "ч":
            return val * 3600
    if "полчаса" in text:
        return 1800
    if "полминуты" in text:
        return 30
    return None


def _timer_finish(label):
    try:
        for _ in range(3):
            if OS == "Windows":
                import winsound
                winsound.Beep(880, 250)
                time.sleep(0.15)
    except Exception:
        pass
    say(f"Сработал таймер: {label}!" if label else "Таймер сработал, бл+ять!")


def start_timer(seconds, label=""):
    t = threading.Timer(seconds, _timer_finish, args=(label,))
    t.daemon = True
    t.start()
    ACTIVE_TIMERS.append(t)
    mins = seconds // 60
    secs = seconds % 60
    parts = []
    if mins:
        parts.append(f"{mins} минут")
    if secs:
        parts.append(f"{secs} секунд")
    msg = f"Таймер на {' '.join(parts)} запущен."
    if label:
        msg += f" Напоминание: {label}."
    say(msg)


def handle_alarm(text):
    m = re.search(r"(\d{1,2})[:.\s](\d{2})", text)
    hour = minute = None
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
    else:
        m2 = re.search(r"на\s+(\d{1,2})\s*(час|часа|часов)", text)
        if m2:
            hour, minute = int(m2.group(1)), 0
    if hour is None or minute is None:
        return say("Скажи время нормально, бл+ять: будильник на семь тридцать.")
    now = datetime.now()
    target = now.replace(hour=hour % 24, minute=minute % 60, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    delay = (target - now).total_seconds()
    threading.Timer(delay, _timer_finish, args=("будильник",)).start()
    say(f"Будильник поставлен на {hour}:{minute:02d}.")


# ================= СЛУХ (STT) =================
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


def transcribe(raw_bytes):
    audio = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    segs, _ = whisper.transcribe(
        audio, language="ru", vad_filter=False, beam_size=BEAM_SIZE,
        without_timestamps=True, condition_on_previous_text=False,
        initial_prompt=INITIAL_PROMPT,
    )
    return " ".join(s.text.strip() for s in segs).strip()


def listen():
    dev_info = sd.query_devices(kind="input")
    orig_sr = int(dev_info["default_samplerate"])
    log_ui("system", f"Микрофон: {dev_info['name']} ({orig_sr} Гц)")
    blocksize = int(orig_sr * FRAME_MS / 1000)
    rem = np.empty(0, dtype=np.int16)
    with sd.InputStream(samplerate=orig_sr, channels=1, dtype="int16", blocksize=blocksize, callback=audio_callback):
        buf, speaking, silence = [], False, 0
        while True:
            chunk = pcm_q.get()
            if mute.is_set() or paused.is_set():
                buf.clear(); speaking = False; silence = 0; rem = np.empty(0, dtype=np.int16)
                continue
            chunk_16k = resample_to_16k(chunk, orig_sr)
            if len(rem):
                chunk_16k = np.concatenate([rem, chunk_16k])
            while len(chunk_16k) >= FRAME_SAMPLES_16K:
                frame_arr = chunk_16k[:FRAME_SAMPLES_16K]
                chunk_16k = chunk_16k[FRAME_SAMPLES_16K:]
                frame = frame_arr.tobytes()
                if vad.is_speech(frame, TARGET_SR):
                    speaking = True; silence = 0; buf.append(frame)
                elif speaking:
                    buf.append(frame); silence += 1
                    if silence >= SILENCE_LIMIT:
                        raw = b"".join(buf); buf.clear(); speaking = False; silence = 0
                        if len(raw) > FRAME_BYTES_16K * 5:
                            text = transcribe(raw)
                            if text:
                                yield text
            rem = chunk_16k


def audio_loop():
    while not models_ready:
        time.sleep(0.2)
    try:
        awaiting = False
        for text in listen():
            log_ui("heard", text)
            if paused.is_set():
                continue
            if awaiting or direct_listen.is_set():
                awaiting = False
                direct_listen.clear()
                ui_q.put(("state", "idle"))
                threading.Thread(target=handle, args=(text,), daemon=True).start()
                continue
            low = text.lower()
            matched = next((w for w in WAKE_WORDS if w in low), None)
            if not matched:
                continue
            rest = text[low.find(matched) + len(matched):].strip(" ,.!?")
            if rest:
                threading.Thread(target=handle, args=(rest,), daemon=True).start()
            else:
                play_wake_beep()
                ui_q.put(("state", "active"))
                say(pick_phrase("wake"))
                awaiting = True
    except Exception as e:
        log_ui("error", f"Ошибка цикла слуха: {e}")


# ================= ОБРАБОТКА КОМАНД =================
INSULT_WORDS = (
    "дура", "тупая", "тупица", "заткнись", "завали", "отстань",
    "бесишь", "иди нахуй", "пошла ты", "железка", "тупой бот",
    "молчи", "идиотка", "кринж", "бесполезная", "дурак", "тупой",
    "не тупи", "ты глупая", "ты плохая"
)
STOP_WORDS = ("стоп", "замолчи", "тихо", "хватит", "перестань", "отмена", "заткнись")


def handle(text):
    global RUDENESS
    t = text.lower().strip()
    log_ui("user", text)

    if t in STOP_WORDS or any(t.startswith(sw) for sw in ("стоп", "замолчи", "хватит", "перестань")):
        stop_speaking()
        return

    if any(w in t for w in INSULT_WORDS):
        say(pick_phrase("defend"))
        return

    if any(w in t for w in ("выключись", "заверши работу", "отключись", "закрой приложение")):
        say("Выключаюсь, бл+ять.")
        ui_q.put(("quit", None))
        return

    if "включи мат" in t or ("режим грубости" in t and "выкл" not in t):
        RUDENESS = True
        ui_q.put(("rude", True))
        return say("Включаю режим грубости, сук+а.")
    if "выключи мат" in t or "выключи грубость" in t:
        RUDENESS = False
        ui_q.put(("rude", False))
        return say("Ладно, переключаюсь в вежливый режим.")

    if "выругайся" in t or "матюкнись" in t or "скажи мат" in t:
        return say(pick_phrase("sass"))

    if "запомни" in t:
        fact = re.sub(r"^.*?запомни[,\s]*(?:что\s+)?", "", text, flags=re.I).strip(" ,.!?")
        if fact:
            remember_fact(fact)
            say(f"{gender_word('Запомнила', 'Запомнил')}: {fact}.")
        else:
            say("Что запомнить-то, бл+ять?")
        return

    if "что ты обо мне помнишь" in t or "что ты помнишь" in t or "расскажи что помнишь" in t:
        facts = memory_data.get("facts", [])
        if not facts:
            return say("Я пока ничего о тебе не помню.")
        return say("Я помню: " + "; ".join(facts[-10:]) + ".")

    if "забудь всё" in t or "очисти память" in t or "сотри память" in t:
        forget_memory()
        return say("Память очищена, сук+а.")

    if any(k in t for k in ("что на экране", "посмотри на экран", "посмотри на скрин", "что на скрине",
                            "что открыто", "опиши экран", "разбери экран", "глянь на экран")):
        return describe_screen()

    if "что в буфере" in t or "прочитай буфер" in t:
        try:
            txt = tk_root.clipboard_get() if tk_root else ""
            if txt:
                return say(f"В буфере: {txt[:300]}")
            return say("Буфер пуст, бл+ять.")
        except Exception:
            return say("Буфер пуст, бл+ять.")

    if "яркость" in t:
        m = re.search(r"(\d{1,3})\s*%?", t)
        if m:
            return set_brightness_percent(int(m.group(1)))
        if "максимум" in t:
            return set_brightness_percent(100)
        if "минимум" in t:
            return set_brightness_percent(10)

    if "пауза" in t and ("музык" in t or "трек" in t or "плеер" in t or t == "пауза"):
        media_key("playpause")
        return say("Пауза, бл+ять.")
    if t in ("плей", "плей музыка", "продолжи музыку") or "воспроизведи" in t:
        media_key("playpause")
        return say("Включаю, сук+а.")
    if "следующий трек" in t or "следующая песня" in t or "дальше трек" in t:
        media_key("nexttrack")
        return say("Следующий трек, нах+уй.")
    if "предыдущий трек" in t or "предыдущая песня" in t or "назад трек" in t:
        media_key("prevtrack")
        return say("Предыдущий трек.")
    if "громкость" in t:
        m = re.search(r"(\d{1,3})\s*%?", t)
        if m:
            return set_volume_percent(int(m.group(1)))
        if "максимум" in t or "на всю" in t:
            return set_volume_percent(100)
        if "минимум" in t:
            return set_volume_percent(5)
    if "выключи звук" in t or "мут" in t or "без звука" in t:
        media_key("volumemute")
        return say("Звук выключен, бл+ять.")
    if "заблокируй" in t or "блокировка экрана" in t:
        return lock_pc()
    if "выключи экран" in t or "погаси экран" in t:
        return screen_off()
    if "спящий режим" in t or "усни" in t or "сон компьютер" in t:
        return sleep_pc()
    if "перезагруз" in t:
        return reboot_pc()
    if any(k in t for k in ("открой загрузки", "открой документы", "открой рабочий стол", "открой картинки", "открой музыку", "открой видео")):
        for name in ("загрузки", "документы", "рабочий стол", "картинки", "музыку", "видео"):
            if name in t:
                return open_special_folder(name)
    if t.startswith("напечатай") or t.startswith("напиши текст"):
        payload = re.sub(r"^(напечатай|напиши текст)[:\s]*", "", text, flags=re.I).strip()
        if payload:
            return type_text(payload)
        return say("Что напечатать-то, бл+ять?")
    if "сверни окно" in t:
        pyautogui.hotkey("win", "down") if OS == "Windows" else pyautogui.hotkey("super", "down")
        return say("Свернула окно, сук+а." if CURRENT_VOICE_MODE == "female" else "Свернул окно, сук+а.")
    if "переключи окно" in t or "следующее окно" in t:
        pyautogui.hotkey("alt", "tab")
        return say("Переключила окно.")

    if "отмени таймер" in t or "убери таймер" in t:
        for tm in list(ACTIVE_TIMERS):
            tm.cancel()
        ACTIVE_TIMERS.clear()
        return say("Таймеры отменены, нах+уй.")
    if "будильник" in t:
        return handle_alarm(t)
    if "таймер" in t or "напомни через" in t:
        secs = parse_duration(t)
        if secs is None:
            return say("Не поняла время, бл+ять. Скажи: таймер на десять минут.")
        label = ""
        m = re.search(r"(?:что|чтобы|напомнить|о том что)\s+(.+)", text, flags=re.I)
        if m:
            label = m.group(1).strip(" ,.!?")
        elif "напомни через" in t:
            label = re.sub(r"напомни через.*?(секунд|минут|час)[а-я]*\s*", "", text, flags=re.I).strip()
        return start_timer(secs, label)
    if any(k in t for k in ("сколько будет", "посчитай", "вычисли")) or (any(op in t for op in (" плюс ", " минус ", " умножить ", " разделить ")) and any(ch.isdigit() for ch in t)):
        return handle_calculator(text)
    if "переведи" in t or "перевести" in t or "как по-" in t:
        return handle_translate(text)
    if "новости" in t or "что нового в мире" in t or "что происходит в мире" in t:
        return handle_news()
    if "погода" in t or "погоду" in t:
        if "завтра" in t:
            return get_weather(t, "tomorrow")
        if "недел" in t or "три дня" in t:
            return get_weather(t, "week")
        return get_weather(t, "now")
    if "включи музыку" in t or "включи песню" in t:
        return play_music(t)
    if "который час" in t or "сколько времени" in t:
        return say_time()
    if "запиши" in t:
        return save_note(t)
    if "прочитай заметки" in t or "что в заметках" in t:
        return read_notes()
    if "скажи что-нибудь" in t or "пошути" in t or "скажи фразу" in t:
        return say(pick_phrase("sass"))

    if "ютуб" in t or "youtube" in t:
        return open_url("https://youtube.com", "YouTube")
    if "гугл" in t:
        return open_url("https://google.com", "Google")
    if "вк" in t or "вконтакте" in t:
        return open_url("https://vk.com", "ВКонтакте")
    if "гитхаб" in t or "github" in t:
        return open_url("https://github.com", "GitHub")
    if "новая вкладка" in t:
        pyautogui.hotkey("ctrl", "t")
        return say(pick_phrase("done"))
    if t.startswith("найди ") or "загугли " in t:
        q = t.replace("найди", "").replace("загугли", "").strip()
        webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(q)}")
        return say(f"Ищу: {q}. {pick_phrase('done')}")
    if "открой " in t and open_app_smart(t):
        return
    if "сверни" in t or "покажи рабочий стол" in t:
        pyautogui.hotkey("win", "d") if OS == "Windows" else pyautogui.hotkey("super", "d")
        return say(pick_phrase("done"))
    if "закрой окно" in t:
        pyautogui.hotkey("alt", "f4")
        return say(pick_phrase("done"))
    if "скриншот" in t:
        pyautogui.screenshot(os.path.expanduser("~/screenshot.png"))
        return say("Скриншот сохранён, бл+ять.")
    if "громче" in t:
        pyautogui.press("volumeup", presses=3)
        return say("Сделала громче, сук+а." if CURRENT_VOICE_MODE == "female" else "Сделал громче, сук+а.")
    if "тише" in t:
        pyautogui.press("volumedown", presses=3)
        return say("Сделала тише, сук+а." if CURRENT_VOICE_MODE == "female" else "Сделал тише, сук+а.")
    if "выключи компьютер" in t:
        os.system("shutdown /s /t 15") if OS == "Windows" else os.system("shutdown -h +1")
        return say("Выключаю компьютер через 15 секунд, бл+ять.")

    need_internet = any(k in t for k in ("что такое", "кто такой", "кто такая", "объясни", "расскажи про", "что значит", "найди в интернете"))
    query = t
    for prefix in ("что такое", "кто такой", "кто такая", "объясни", "расскажи про", "что значит", "найди в интернете"):
        if prefix in t:
            query = t.split(prefix, 1)[1].strip(" ,.!?")
            break
    context = ""
    if need_internet and query:
        log_ui("system", f"Ищу в интернете: {query}...")
        context = fetch_internet_context(query)
    add_history("user", text)
    full_reply = say_stream(ask_ollama_stream(text, extra_context=context))
    if full_reply:
        add_history("assistant", full_reply)
    elif context:
        say(context[:350])
    else:
        say(pick_phrase("fallback"))


# ================= ЗАГРУЗКА МОДЕЛЕЙ =================
def load_models():
    global tts_model, whisper, models_ready
    try:
        load_memory()
        load_phrases()
        log_ui("system", "Загружаю голос Silero...")
        tts_model, _ = torch.hub.load(
            'snakers4/silero-models', 'silero_tts',
            language='ru', speaker='v3_1_ru', trust_repo=True,
            skip_validation=True
        )
        cpu_threads = os.cpu_count() or 4
        torch.set_num_threads(cpu_threads)
        log_ui("system", f"Загружаю Whisper ({MODEL_SIZE}, потоков CPU: {cpu_threads})...")
        whisper = WhisperModel(
            MODEL_SIZE, device="cpu", compute_type="int8",
            cpu_threads=cpu_threads, num_workers=1,
        )
        if USE_LLM and ollama:
            try:
                ollama.list()
                ollama.generate(model=OLLAMA_MODEL, prompt="ок", options={"num_predict": 1})
                log_ui("system", f"Ollama на связи, модель: {OLLAMA_MODEL} (прогрета)")
            except Exception as e:
                log_ui("error", f"Ollama не отвечает ({e}). Проверь, что она запущена.")
        models_ready = True
        ui_q.put(("ready", None))
        log_ui("system", f"Всё готово. Голос: {TTS_SPEAKER}. Скажи «Астро» или нажми F9.")
    except Exception as e:
        log_ui("error", f"Ошибка загрузки моделей: {e}")


# ================= GUI =================
ctk.set_appearance_mode("dark")

THEME = {
    "bg": "#131022",
    "sidebar": "#19152E",
    "card": "#211B3A",
    "card_alt": "#2A224A",
    "accent_pink": "#C084FC",
    "accent_cyan": "#38BDF8",
    "accent_grad1": "#A855F7",
    "accent_grad2": "#EC4899",
    "accent_grad3": "#38BDF8",
    "text": "#F5F3FF",
    "text_dim": "#9E96C4",
}


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp_color(c1, c2, t):
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return (int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))


def make_gradient_rounded_image(w, h, radius, c1, c2, c3):
    w = max(10, w)
    h = max(10, h)
    scale = 2
    W, H = w * scale, h * scale
    grad = Image.new("RGB", (W, 1))
    px = grad.load()
    for x in range(W):
        t = x / max(1, W - 1)
        rgb = lerp_color(c1, c2, t * 2) if t < 0.5 else lerp_color(c2, c3, (t - 0.5) * 2)
        px[x, 0] = rgb
    grad = grad.resize((W, H))
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    r = min(radius * scale, W // 2, H // 2)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=255)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    return out.resize((w, h), Image.LANCZOS)


class GradientCard(ctk.CTkFrame):
    def __init__(self, master, width=420, height=104, radius=22,
                 c1=THEME["accent_grad1"], c2=THEME["accent_grad2"],
                 c3=THEME["accent_grad3"], bg=THEME["bg"]):
        super().__init__(master, fg_color=bg, corner_radius=radius, width=width, height=height)
        self._radius = radius
        self._c1, self._c2, self._c3 = c1, c2, c3
        self._bg = bg
        self._photo = None
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=bg)
        self.canvas.pack(fill="both", expand=True)
        self.bg_item = self.canvas.create_image(0, 0, anchor="nw")
        self.title_item = self.canvas.create_text(22, 14, anchor="nw", text="ASTRO VOICE", fill="#FFFFFF", font=("Segoe UI", 10, "bold"))
        self.status_item = self.canvas.create_text(22, 34, anchor="nw", text="Жду «Астро»", fill="#FFFFFF", font=("Segoe UI", 20, "bold"))
        self.sub_item = self.canvas.create_text(22, 72, anchor="nw", text="", fill="#F5F3FF", font=("Segoe UI", 10))
        self.bind("<Configure>", lambda e: self.redraw(e.width, e.height))
        self.after(60, self.redraw)

    def set_texts(self, title=None, status=None, sub=None):
        if title is not None:
            self.canvas.itemconfigure(self.title_item, text=title)
        if status is not None:
            self.canvas.itemconfigure(self.status_item, text=status)
        if sub is not None:
            self.canvas.itemconfigure(self.sub_item, text=sub)

    def redraw(self, w=None, h=None):
        if not PIL_AVAILABLE:
            return
        w = w or self.canvas.winfo_width()
        h = h or self.canvas.winfo_height()
        if w < 10 or h < 10:
            return
        img = make_gradient_rounded_image(w, h, self._radius, self._c1, self._c2, self._c3)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.itemconfigure(self.bg_item, image=self._photo)


class AstroApp(ctk.CTk):
    def __init__(self):
        global tk_root
        super().__init__()
        tk_root = self
        self.title("ASTRO — Голосовой ассистент")
        self.geometry("1160x760")
        self.minsize(980, 640)
        self.configure(fg_color=THEME["bg"])
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=230, fg_color=THEME["sidebar"], corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        ctk.CTkLabel(self.sidebar, text="◈  ASTRO", font=ctk.CTkFont(size=22, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=22, pady=(24, 4))
        ctk.CTkLabel(self.sidebar, text="голосовой ассистент", font=ctk.CTkFont(size=11), text_color=THEME["text_dim"]).pack(anchor="w", padx=24, pady=(0, 20))

        self.btn_listen = ctk.CTkButton(self.sidebar, text="  🎤  Слушать (F9)", anchor="w", height=42, fg_color=THEME["card_alt"], hover_color="#372D61", text_color=THEME["text"], corner_radius=14, command=self.on_listen_now)
        self.btn_listen.pack(fill="x", padx=14, pady=6)
        self.btn_pause = ctk.CTkButton(self.sidebar, text="  ⏸  Пауза микрофона", anchor="w", height=42, fg_color=THEME["sidebar"], hover_color=THEME["card"], text_color=THEME["text_dim"], corner_radius=14, command=self.on_toggle_pause)
        self.btn_pause.pack(fill="x", padx=14, pady=6)
        self.btn_stop = ctk.CTkButton(self.sidebar, text="  ⏹  Стоп речи (Esc)", anchor="w", height=42, fg_color=THEME["sidebar"], hover_color="#4B1D2E", text_color="#FB7185", corner_radius=14, command=stop_speaking)
        self.btn_stop.pack(fill="x", padx=14, pady=6)

        self.switch_rude = ctk.CTkSwitch(self.sidebar, text="  Мат и грубость", onvalue=True, offvalue=False, command=self.on_toggle_rude, progress_color=THEME["accent_pink"], text_color=THEME["text_dim"])
        if RUDENESS:
            self.switch_rude.select()
        self.switch_rude.pack(anchor="w", padx=22, pady=14)

        self.btn_clear = ctk.CTkButton(self.sidebar, text="  🧹  Очистить чат", anchor="w", height=42, fg_color=THEME["sidebar"], hover_color=THEME["card"], text_color=THEME["text_dim"], corner_radius=14, command=self.clear_chat)
        self.btn_clear.pack(fill="x", padx=14, pady=6)
        self.btn_exit = ctk.CTkButton(self.sidebar, text="  ⏻  Выход", anchor="w", height=42, fg_color="transparent", hover_color="#3B1D2E", text_color="#FB7185", corner_radius=14, command=self.on_close)
        self.btn_exit.pack(side="bottom", fill="x", padx=14, pady=20)

        self.main = ctk.CTkFrame(self, fg_color=THEME["bg"], corner_radius=0)
        self.main.grid(row=0, column=1, sticky="nsew", padx=18, pady=16)

        self.header = ctk.CTkFrame(self.main, fg_color=THEME["bg"])
        self.header.pack(fill="x", pady=(0, 12))
        self.title_box = ctk.CTkFrame(self.header, fg_color=THEME["bg"])
        self.title_box.pack(side="left")
        ctk.CTkLabel(self.title_box, text="Панель управления", font=ctk.CTkFont(size=24, weight="bold"), text_color=THEME["text"]).pack(anchor="w")
        self.status_label = ctk.CTkLabel(self.title_box, text="⏳ Загрузка моделей...", font=ctk.CTkFont(size=13), text_color=THEME["accent_cyan"])
        self.status_label.pack(anchor="w", pady=(2, 0))

        self.voice_switch_frame = ctk.CTkFrame(self.header, fg_color=THEME["card"], corner_radius=18)
        self.voice_switch_frame.pack(side="right", pady=4)
        self.btn_female = ctk.CTkButton(self.voice_switch_frame, text="♀ Женский", width=110, height=34, corner_radius=14, fg_color=THEME["accent_grad1"], hover_color="#9333EA", text_color="#FFFFFF", command=lambda: self.set_voice_mode("female"))
        self.btn_female.pack(side="left", padx=(6, 3), pady=6)
        self.btn_male = ctk.CTkButton(self.voice_switch_frame, text="♂ Мужской", width=110, height=34, corner_radius=14, fg_color="transparent", hover_color=THEME["card_alt"], text_color=THEME["text_dim"], command=lambda: self.set_voice_mode("male"))
        self.btn_male.pack(side="left", padx=(3, 6), pady=6)

        self.cards_row = ctk.CTkFrame(self.main, fg_color=THEME["bg"])
        self.cards_row.pack(fill="x", pady=(0, 12))
        self.hero_card = GradientCard(self.cards_row, width=420, height=104, radius=22)
        self.hero_card.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.hero_card.set_texts("ASTRO VOICE", "Жду «Астро»", f"Голос: {VOICE_MODES[CURRENT_VOICE_MODE]['label']} ({TTS_SPEAKER}) · Ollama {OLLAMA_MODEL}")

        self.info_card = ctk.CTkFrame(self.cards_row, fg_color=THEME["card"], corner_radius=22, border_width=1, border_color="#322A57")
        self.info_card.pack(side="right", fill="y")
        ctk.CTkLabel(self.info_card, text="Состояние системы", font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=18, pady=(14, 4))
        ctk.CTkLabel(self.info_card, text="● Память и контекст: вкл\n● Зрение: что на экране?\n● Потоковый голос + Esc\n● Пуск, буфер, яркость", justify="left", font=ctk.CTkFont(size=12), text_color=THEME["text_dim"]).pack(anchor="w", padx=18, pady=(0, 12))

        self.chat_card = ctk.CTkFrame(self.main, fg_color=THEME["card"], corner_radius=24, border_width=1, border_color="#322A57")
        self.chat_card.pack(fill="both", expand=True, pady=(0, 12))
        ctk.CTkLabel(self.chat_card, text="Диалог", font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME["text"]).pack(anchor="w", padx=20, pady=(14, 4))
        self.chat = ctk.CTkTextbox(self.chat_card, wrap="word", state="disabled", font=ctk.CTkFont(size=14), fg_color=THEME["bg"], text_color=THEME["text"], corner_radius=18)
        self.chat.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        self.input_card = ctk.CTkFrame(self.main, fg_color=THEME["card"], corner_radius=22)
        self.input_card.pack(fill="x")
        self.entry = ctk.CTkEntry(self.input_card, placeholder_text="Напиши команду или вопрос...", fg_color=THEME["card_alt"], border_color="#3A3166", border_width=1, text_color=THEME["text"], corner_radius=18, height=44)
        self.entry.pack(side="left", fill="x", expand=True, padx=(12, 8), pady=10)
        self.entry.bind("<Return>", self.on_send_text)
        self.btn_send = ctk.CTkButton(self.input_card, text="Отправить  ➤", width=140, command=self.on_send_text, fg_color=THEME["accent_cyan"], hover_color="#0EA5E9", text_color="#0B1020", corner_radius=18, height=44, font=ctk.CTkFont(weight="bold"))
        self.btn_send.pack(side="right", padx=(0, 12), pady=10)

        if keyboard:
            try:
                keyboard.add_hotkey("f9", lambda: self.after(0, self.on_listen_now))
                keyboard.add_hotkey("ctrl+alt+a", lambda: self.after(0, self.on_listen_now))
                keyboard.add_hotkey("esc", lambda: self.after(0, stop_speaking))
            except Exception:
                pass

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        threading.Thread(target=load_models, daemon=True).start()
        threading.Thread(target=audio_loop, daemon=True).start()
        self.after(100, self.poll_ui)

    def append_chat(self, prefix, text):
        self.chat.configure(state="normal")
        self.chat.insert("end", f"{prefix} {text}\n\n")
        self.chat.see("end")
        self.chat.configure(state="disabled")

    def clear_chat(self):
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")

    def set_status(self, text):
        self.status_label.configure(text=text)
        clean = text.replace("🟢 ", "").replace("🔵 ", "").replace("🟣 ", "").replace("🔴 ", "")
        self.hero_card.set_texts(status=clean)

    def poll_ui(self):
        try:
            while True:
                kind, payload = ui_q.get_nowait()
                if kind == "system": self.append_chat("⚙️", payload)
                elif kind == "heard": self.append_chat("🎧 Услышала:", payload)
                elif kind == "user": self.append_chat("👤 Вы:", payload)
                elif kind == "assistant": self.append_chat("🔊 Астро:", payload)
                elif kind == "error": self.append_chat("❌ Ошибка:", payload)
                elif kind == "rude":
                    self.switch_rude.select() if payload else self.switch_rude.deselect()
                elif kind == "ready": self.set_status("🟢 Жду «Астро» или нажми F9")
                elif kind == "state":
                    mapping = {"idle": "🟢 Жду «Астро»", "active": "🔵 Слушаю команду...", "speaking": "🟣 Говорю...", "paused": "🔴 Пауза"}
                    if payload == "idle" and paused.is_set():
                        self.set_status("🔴 Пауза")
                    else:
                        self.set_status(mapping.get(payload, payload))
                elif kind == "quit":
                    self.on_close()
                    return
        except queue.Empty:
            pass
        self.after(100, self.poll_ui)

    def set_voice_mode(self, mode_key):
        global CURRENT_VOICE_MODE, TTS_SPEAKER
        if mode_key not in VOICE_MODES:
            return
        CURRENT_VOICE_MODE = mode_key
        TTS_SPEAKER = VOICE_MODES[mode_key]["speaker"]
        if mode_key == "female":
            self.btn_female.configure(fg_color=THEME["accent_grad1"], text_color="#FFFFFF")
            self.btn_male.configure(fg_color="transparent", text_color=THEME["text_dim"])
        else:
            self.btn_male.configure(fg_color=THEME["accent_grad1"], text_color="#FFFFFF")
            self.btn_female.configure(fg_color="transparent", text_color=THEME["text_dim"])
        self.hero_card.set_texts(sub=f"Голос: {VOICE_MODES[mode_key]['label']} ({TTS_SPEAKER}) · Ollama {OLLAMA_MODEL}")
        log_ui("system", f"Переключён голос: {VOICE_MODES[mode_key]['label']} ({TTS_SPEAKER})")
        threading.Thread(target=lambda: say(pick_phrase("wake")), daemon=True).start()

    def on_listen_now(self):
        if paused.is_set():
            paused.clear()
            self.btn_pause.configure(text="  ⏸  Пауза микрофона")
        direct_listen.set()
        self.set_status("🔵 Слушаю команду...")
        play_wake_beep()
        threading.Thread(target=lambda: say(pick_phrase("wake")), daemon=True).start()

    def on_toggle_pause(self):
        if paused.is_set():
            paused.clear()
            self.btn_pause.configure(text="  ⏸  Пауза микрофона")
            self.set_status("🟢 Жду «Астро»")
        else:
            paused.set()
            self.btn_pause.configure(text="  ▶  Продолжить")
            self.set_status("🔴 Пауза")
            threading.Thread(target=lambda: say("Пауза включена, бл+ять."), daemon=True).start()

    def on_toggle_rude(self):
        global RUDENESS
        RUDENESS = bool(self.switch_rude.get())

    def on_send_text(self, event=None):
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
            threading.Thread(target=handle, args=(text,), daemon=True).start()

    def on_close(self):
        try:
            if keyboard:
                keyboard.unhook_all_hotkeys()
        except Exception:
            pass
        self.destroy()
        os._exit(0)


if __name__ == "__main__":
    app = AstroApp()
    app.mainloop()