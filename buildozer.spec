
[app]

title = MAYA

package.name = maya

package.domain = org.maya

source.dir = .

source.include_exts = py,png,jpg,kv,atlas,json,ttf,txt

version = 0.1.0

requirements = python3,kivy,certifi

orientation = portrait

fullscreen = 0

android.permissions = INTERNET,RECORD_AUDIO,CALL_PHONE,SEND_SMS,ACCESS_FINE_LOCATION,CAMERA,VIBRATE

android.api = 35

android.minapi = 24

android.archs = arm64-v8a

android.accept_sdk_license = True

android.allow_backup = False

[buildozer]

log_level = 2

warn_on_root = 1
