import os, json, threading
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.popup import Popup
from kivy.utils import escape_markup

import android_tools as at
from brain import Brain

# Kivy ka default font Devanagari nahi dikhata, Android ka system font use karo
FONT = next((p for p in ("/system/fonts/NotoSansDevanagari-Regular.ttf",
                         "/system/fonts/NotoSansDevanagariUI-Regular.ttf") if os.path.exists(p)), "Roboto")

DEFAULTS = {"api_key": "", "model": "gemini-2.5-flash", "pitch": 1.2, "rate": 1.0,
            "tts_locale": "en-IN", "stt_lang": "hi-IN"}
WAKE = ("maya", "maaya", "maia", "माया", "मया")
STOP = ("stop maya", "bye maya", "band karo", "बंद करो", "बाय माया")


class MayaApp(App):
    title = "Maya"

    # ---------- config ----------
    def cfg_path(self):
        return os.path.join(self.user_data_dir, "config.json")

    def load_cfg(self):
        c = dict(DEFAULTS)
        try:
            c.update(json.load(open(self.cfg_path())))
        except Exception:
            pass
        return c

    def save_cfg(self):
        json.dump(self.cfg, open(self.cfg_path(), "w"))
        self.brain = None

    # ---------- UI ----------
    def build(self):
        self.cfg = self.load_cfg()
        self.brain = None
        self.handsfree = False
        self.busy = False
        self.listening = False
        self.awaiting = False

        root = BoxLayout(orientation="vertical", padding=8, spacing=8)
        self.log = Label(text="", markup=True, size_hint_y=None, halign="left", valign="top", font_name=FONT)
        self.log.bind(width=lambda *_: setattr(self.log, "text_size", (self.log.width, None)),
                      texture_size=lambda *_: setattr(self.log, "height", self.log.texture_size[1]))
        self.scroll = ScrollView()
        self.scroll.add_widget(self.log)
        root.add_widget(self.scroll)

        row = BoxLayout(size_hint_y=None, height=56, spacing=6)
        self.inp = TextInput(multiline=False, hint_text="Maya se kuch bolo ya likho...", font_name=FONT)
        self.inp.bind(on_text_validate=lambda *_: self.on_send())
        send = Button(text="Send", size_hint_x=.2)
        send.bind(on_release=lambda *_: self.on_send())
        row.add_widget(self.inp)
        row.add_widget(send)
        root.add_widget(row)

        row2 = BoxLayout(size_hint_y=None, height=56, spacing=6)
        mic = Button(text="Mic")
        mic.bind(on_release=lambda *_: self.listen())
        self.hf = ToggleButton(text="Hands-free")
        self.hf.bind(on_release=lambda *_: self.set_handsfree(self.hf.state == "down"))
        st = Button(text="Settings")
        st.bind(on_release=lambda *_: self.settings())
        for w in (mic, self.hf, st):
            row2.add_widget(w)
        root.add_widget(row2)
        return root

    def on_start(self):
        at.init_tts()
        self.stt = at.STT(lambda t: Clock.schedule_once(lambda dt: self.on_stt_text(t)),
                          lambda c: Clock.schedule_once(lambda dt: self.on_stt_error(c)),
                          self.cfg["stt_lang"])
        try:
            from android.permissions import request_permissions, Permission
            request_permissions([Permission.RECORD_AUDIO, Permission.CALL_PHONE,
                                 Permission.SEND_SMS, Permission.ACCESS_FINE_LOCATION])
        except Exception:
            pass
        self.add("Maya:", "Hi, main Maya hu. Settings me apni Google AI Studio API key daalo." if not self.cfg["api_key"]
                 else "Hi, main Maya hu. Boliye!")
        if not self.cfg["api_key"]:
            Clock.schedule_once(lambda dt: self.settings(), 0.5)

    def add(self, who, text):
        self.log.text += f"[b]{who}[/b] {escape_markup(text)}\n\n"
        Clock.schedule_once(lambda dt: setattr(self.scroll, "scroll_y", 0), 0.1)

    def settings(self):
        box = BoxLayout(orientation="vertical", spacing=8, padding=8)
        fields = {}
        for k, label in (("api_key", "API key"), ("model", "Model"), ("pitch", "Voice pitch (1.0-2.0)"),
                         ("rate", "Speech rate"), ("tts_locale", "Voice locale (en-IN / hi-IN)"),
                         ("stt_lang", "Listening language (hi-IN / en-IN)")):
            box.add_widget(Label(text=label, size_hint_y=None, height=24))
            t = TextInput(text=str(self.cfg[k]), multiline=False, password=(k == "api_key"),
                          size_hint_y=None, height=42)
            fields[k] = t
            box.add_widget(t)
        save = Button(text="Save", size_hint_y=None, height=52)
        box.add_widget(save)
        p = Popup(title="Settings", content=box, size_hint=(.95, .9))

        def do_save(*_):
            for k, t in fields.items():
                v = t.text.strip()
                self.cfg[k] = float(v) if k in ("pitch", "rate") and v else v
            self.save_cfg()
            self.stt.lang = self.cfg["stt_lang"]
            p.dismiss()
        save.bind(on_release=do_save)
        p.open()

    # ---------- chat ----------
    def on_send(self):
        t = self.inp.text.strip()
        self.inp.text = ""
        self.submit(t)

    def submit(self, text):
        if not text or self.busy:
            return
        if not self.cfg["api_key"]:
            return self.settings()
        self.add("Tum:", text)
        self.busy = True
        threading.Thread(target=self._work, args=(text,), daemon=True).start()

    def _work(self, text):
        try:
            if self.brain is None:
                self.brain = Brain(self.cfg["api_key"], self.cfg["model"], self.confirm)
            reply = self.brain.ask(text)
        except Exception as e:
            err = str(e)
            Clock.schedule_once(lambda dt: self.add("Error:", err))
            reply = "Network ya API me dikkat hai."
        Clock.schedule_once(lambda dt: self.add("Maya:", reply))
        at.speak(reply, self.cfg["pitch"], self.cfg["rate"], self.cfg["tts_locale"])
        self.busy = False
        Clock.schedule_once(lambda dt: self.listen_later())

    def confirm(self, name, args):
        ev, res = threading.Event(), {"ok": False}

        def show(dt):
            box = BoxLayout(orientation="vertical", spacing=8, padding=8)
            box.add_widget(Label(text=f"{name}\n{json.dumps(args, ensure_ascii=False)}", font_name=FONT))
            row = BoxLayout(size_hint_y=None, height=52, spacing=8)
            p = Popup(title="Maya puchti hai: karu?", content=box, size_hint=(.9, .5), auto_dismiss=False)

            def done(v):
                res["ok"] = v
                p.dismiss()
                ev.set()
            yes, no = Button(text="Haan"), Button(text="Na")
            yes.bind(on_release=lambda *_: done(True))
            no.bind(on_release=lambda *_: done(False))
            row.add_widget(yes)
            row.add_widget(no)
            box.add_widget(row)
            p.open()
        Clock.schedule_once(show)
        ev.wait(60)
        return res["ok"]

    # ---------- voice ----------
    def listen(self):
        if self.listening or self.busy:
            return
        self.listening = True
        self.stt.start()

    def listen_later(self, delay=0.6):
        if self.handsfree and not self.busy:
            Clock.schedule_once(lambda dt: self.listen(), delay)

    def set_handsfree(self, on):
        self.handsfree = on
        at.keep_screen_on(on)
        if on:
            self.add("Maya:", "Hands-free on. 'Maya' bolkar mujhe bulao. Screen on rehni chahiye.")
            self.listen()
        else:
            self.stt.stop()
            self.listening = False
            self.hf.state = "normal"

    def on_stt_text(self, text):
        self.listening = False
        low = text.lower()
        if self.handsfree and any(s in low for s in STOP):
            self.set_handsfree(False)
            self.add("Maya:", "Theek hai, bye!")
            return
        if self.handsfree and not self.awaiting:
            w = next((w for w in WAKE if w in low), None)
            if not w:
                return self.listen_later(0.3)
            cmd = text[low.find(w) + len(w):].strip(" ,.।")
            if not cmd:
                self.awaiting = True
                self.busy = True

                def hi():
                    at.speak("Haan, boliye?", self.cfg["pitch"], self.cfg["rate"], self.cfg["tts_locale"])
                    self.busy = False
                    Clock.schedule_once(lambda dt: self.listen())
                threading.Thread(target=hi, daemon=True).start()
                return
            text = cmd
        self.awaiting = False
        self.submit(text)

    def on_stt_error(self, code):
        self.listening = False
        if code == 9:  # permission nahi mili
            self.add("Maya:", "Mic permission do (Settings > Apps > Maya > Permissions).")
            if self.handsfree:
                self.set_handsfree(False)
            return
        self.awaiting = False if code in (6, 7) else self.awaiting
        self.listen_later(1.0 if code == 8 else 0.4)


if __name__ == "__main__":
    MayaApp().run()
