import os
import urllib.parse
import requests
import datetime
import hashlib
from models import get_db

SUPPORTED_LANGUAGES = {
    "en": {"name": "English", "native": "English"},
    "hi": {"name": "Hindi", "native": "हिंदी"},
    "es": {"name": "Spanish", "native": "Español"},
    "fr": {"name": "French", "native": "Français"},
    "de": {"name": "German", "native": "Deutsch"},
    "zh": {"name": "Chinese", "native": "中文 (Zhōngwén)"},
    "ar": {"name": "Arabic", "native": "العربية (Al-ʿArabiyyah)"},
    "pt": {"name": "Portuguese", "native": "Português"},
    "ru": {"name": "Russian", "native": "Русский"},
    "ja": {"name": "Japanese", "native": "日本語 (Nihongo)"},
    "it": {"name": "Italian", "native": "Italiano"},
    "ko": {"name": "Korean", "native": "한국어 (Hangugeo)"},
    "tr": {"name": "Turkish", "native": "Türkçe"},
    "vi": {"name": "Vietnamese", "native": "Tiếng Việt"},
    "nl": {"name": "Dutch", "native": "Nederlands"},
    "pl": {"name": "Polish", "native": "Polski"},
    "sv": {"name": "Swedish", "native": "Svenska"},
    "af": {"name": "Afrikaans", "native": "Afrikaans"},
    "sq": {"name": "Albanian", "native": "Shqip"},
    "am": {"name": "Amharic", "native": "አማርኛ"},
    "hy": {"name": "Armenian", "native": "Հայերեն"},
    "az": {"name": "Azerbaijani", "native": "Azərbaycanca"},
    "eu": {"name": "Basque", "native": "Euskara"},
    "be": {"name": "Belarusian", "native": "Български"},
    "bn": {"name": "Bengali", "native": "বাংলা"},
    "bs": {"name": "Bosnian", "native": "Bosanski"},
    "bg": {"name": "Bulgarian", "native": "Български"},
    "ca": {"name": "Catalan", "native": "Català"},
    "ceb": {"name": "Cebuano", "native": "Cebuano"},
    "ny": {"name": "Chichewa", "native": "Chichewa"},
    "co": {"name": "Corsican", "native": "Corsu"},
    "hr": {"name": "Croatian", "native": "Hrvatski"},
    "cs": {"name": "Czech", "native": "Čeština"},
    "da": {"name": "Danish", "native": "Dansk"},
    "eo": {"name": "Esperanto", "native": "Esperanto"},
    "et": {"name": "Estonian", "native": "Eesti"},
    "tl": {"name": "Filipino", "native": "Filipino"},
    "fi": {"name": "Finnish", "native": "Suomi"},
    "fy": {"name": "Frisian", "native": "Frysk"},
    "gl": {"name": "Galician", "native": "Galego"},
    "ka": {"name": "Georgian", "native": "ქართული"},
    "el": {"name": "Greek", "native": "Ελληνικά"},
    "gu": {"name": "Gujarati", "native": "ગુજરાતી"},
    "ht": {"name": "Haitian Creole", "native": "Kreyòl Ayisyen"},
    "ha": {"name": "Hausa", "native": "Hausa"},
    "haw": {"name": "Hawaiian", "native": "Ōlelo Hawaiʻi"},
    "iw": {"name": "Hebrew", "native": "עברית"},
    "hmn": {"name": "Hmong", "native": "Hmong"},
    "hu": {"name": "Hungarian", "native": "Magyar"},
    "is": {"name": "Icelandic", "native": "Íslenska"},
    "ig": {"name": "Igbo", "native": "Igbo"},
    "id": {"name": "Indonesian", "native": "Bahasa Indonesia"},
    "ga": {"name": "Irish", "native": "Gaeilge"},
    "jw": {"name": "Javanese", "native": "Basa Jawa"},
    "kn": {"name": "Kannada", "native": "ಕನ್ನಡ"},
    "kk": {"name": "Kazakh", "native": "Қазақ тілі"},
    "km": {"name": "Khmer", "native": "ភាសាខ្មែរ"},
    "ku": {"name": "Kurdish", "native": "Kurdî"},
    "ky": {"name": "Kyrgyz", "native": "Кыргызча"},
    "lo": {"name": "Lao", "native": "ພາສາລາວ"},
    "la": {"name": "Latin", "native": "Latina"},
    "lv": {"name": "Latvian", "native": "Latviešu"},
    "lt": {"name": "Lithuanian", "native": "Lietuvių"},
    "lb": {"name": "Luxembourgish", "native": "Lëtzebuergesch"},
    "mk": {"name": "Macedonian", "native": "Македонски"},
    "mg": {"name": "Malagasy", "native": "Malagasy"},
    "ms": {"name": "Malay", "native": "Bahasa Melayu"},
    "ml": {"name": "Malayalam", "native": "മലയാളം"},
    "mt": {"name": "Maltese", "native": "Malti"},
    "mi": {"name": "Maori", "native": "Māori"},
    "mr": {"name": "Marathi", "native": "मराठी"},
    "mn": {"name": "Mongolian", "native": "Монгол хэл"},
    "my": {"name": "Myanmar (Burmese)", "native": "မြန်မာစာ"},
    "ne": {"name": "Nepali", "native": "नेपाली"},
    "no": {"name": "Norwegian", "native": "Norsk"},
    "or": {"name": "Odia", "native": "ଓଡ଼ିଆ"},
    "ps": {"name": "Pashto", "native": "پښتو"},
    "fa": {"name": "Persian", "native": "فارسی"},
    "pa": {"name": "Punjabi", "native": "ਪੰਜਾਬੀ"},
    "ro": {"name": "Romanian", "native": "Română"},
    "sm": {"name": "Samoan", "native": "Gagana Samoa"},
    "gd": {"name": "Scots Gaelic", "native": "Gàidhlig"},
    "sr": {"name": "Serbian", "native": "Српски"},
    "st": {"name": "Sesotho", "native": "Sesotho"},
    "sn": {"name": "Shona", "native": "Chishona"},
    "sd": {"name": "Sindhi", "native": "سنڌي"},
    "si": {"name": "Sinhala", "native": "සිංහල"},
    "sk": {"name": "Slovak", "native": "Slovenčina"},
    "sl": {"name": "Slovenian", "native": "Slovenščina"},
    "so": {"name": "Somali", "native": "Soomaali"},
    "su": {"name": "Sundanese", "native": "Basa Sunda"},
    "sw": {"name": "Swahili", "native": "Kiswahili"},
    "tg": {"name": "Tajik", "native": "Тоҷикӣ"},
    "ta": {"name": "Tamil", "native": "தமிழ்"},
    "te": {"name": "Telugu", "native": "తెలుగు"},
    "th": {"name": "Thai", "native": "ไทย"},
    "uk": {"name": "Ukrainian", "native": "Українська"},
    "ur": {"name": "Urdu", "native": "اردو"},
    "uz": {"name": "Uzbek", "native": "Oʻzbekcha"},
    "cy": {"name": "Welsh", "native": "Cymraeg"},
    "xh": {"name": "Xhosa", "native": "IsiXhosa"},
    "yi": {"name": "Yiddish", "native": "ייִדיש"},
    "yo": {"name": "Yoruba", "native": "Yorùbá"},
    "zu": {"name": "Zulu", "native": "IsiZulu"},
}

def get_browser_language(request):
    """Auto-detect language from browser Accept-Language header."""
    accept_lang = request.headers.get("Accept-Language", "")
    if accept_lang:
        # Accept-Language can be "en-US,en;q=0.9,hi;q=0.8"
        parts = accept_lang.split(",")
        for part in parts:
            lang_code = part.split(";")[0].split("-")[0].strip().lower()
            if lang_code in SUPPORTED_LANGUAGES:
                return lang_code
    return "en"

def translate_text(text, target_lang):
    """Dynamically translate text using a tiered fallback translation system (Google -> DeepL -> free), with global toggle support, cached for 24 hours."""
    from config import Config
    if not Config.ENABLE_TRANSLATION:
        # Translation feature is globally disabled
        return text

    if not text or not isinstance(text, str):
        return text
    if target_lang == "en":
        return text

    db = get_db()
    text_stripped = text.strip()
    if not text_stripped:
        return text

    # Compute hash of original text for querying
    text_hash = hashlib.md5(text_stripped.encode("utf-8")).hexdigest()
    cache_id = f"{target_lang}:{text_hash}"

    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    # Check cache
    cached = None
    try:
        cached = db.translations.find_one({"_id": cache_id})
    except Exception:
        pass

    if cached:
        created_at = cached.get("created_at")
        if updated_at_val := created_at:
            if (now - updated_at_val).total_seconds() < 86400:
                return cached.get("translated_text", text)

    # Priority Fallback Translation Flow
    translated_text = None

    # Tier 1: Official Google Translation API
    google_key = os.environ.get("GOOGLE_TRANSLATE_API_KEY")
    if google_key and google_key != "your_google_translate_api_key_here":
        try:
            url = "https://translation.googleapis.com/language/translate/v2"
            res = requests.post(url, json={
                "q": [text_stripped],
                "target": target_lang
            }, params={"key": google_key}, timeout=5)
            if res.status_code == 200:
                data = res.json()
                translated_text = data["data"]["translations"][0]["translatedText"]
        except Exception:
            pass

    # Tier 2: DeepL Translation API
    deepl_key = os.environ.get("DEEPL_API_KEY")
    if not translated_text and deepl_key and deepl_key != "your_deepl_api_key_here":
        try:
            # Determine API endpoint based on key type
            if deepl_key.endswith(":fx"):
                url = "https://api-free.deepl.com/v2/translate"
            else:
                url = "https://api.deepl.com/v2/translate"

            headers = {
                "Authorization": f"DeepL-Auth-Key {deepl_key}"
            }
            # DeepL targets must be uppercase (e.g. ES, FR)
            res = requests.post(url, headers=headers, json={
                "text": [text_stripped],
                "target_lang": target_lang.upper()
            }, timeout=5)

            if res.status_code == 200:
                data = res.json()
                translated_text = data["translations"][0]["text"]
        except Exception:
            pass

    # Tier 3: Free unauthenticated Google Translate API
    if not translated_text:
        try:
            url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl={target_lang}&dt=t&q={urllib.parse.quote(text_stripped)}"
            res = requests.get(url, timeout=5)
            if res.status_code == 200:
                data = res.json()
                if data and isinstance(data, list) and data[0]:
                    pieces = [sentence[0] for sentence in data[0] if sentence and sentence[0]]
                    translated_text = "".join(pieces)
        except Exception:
            pass

    if not translated_text:
        # Fallback to original text if API fails
        return text

    # Cache the result
    try:
        db.translations.update_one(
            {"_id": cache_id},
            {"$set": {
                "original_text": text_stripped,
                "translated_text": translated_text,
                "target_lang": target_lang,
                "created_at": now
            }},
            upsert=True
        )
    except Exception:
        pass

    # Preserve any leading/trailing whitespace of the original input
    prefix = text[:len(text) - len(text.lstrip())]
    suffix = text[len(text.rstrip()):]
    return f"{prefix}{translated_text}{suffix}"
