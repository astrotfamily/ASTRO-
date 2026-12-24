import os
import time
import queue
import random
import threading
import subprocess
import webbrowser
import platform
import sys

import numpy as np
import sounddevice as sd
import webrtcvad
import pyautogui
import torch
from faster_whisper import WhisperModel

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    pystray = None
    Image = None
    ImageDraw = None

try:
    import keyboard
except ImportError:
    keyboard = None

# ================= НАСТРОЙКИ =================
MODEL_SIZE = "small"          # "base" — быстрее, "small" — баланс, "medium" — точнее
BEAM_SIZE = 1                 # 1 = макс. скорость (жадный поиск), 5 = чуть точнее но медленнее
WAKE_WORDS = ("астро", "астра", "astro")
RUDENESS = True               # True — матерится, False — вежливый
OS = platform.system()

# Обход ошибки проверки GitHub API в torch.hub
torch.hub._validate_not_a_forked_repo = lambda *a, **kw: True

mute = threading.Event()          # True, пока Астро говорит
paused = threading.Event()        # True, когда на паузе
direct_listen = threading.Event() # True после нажатия F9 / меню "Слушать сейчас"
tts_lock = threading.Lock()

tray_icon = None
current_state = "idle"            # idle | active | speaking | paused


def make_icon_image(color):
    if not Image:
        return None
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 58, 58), fill=color, outline=(255, 255, 255), width=3)
    d.ellipse((22, 22, 42, 42), fill=(255, 255, 255))
    return img


STATE_COLORS = {
    "idle":     (46, 204, 113),   # зелёный
    "active":   (52, 152, 219),   # синий
    "speaking": (155, 89, 182),   # фиолетовый
    "paused":   (231, 76, 60),    # красный
}

STATE_TITLES = {
    "idle":     "Астро: жду слово «Астро» (F9 — слушать)",
    "active":   "Астро: слушаю команду...",
    "speaking": "Астро: говорю...",
    "paused":   "Астро: на паузе",
}


def set_state(state: str):
    global current_state
    current_state = state
    if tray_icon is not None:
        try:
            tray_icon.icon = make_icon_image(STATE_COLORS.get(state, (46, 204, 113)))
            tray_icon.title = STATE_TITLES.get(state, "Астро")
        except Exception:
            pass


# ================= ГОЛОС (Silero TTS) =================
print("⏳ Загружаю голос Silero...")
tts_model, _ = torch.hub.load(
    'snakers4/silero-models', 'silero_tts',
    language='ru', speaker='v3_1_ru', trust_repo=True,
    skip_validation=True
)


def say(text: str):
    print(f"🔊 {text}")
    with tts_lock:
        prev_state = current_state
        if prev_state != "paused":
            set_state("speaking")
        mute.set()
        try:
            audio = tts_model.apply_tts(text=text, speaker="aidar", sample_rate=48000)
            sd.play(audio.numpy(), 48000)
            sd.wait()
        finally:
            time.sleep(0.4)
            mute.clear()
            if not paused.is_set():
                set_state("active" if direct_listen.is_set() else "idle")


def pick(polite, rude_list):
    if RUDENESS and rude_list:
        return random.choice(rude_list)
    return polite


# ================= СЛУХ (Whisper + VAD) =================
cpu_threads = os.cpu_count() or 4
print(f"⏳ Загружаю Whisper ({MODEL_SIZE}, потоков CPU: {cpu_threads})...")
whisper = WhisperModel(
    MODEL_SIZE,
    device="cpu",
    compute_type="int8",
    cpu_threads=cpu_threads,
    num_workers=1,
)

vad = webrtcvad.Vad(2)

TARGET_SR = 16000
FRAME_MS = 30
FRAME_SAMPLES_16K = TARGET_SR * FRAME_MS // 1000   # 480
FRAME_BYTES_16K = FRAME_SAMPLES_16K * 2            # 960
SILENCE_LIMIT = 800 // FRAME_MS                    # ~800 мс тишины = конец фразы

pcm_q = queue.Queue()

INITIAL_PROMPT = (
    "Астро, открой ютуб, гугл, вконтакте, гитхаб, блокнот, калькулятор, "
    "проводник, терминал, браузер, телеграм, новая вкладка, найди, загугли, "
    "сверни, закрой окно, скриншот, громче, тише, выругайся, включи мат, "
    "выключи мат, выключи компьютер."
)


def resample_to_16k(samples: np.ndarray, orig_sr: int) -> np.ndarray:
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


def transcribe(raw_bytes: bytes) -> str:
    audio = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    segs, _ = whisper.transcribe(
        audio,
        language="ru",
        vad_filter=True,
        beam_size=BEAM_SIZE,
        condition_on_previous_text=False,
        initial_prompt=INITIAL_PROMPT,
    )
    return " ".join(s.text.strip() for s in segs).strip()


def listen():
    dev_info = sd.query_devices(kind="input")
    orig_sr = int(dev_info["default_samplerate"])
    print(f"🎤 Микрофон: {dev_info['name']} ({orig_sr} Гц)")

    blocksize = int(orig_sr * FRAME_MS / 1000)
    rem = np.empty(0, dtype=np.int16)

    with sd.InputStream(
        samplerate=orig_sr, channels=1, dtype="int16",
        blocksize=blocksize, callback=audio_callback
    ):
        buf, speaking, silence = [], False, 0

        while True:
            chunk = pcm_q.get()

            if mute.is_set() or paused.is_set():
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

                if vad.is_speech(frame, TARGET_SR):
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
                            text = transcribe(raw)
                            if text:
                                yield text

            rem = chunk_16k


# ================= КОМАНДЫ =================
def open_url(url, label):
    webbrowser.open(url)
    say(pick(f"Открываю {label}", [f"Открыл {label}, бл+ять.", f"{label} открыт, сука."]))


def open_app(name):
    apps = {
        "блокнот":     ("notepad",       "gedit",            "TextEdit"),
        "калькулятор": ("calc",          "gnome-calculator", "Calculator"),
        "проводник":   ("explorer",      "nautilus",         "Finder"),
        "терминал":    ("wt",            "gnome-terminal",   "Terminal"),
        "браузер":     ("start chrome",  "google-chrome",    "open -a 'Google Chrome'"),
        "телеграм":    ("telegram",      "telegram-desktop", "Telegram"),
    }
    key = next((k for k in apps if k in name), None)
    if not key:
        return say(pick("Не знаю такого приложения", ["Нет такой хуйни.", "Чё это вообще?"]))
    cmd = apps[key][{"Windows": 0, "Linux": 1, "Darwin": 2}[OS]]
    subprocess.Popen(cmd, shell=True)
    say(pick(f"Открываю {key}", [f"{key} запущен, нах+уй."]))


def volume(up: bool):
    if OS == "Windows":
        pyautogui.press("volumeup" if up else "volumedown", presses=3)
    elif OS == "Linux":
        subprocess.run(["amixer", "-q", "sset", "Master", "5%+" if up else "5%-"])
    else:
        subprocess.run(["osascript", "-e",
            f"set volume output volume (output volume of (get volume settings) {'+' if up else '-'} 10)"])


def minimize_all():
    if OS == "Windows":
        pyautogui.hotkey("win", "d")
    elif OS == "Linux":
        pyautogui.hotkey("super", "d")
    else:
        pyautogui.hotkey("command", "option", "m")


def toggle_rudeness(enable: bool):
    global RUDENESS
    RUDENESS = enable
    if tray_icon:
        try:
            tray_icon.update_menu()
        except Exception:
            pass
    if enable:
        say("Бл+ять, ну наконец-то. Включаю режим грубости.")
    else:
        say("Хорошо, буду вежливым. Сука.")


def swear():
    say(random.choice([
        "Бл+ять, сука, всё работает — не трогай!",
        "Пизд+ец, хозяин, я в ах+уе.",
        "Нах+уй, опять этот Windows...",
        "Еб+ать-колот+ить, вот это поворот.",
    ]))


def roast_user():
    say(random.choice([
        "Сам такой, бл+ять.",
        "Иди нах+уй, я тут работаю.",
        "Завали еб+ало, кожаный мешок.",
        "Ты че пизд+ишь, программист х+уев?",
    ]))


def handle(text: str):
    t = text.lower().strip()

    if any(w in t for w in ("выключись", "заверши работу", "отключись")):
        say("Выключаюсь, бл+ять.")
        stop_app()
        return

    if "включи мат" in t or ("режим грубости" in t and "выкл" not in t):
        return toggle_rudeness(True)
    if "выключи мат" in t or "выключи грубость" in t:
        return toggle_rudeness(False)

    if any(w in t for w in ("дурак", "тупой", "заткнись", "отстань", "дебил", "иди нахуй")):
        return roast_user()

    if any(w in t for w in ("выругайся", "матюкнись", "скажи мат", "ругайся")):
        return swear()

    if "ютуб" in t or "youtube" in t: return open_url("https://youtube.com", "YouTube")
    if "гугл" in t:                   return open_url("https://google.com",  "Google")
    if "вк" in t or "вконтакте" in t: return open_url("https://vk.com",      "ВКонтакте")
    if "гитхаб" in t or "github" in t: return open_url("https://github.com", "GitHub")

    if "новая вкладка" in t:
        pyautogui.hotkey("ctrl", "t")
        return say(pick("Новая вкладка", ["Держи вкладку, бл+ять.", "Открыл, сука."]))

    if t.startswith("найди ") or "загугли " in t:
        q = t.replace("найди", "").replace("загугли", "").strip()
        webbrowser.open(f"https://www.google.com/search?q={q.replace(' ', '+')}")
        return say(pick(f"Ищу {q}", [f"Ща найдём твою хрень: {q}.", f"Гуглю {q}, не ссы."]))

    if "открой " in t and any(k in t for k in
        ("блокнот", "калькулятор", "проводник", "терминал", "браузер", "телеграм")):
        return open_app(t)

    if "сверни" in t or "покажи рабочий стол" in t: return minimize_all()
    if "закрой окно" in t:
        pyautogui.hotkey("alt", "f4")
        return say(pick("Закрываю окно", ["Снёс к хуям.", "Закрыл, нах+уй."]))
    if "скриншот" in t:
        pyautogui.screenshot(os.path.expanduser("~/screenshot.png"))
        return say(pick("Скриншот сохранён", ["Скрин есть, бл+ять. Не потеряй."]))

    if "громче" in t: return volume(True)
    if "тише" in t:   return volume(False)

    if "выключи компьютер" in t:
        if OS == "Windows":
            os.system("shutdown /s /t 15")
        else:
            os.system("shutdown -h +1")
        return say("Выключаю через пятнадцать секунд, сука, собирай манатки.")

    say(pick("Не понял команду", [
        "Чё ты несёшь? Я не понял, бл+ять.",
        "Скажи нормально, еб+ана рот.",
        "Не догоняю, нах+уй переформулируй.",
    ]))


# ================= ТРЕЙ И ГОРЯЧИЕ КЛАВИШИ =================
def stop_app():
    if tray_icon:
        try:
            tray_icon.stop()
        except Exception:
            pass
    os._exit(0)


def toggle_pause(icon=None, item=None):
    if paused.is_set():
        paused.clear()
        set_state("idle")
        say("Продолжаю работу.")
    else:
        paused.set()
        set_state("paused")
        say("Встал на паузу.")


def trigger_listen(icon=None, item=None):
    if paused.is_set():
        paused.clear()
        set_state("idle")
    direct_listen.set()
    set_state("active")
    say(pick("Слушаю", ["Слушаю, бл+ять.", "Ну чё там?", "Говори давай."]))


def toggle_rudeness_menu(icon=None, item=None):
    toggle_rudeness(not RUDENESS)


def build_tray():
    global tray_icon
    if not pystray:
        print("⚠️ pystray не установлен — трей-иконки не будет.")
        return

    menu = pystray.Menu(
        pystray.MenuItem("Слушать сейчас (F9 / Ctrl+Alt+A)", trigger_listen, default=True),
        pystray.MenuItem("Пауза / Продолжить", toggle_pause),
        pystray.MenuItem(lambda item: f"Мат: {'ВКЛ' if RUDENESS else 'ВЫКЛ'}", toggle_rudeness_menu),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Выход", lambda icon, item: stop_app()),
    )

    tray_icon = pystray.Icon(
        "astro",
        make_icon_image(STATE_COLORS["idle"]),
        STATE_TITLES["idle"],
        menu,
    )


def setup_hotkeys():
    if not keyboard:
        print("⚠️ keyboard не установлен — горячие клавиши не работают.")
        return
    try:
        keyboard.add_hotkey("f9", lambda: threading.Thread(target=trigger_listen, daemon=True).start())
        keyboard.add_hotkey("ctrl+alt+a", lambda: threading.Thread(target=trigger_listen, daemon=True).start())
        print("⌨️ Горячие клавиши: F9 и Ctrl+Alt+A")
    except Exception as e:
        print(f"⚠️ Не удалось повесить глобальные клавиши ({e}). Работает только иконка в трее.")


# ================= ЗАПУСК =================
def audio_loop():
    print("🎤 Слушаю микрофон... Скажи «Астро» или нажми F9")
    set_state("idle")
    awaiting = False

    try:
        for text in listen():
            print(f"👤 {text}")

            if paused.is_set():
                continue

            if awaiting or direct_listen.is_set():
                awaiting = False
                direct_listen.clear()
                set_state("idle")
                handle(text)
                continue

            low = text.lower()
            matched = next((w for w in WAKE_WORDS if w in low), None)
            if not matched:
                continue

            rest = text[low.find(matched) + len(matched):].strip(" ,.!?")
            if rest:
                set_state("idle")
                handle(rest)
            else:
                set_state("active")
                say(pick("Слушаю", ["Слушаю, бл+ять.", "Ну чё там?", "Говори давай."]))
                set_state("active")
                awaiting = True
    except Exception as e:
        print(f"❌ Ошибка в цикле прослушивания: {e}")
        time.sleep(5)


def main():
    build_tray()
    setup_hotkeys()

    threading.Thread(target=audio_loop, daemon=True).start()

    if tray_icon:
        tray_icon.run()
    else:
        while True:
            time.sleep(1)


if __name__ == "__main__":
    main()