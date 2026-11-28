"""Gemini (Google AI Studio key) + function calling. Kivy-free."""
import json, ssl, urllib.request, urllib.error
import android_tools as at

try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:
    CTX = ssl.create_default_context()

SYSTEM = (
    "Tum Maya ho, ek friendly, smart female AI assistant jo user ke Android phone me chalti ho. "
    "Hinglish (Roman script) me baat karo, ya user jis language me bole. Jawab chhote aur natural rakho "
    "kyunki wo bola jayega: emoji, markdown, bullets mat use karo. Khud ko female batao (karti hu, bataungi). "
    "Phone control ke liye tools use karo jab user kahe, phir bata do kya kiya."
)


class Brain:
    def __init__(self, key, model, confirm):
        self.key, self.model, self.confirm = key, model, confirm
        self.history = []

    def _call(self, contents):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {
            "system_instruction": {"parts": [{"text": SYSTEM}]},
            "contents": contents,
            "tools": [{"function_declarations": at.declarations()}],
        }
        req = urllib.request.Request(
            url, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.key})
        try:
            with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
                return json.load(r)["candidates"][0]["content"]
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"API {e.code}: {e.read().decode()[:200]}")

    def _trim(self):
        if len(self.history) > 40:
            self.history = self.history[-30:]
        while self.history and not (self.history[0]["role"] == "user" and "text" in self.history[0]["parts"][0]):
            self.history.pop(0)

    def ask(self, text):
        self.history.append({"role": "user", "parts": [{"text": text}]})
        self._trim()
        for _ in range(6):
            content = self._call(self.history)
            self.history.append(content)
            calls = [p["functionCall"] for p in content.get("parts", []) if "functionCall" in p]
            if not calls:
                return "".join(p.get("text", "") for p in content.get("parts", [])).strip() or "Done."
            results = []
            for c in calls:
                name, args = c["name"], c.get("args", {})
                if name in at.SENSITIVE and not self.confirm(name, args):
                    res = "user ne mana kar diya"
                else:
                    try:
                        res = at.REGISTRY[name][0](**args)
                    except Exception as e:
                        res = f"error: {e}"
                results.append({"functionResponse": {"name": name, "response": {"result": str(res)}}})
            self.history.append({"role": "user", "parts": results})
        return "Kuch gadbad ho gayi, dobara bolo."
