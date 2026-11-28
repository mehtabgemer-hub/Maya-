"""Android phone controls via pyjnius. PC par import karne par safe stubs milte hain."""
import time

try:
    from jnius import autoclass, cast, PythonJavaClass, java_method
    from android.runnable import run_on_ui_thread
    ANDROID = True
except Exception:
    ANDROID = False

    def run_on_ui_thread(f):
        return f

if ANDROID:
    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    act = PythonActivity.mActivity
    Context = autoclass("android.content.Context")
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")


def _android_only(fn):
    def w(*a, **k):
        if not ANDROID:
            return "ye sirf Android par chalta hai"
        try:
            return fn(*a, **k)
        except Exception as e:
            return f"error: {e}"
    w.__name__ = fn.__name__
    return w


def _svc(name, cls):
    return cast(cls, act.getSystemService(name))


APPS = {
    "whatsapp": "com.whatsapp", "youtube": "com.google.android.youtube",
    "chrome": "com.android.chrome", "camera": "com.android.camera",
    "settings": "com.android.settings", "maps": "com.google.android.apps.maps",
    "gmail": "com.google.android.gm", "instagram": "com.instagram.android",
    "telegram": "org.telegram.messenger", "spotify": "com.spotify.music",
    "play store": "com.android.vending", "phone": "com.google.android.dialer",
}


@_android_only
def flashlight(on):
    cm = _svc(Context.CAMERA_SERVICE, "android.hardware.camera2.CameraManager")
    cm.setTorchMode(cm.getCameraIdList()[0], bool(on))
    return "torch " + ("on" if on else "off")


@_android_only
def battery_status():
    f = autoclass("android.content.IntentFilter")(Intent.ACTION_BATTERY_CHANGED)
    i = act.registerReceiver(None, f)
    level, scale, status = i.getIntExtra("level", -1), i.getIntExtra("scale", 100), i.getIntExtra("status", -1)
    return f"battery {int(level * 100 / scale)}%, charging={status in (2, 5)}"


@_android_only
def set_volume(stream, level):
    ids = {"call": 0, "system": 1, "ring": 2, "music": 3, "alarm": 4, "notification": 5}
    am = _svc(Context.AUDIO_SERVICE, "android.media.AudioManager")
    s = ids.get(str(stream).lower(), 3)
    mx = am.getStreamMaxVolume(s)
    am.setStreamVolume(s, int(mx * max(0, min(100, int(level))) / 100), 0)
    return f"{stream} volume {level}%"


@run_on_ui_thread
def _brightness_ui(v):
    w = act.getWindow()
    lp = w.getAttributes()
    lp.screenBrightness = v
    w.setAttributes(lp)


@_android_only
def set_brightness(level):
    _brightness_ui(max(1, min(100, int(level))) / 100.0)
    return f"app brightness {level}%"


@run_on_ui_thread
def _keep_on_ui(on):
    w = act.getWindow()
    (w.addFlags if on else w.clearFlags)(128)  # FLAG_KEEP_SCREEN_ON


def keep_screen_on(on):
    if ANDROID:
        _keep_on_ui(on)


@_android_only
def open_app(name):
    pkg = APPS.get(str(name).lower().strip(), name)
    i = act.getPackageManager().getLaunchIntentForPackage(pkg)
    if i is None:
        return f"{name} installed nahi hai"
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    act.startActivity(i)
    return f"{name} khul gaya"


@_android_only
def open_url(url):
    i = Intent(Intent.ACTION_VIEW, Uri.parse(url))
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    act.startActivity(i)
    return "opened"


def search_youtube(query):
    from urllib.parse import quote
    return open_url("https://www.youtube.com/results?search_query=" + quote(query))


@_android_only
def call_number(number):
    i = Intent(Intent.ACTION_CALL, Uri.parse("tel:" + str(number)))
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    act.startActivity(i)
    return "calling"


@_android_only
def send_sms(number, message):
    sm = autoclass("android.telephony.SmsManager").getDefault()
    sm.sendTextMessage(str(number), None, str(message), None, None)
    return "sms sent"


@_android_only
def toggle_wifi(on):
    i = Intent("android.settings.panel.action.INTERNET_CONNECTIVITY")
    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    act.startActivity(i)
    return "Android 10+ me WiFi seedha toggle nahi hota, panel khol diya hai"


@_android_only
def get_location():
    lm = _svc(Context.LOCATION_SERVICE, "android.location.LocationManager")
    for p in ("gps", "network"):
        loc = lm.getLastKnownLocation(p)
        if loc:
            return f"lat {loc.getLatitude()}, lon {loc.getLongitude()}"
    return "location nahi mili"


@_android_only
def vibrate(ms=300):
    _svc(Context.VIBRATOR_SERVICE, "android.os.Vibrator").vibrate(int(ms))
    return "vibrated"


def get_clipboard():
    from kivy.core.clipboard import Clipboard
    return Clipboard.paste() or ""


def set_clipboard(text):
    from kivy.core.clipboard import Clipboard
    Clipboard.copy(text)
    return "copied"


# ---------------- Text to Speech ----------------
_tts = None


def init_tts():
    global _tts
    if ANDROID and _tts is None:
        _tts = autoclass("android.speech.tts.TextToSpeech")(act, None)


def speak(text, pitch=1.2, rate=1.0, locale="en-IN"):
    """Bolta hai aur khatam hone tak block karta hai."""
    if not ANDROID or _tts is None:
        return
    Locale = autoclass("java.util.Locale")
    lang, _, country = locale.partition("-")
    _tts.setLanguage(Locale(lang, country))
    _tts.setPitch(float(pitch))
    _tts.setSpeechRate(float(rate))
    _tts.speak(text, 0, None, None)
    time.sleep(0.4)
    while _tts.isSpeaking():
        time.sleep(0.1)


def stop_speaking():
    if ANDROID and _tts is not None:
        _tts.stop()


# ---------------- Speech to Text ----------------
if ANDROID:
    SpeechRecognizer = autoclass("android.speech.SpeechRecognizer")
    RecognizerIntent = autoclass("android.speech.RecognizerIntent")

    class _Listener(PythonJavaClass):
        __javainterfaces__ = ["android/speech/RecognitionListener"]
        __javacontext__ = "app"

        def __init__(self, on_text, on_error):
            super().__init__()
            self.on_text, self.on_error = on_text, on_error

        @java_method("(Landroid/os/Bundle;)V")
        def onResults(self, b):
            arr = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
            if arr is not None and arr.size() > 0:
                t = arr.get(0)
                self.on_text(t if isinstance(t, str) else t.toString())
            else:
                self.on_error(7)

        @java_method("(I)V")
        def onError(self, code):
            self.on_error(code)

        @java_method("(Landroid/os/Bundle;)V")
        def onReadyForSpeech(self, b): pass

        @java_method("()V")
        def onBeginningOfSpeech(self): pass

        @java_method("(F)V")
        def onRmsChanged(self, v): pass

        @java_method("([B)V")
        def onBufferReceived(self, b): pass

        @java_method("()V")
        def onEndOfSpeech(self): pass

        @java_method("(Landroid/os/Bundle;)V")
        def onPartialResults(self, b): pass

        @java_method("(ILandroid/os/Bundle;)V")
        def onEvent(self, t, b): pass


class STT:
    def __init__(self, on_text, on_error, lang="hi-IN"):
        self.on_text, self.on_error, self.lang = on_text, on_error, lang
        self.rec = None
        self.listener = None

    @run_on_ui_thread
    def start(self):
        if not ANDROID:
            return
        if self.rec is None:
            self.listener = _Listener(self.on_text, self.on_error)
            self.rec = SpeechRecognizer.createSpeechRecognizer(act)
            self.rec.setRecognitionListener(self.listener)
        i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, self.lang)
        self.rec.startListening(i)

    @run_on_ui_thread
    def stop(self):
        if self.rec is not None:
            self.rec.cancel()


# ---------------- Tool registry (Gemini function calling) ----------------
B = lambda d: {"type": "boolean", "description": d}
S = lambda d: {"type": "string", "description": d}
N = lambda d: {"type": "integer", "description": d}

REGISTRY = {
    "flashlight": (flashlight, "Torch on/off", {"on": B("true=on")}),
    "battery_status": (battery_status, "Battery level", {}),
    "set_volume": (set_volume, "Volume 0-100 percent. stream: music, ring, alarm, notification, system, call",
                   {"stream": S("stream"), "level": N("0-100")}),
    "set_brightness": (set_brightness, "Maya app screen brightness 1-100", {"level": N("1-100")}),
    "open_app": (open_app, "Open app by name (whatsapp, youtube, chrome, camera...) or package name", {"name": S("app")}),
    "open_url": (open_url, "Open URL", {"url": S("full url")}),
    "search_youtube": (search_youtube, "Search / play on YouTube", {"query": S("text")}),
    "call_number": (call_number, "Phone call", {"number": S("number")}),
    "send_sms": (send_sms, "Send SMS", {"number": S("number"), "message": S("text")}),
    "toggle_wifi": (toggle_wifi, "Open WiFi panel", {"on": B("true=on")}),
    "get_location": (get_location, "Current location", {}),
    "vibrate": (vibrate, "Vibrate", {"ms": N("milliseconds")}),
    "get_clipboard": (get_clipboard, "Read clipboard", {}),
    "set_clipboard": (set_clipboard, "Write clipboard", {"text": S("text")}),
}
SENSITIVE = {"call_number", "send_sms"}


def declarations():
    out = []
    for name, (_, desc, params) in REGISTRY.items():
        d = {"name": name, "description": desc}
        if params:
            d["parameters"] = {"type": "object", "properties": params, "required": list(params)}
        out.append(d)
    return out
