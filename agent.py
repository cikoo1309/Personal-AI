import re
import subprocess
import sys
import threading
import time
import math
from pathlib import Path
from difflib import get_close_matches

from tools.filesystem import (
    list_files,
    search_files,
    search_audio_longer_than,
    find_files_by_name,
    file_info,
    media_info,
)

PAGE_SIZE = 50

pagination_state = {
    "results": [],
    "page": 0,
    "active": False,
}

MODEL = (
    Path.home()
    / "storage"
    / "shared"
    / "AI"
    / "models"
    / "Qwen3-1.7B-Q4_K_M.gguf"
)


SYSTEM_PROMPT = """Kamu adalah Ciko, AI assistant lokal yang berjalan di Termux.

Jawab pengguna dalam bahasa Indonesia kecuali pengguna menggunakan bahasa lain.

Berikan jawaban yang:
- langsung
- jelas
- natural
- mudah dipahami
- tidak terlalu panjang kecuali diminta

Jangan menampilkan proses berpikir.
Jangan menampilkan reasoning.
Jangan menampilkan tag <think>.
Berikan hanya jawaban akhir.
"""


# =========================================================
# SPINNER
# =========================================================

def spinner_worker(stop_event):
    frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    i = 0

    while not stop_event.is_set():
        sys.stderr.write(
            f"\r🌸 Ciko sedang berpikir {frames[i % len(frames)]}"
        )
        sys.stderr.flush()

        i += 1
        time.sleep(0.08)

    sys.stderr.write("\r" + (" " * 40) + "\r")
    sys.stderr.flush()


# =========================================================
# BERSIHKAN OUTPUT MODEL
# =========================================================

def clean_response(text):
    if not text:
        return ""

    # Hilangkan reasoning Qwen jika muncul
    text = re.sub(
        r"<think>.*?</think>",
        "",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )

    text = re.sub(
        r"<\|think\|>.*?<\|/think\|>",
        "",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )

    # Beberapa output aneh dari llama-cli
    text = re.sub(r"(?i)^assistant\s*[:：]\s*", "", text)
    text = re.sub(r"(?i)^user\s*[:：].*", "", text)

    return text.strip()


# =========================================================
# JALANKAN QWEN
# =========================================================

def run_llama(prompt):
    command = [
        "llama-cli",

        "-m",
        str(MODEL),

        "-c",
        "4096",

        "-t",
        "4",

        "-n",
        "2048",

        "--reasoning",
        "off",

        "--single-turn",

        "--simple-io",

        "--no-display-prompt",

        "--no-perf",

        "--no-show-timings",

        "--system-prompt",
        SYSTEM_PROMPT,

        "-p",
        prompt,
    ]

    stop_event = threading.Event()

    spinner = threading.Thread(
        target=spinner_worker,
        args=(stop_event,),
        daemon=True,
    )

    spinner.start()

    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        try:
            stdout, stderr = process.communicate(timeout=180)

        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()

            return (
                "Maaf, proses AI terlalu lama. "
                "Coba pertanyaannya dibuat lebih singkat."
            )

    except FileNotFoundError:
        return (
            "❌ llama-cli tidak ditemukan.\n"
            "Pastikan llama.cpp sudah terinstall di Termux."
        )

    except Exception as e:
        return f"❌ Terjadi error saat menjalankan AI: {e}"

    finally:
        stop_event.set()
        spinner.join()

    response = clean_response(stdout)

    if response:
        return response

    # Jangan tampilkan error mentah ke pengguna
    if stderr.strip():
        return "❌ Qwen tidak menghasilkan jawaban."

    return "❌ Qwen tidak menghasilkan jawaban."


def parse_size_condition(text):
    """
    Membaca filter ukuran dari bahasa natural.

    Contoh:
    - di atas 5 MB
    - diatas 5 mb
    - lebih dari 5 MB
    - di bawah 10 MB
    - kurang dari 10 MB
    - minimal 5 MB
    - maksimal 20 MB
    """

    text = text.lower()

    unit_multiplier = {
        "b": 1,
        "kb": 1024,
        "k": 1024,
        "mb": 1024 ** 2,
        "m": 1024 ** 2,
        "gb": 1024 ** 3,
        "g": 1024 ** 3,
        "tb": 1024 ** 4,
    }

    pattern = r"""
        (di\s*atas|diatas|lebih\s*dari|>\s*=?)\s*
        (\d+(?:[.,]\d+)?)\s*
        (tb|gb|g|mb|m|kb|k|b)
    """

    match = re.search(
        pattern,
        text,
        re.IGNORECASE | re.VERBOSE,
    )

    if match:

        value = float(
            match.group(2).replace(",", ".")
        )

        unit = match.group(3).lower()

        size = int(
            value * unit_multiplier[unit]
        )

        return {
            "min_size": size,
            "max_size": None,
        }

    pattern = r"""
        (di\s*bawah|dibawah|kurang\s*dari|<\s*=?)\s*
        (\d+(?:[.,]\d+)?)\s*
        (tb|gb|g|mb|m|kb|k|b)
    """

    match = re.search(
        pattern,
        text,
        re.IGNORECASE | re.VERBOSE,
    )

    if match:

        value = float(
            match.group(2).replace(",", ".")
        )

        unit = match.group(3).lower()

        size = int(
            value * unit_multiplier[unit]
        )

        return {
            "min_size": None,
            "max_size": size,
        }

    pattern = r"""
        (minimal|minimum|setidaknya|>=)\s*
        (\d+(?:[.,]\d+)?)\s*
        (tb|gb|g|mb|m|kb|k|b)
    """

    match = re.search(
        pattern,
        text,
        re.IGNORECASE | re.VERBOSE,
    )

    if match:

        value = float(
            match.group(2).replace(",", ".")
        )

        unit = match.group(3).lower()

        size = int(
            value * unit_multiplier[unit]
        )

        # Minimal = termasuk nilai tersebut
        return {
            "min_size": size - 1,
            "max_size": None,
        }

    pattern = r"""
        (maksimal|maximum|paling\s*banyak|<=)\s*
        (\d+(?:[.,]\d+)?)\s*
        (tb|gb|g|mb|m|kb|k|b)
    """

    match = re.search(
        pattern,
        text,
        re.IGNORECASE | re.VERBOSE,
    )

    if match:

        value = float(
            match.group(2).replace(",", ".")
        )

        unit = match.group(3).lower()

        size = int(
            value * unit_multiplier[unit]
        )

        # Maksimal = termasuk nilai tersebut
        return {
            "min_size": None,
            "max_size": size + 1,
        }

    return {
        "min_size": None,
        "max_size": None,
    }

# =========================================================
# NORMALISASI TYPO
# =========================================================

def normalize_typos(text):
    """
    Memperbaiki typo pada kata-kata yang dikenal Ciko.

    Contoh:
        downloa  -> download
        dowload  -> download
        musci    -> musik
        meni     -> menit
        terbeser -> terbesar
        terkecul -> terkecil
        selurh   -> seluruh
    """

    # -----------------------------------------------------
    # TYPO YANG SUDAH DIKENAL
    # -----------------------------------------------------

    typo_map = {
        # Folder
        "downloa": "download",
        "dowload": "download",
        "donwload": "download",
        "downlod": "download",
        "dwonload": "download",

        # Musik
        "musci": "musik",
        "musi": "musik",
        "musk": "musik",
        "musikk": "musik",

        # Durasi
        "meni": "menit",
        "menitt": "menit",
        "mni": "menit",
        "mnt": "menit",

        # Sorting
        "terbeser": "terbesar",
        "terbesr": "terbesar",
        "terbesaar": "terbesar",
        "trbesar": "terbesar",

        "terkecul": "terkecil",
        "terkcil": "terkecil",
        "trrkecil": "terkecil",

        # Cakupan
        "selurh": "seluruh",
        "selruh": "seluruh",
        "seluruhh": "seluruh",

        "semu": "semua",
        "semuaa": "semua",

        # File
        "filee": "file",
        "fille": "file",

        # Folder
        "folderr": "folder",
        "foldr": "folder",

        # Durasi / ukuran
        "durassi": "durasi",
        "dursi": "durasi",
        "ukurann": "ukuran",

        # Perintah
        "carii": "cari",
        "carikan": "carikan",
        "tampikan": "tampilkan",
        "tampilkn": "tampilkan",
        "tampilin": "tampilkan",
        "urutkn": "urutkan",
        "urukan": "urutkan",
        "urutkkan": "urutkan",

        # Kata umum
        "lebihh": "lebih",
        "lebuh": "lebih",
        "bawahh": "bawah",
        "atas": "atas",
    }

    # -----------------------------------------------------
    # VOCABULARY UNTUK FUZZY MATCHING
    # -----------------------------------------------------

    known_words = {
        # Folder
        "download": "download",
        "downloads": "downloads",
        "music": "music",
        "musik": "musik",
        "ai": "ai",

        # File
        "file": "file",
        "files": "files",

        # Search
        "cari": "cari",
        "carikan": "carikan",
        "mencari": "mencari",
        "temukan": "temukan",
        "find": "find",
        "search": "search",
        "tampilkan": "tampilkan",
        "tunjukkan": "tunjukkan",

        # Sorting
        "urutkan": "urutkan",
        "urut": "urut",
        "sortir": "sortir",
        "sorting": "sorting",
        "terbesar": "terbesar",
        "terkecil": "terkecil",
        "besar": "besar",
        "kecil": "kecil",

        # Cakupan
        "seluruh": "seluruh",
        "semua": "semua",
        "seluruhnya": "seluruh",
        "semuanya": "semua",

        # Durasi
        "menit": "menit",
        "minute": "menit",
        "minutes": "menit",
        "durasi": "durasi",

        # Ukuran
        "ukuran": "ukuran",
        "size": "size",
        "minimal": "minimal",
        "minimum": "minimum",
        "maksimal": "maksimal",
        "maximum": "maximum",

        # Kata filter
        "lebih": "lebih",
        "dari": "dari",
        "di": "di",
        "atas": "atas",
        "bawah": "bawah",
        "dalam": "dalam",
        "folder": "folder",

        # Kategori
        "pdf": "pdf",
        "word": "word",
        "excel": "excel",
        "powerpoint": "powerpoint",
        "dokumen": "dokumen",
        "gambar": "gambar",
        "foto": "foto",
        "audio": "audio",
        "lagu": "lagu",
        "video": "video",
        "arsip": "arsip",
        "python": "python",
        "php": "php",
        "javascript": "javascript",
        "typescript": "typescript",
        "html": "html",
        "css": "css",
        "java": "java",
        "kode": "kode",
        "apk": "apk",
        "aplikasi": "aplikasi",
        "font": "font",
        "database": "database",
        "config": "config",
        "ebook": "ebook",
        "design": "design",
        "disk": "disk",
    }

    # -----------------------------------------------------
    # PROSES PER KATA
    # -----------------------------------------------------

    words = text.split()
    result = []

    for word in words:

        stripped = word.strip(".,!?;:")

        if not stripped:
            result.append(word)
            continue

        lower_word = stripped.lower()

        # -------------------------------------------------
        # 1. TYPO YANG SUDAH DIKENAL
        # -------------------------------------------------

        if lower_word in typo_map:
            corrected = typo_map[lower_word]

            result.append(corrected)
            continue

        # -------------------------------------------------
        # 2. FUZZY MATCHING
        # -------------------------------------------------

        if len(lower_word) >= 4:

            matches = get_close_matches(
                lower_word,
                known_words.keys(),
                n=1,
                cutoff=0.82,
            )

            if matches:

                matched_word = matches[0]
                corrected = known_words[matched_word]

                result.append(corrected)
                continue

        # -------------------------------------------------
        # 3. KATA TIDAK DIKENAL
        # -------------------------------------------------

        result.append(word)

    return " ".join(result)

# =========================================================
# DETEKSI TOOL
# =========================================================

def detect_tool(text):
    text = text.strip()
    lower = normalize_typos(text.lower())

    # =========================================================
    # CARI SEMUA FILE
    # =========================================================

    if re.fullmatch(
        r"(cari|carikan|tampilkan|lihat|temukan)\s+"
        r"(?:semua|seluruh)\s+file",
        lower.strip(),
        re.IGNORECASE,
    ):
        return (
            "search",
            {
                "extensions": None,
                "folder": None,
                "name": None,
                "sort_by":"name",
                "reverse": False,
                "min_size": None,
                "max_size": None,
                "max_results": None,
            },
        )

    # =========================================================
    # SORTING
    # =========================================================

    sort_by = "name"
    reverse = False

    if re.search(
        r"(terbaru|paling baru|terkini|terakhir|baru)",
        lower,
    ):
        sort_by = "date"
        reverse = True

    elif re.search(
        r"(terlama|paling lama|tertua|lama)",
        lower,
    ):
        sort_by = "date"
        reverse = False

    # =====================================================
    # AUDIO PANJANG
    # =====================================================

    audio_match = re.search(
        r"(?:lebih dari|di atas|diatas|lebih panjang dari)\s*"
        r"(\d+)\s*menit",
        lower,
        re.IGNORECASE,
    )

    if audio_match and any(
        word in lower
        for word in ["mp3", "audio", "musik", "lagu", "suara"]
    ):
        minutes = int(audio_match.group(1))
        return ("long_audio", minutes)

    # =====================================================
    # INFORMASI FILE
    # =====================================================

    info_keywords = [
        "info file",
        "informasi file",
        "detail file",
        "ukuran file",
        "besar file",
        "size file",
        "file ini",
        "metadata file",
        "metadata",
    ]

    if any(keyword in lower for keyword in info_keywords):
        match = re.search(
            r"(?:file|tentang|untuk)\s+(.+)$",
            text,
            re.IGNORECASE,
        )

        if match:
            target = match.group(1).strip()

            target = re.sub(
                r"\s+(di|dalam|folder)\s+"
                r"(download|downloads|music|musik|ai)\s*$",
                "",
                target,
                flags=re.IGNORECASE,
            )

            return ("info", target.strip())

    # =====================================================
    # KATEGORI FILE
    # =====================================================

    categories = {
        "pdf": [".pdf"],
        "word": [".doc", ".docx"],
        "excel": [".xls", ".xlsx", ".csv"],
        "powerpoint": [".ppt", ".pptx"],
        "text": [".txt", ".md", ".rtf"],

        "dokumen": [
            ".pdf", ".doc", ".docx", ".odt",
            ".rtf", ".txt", ".md", ".csv", ".epub",
        ],

        "gambar": [
            ".jpg", ".jpeg", ".png", ".gif", ".webp",
            ".bmp", ".svg", ".heic", ".heif", ".avif",
            ".tiff", ".tif", ".ico",
        ],

        "image": [
            ".jpg", ".jpeg", ".png", ".gif", ".webp",
            ".bmp", ".svg", ".heic", ".heif", ".avif",
            ".tiff", ".tif", ".ico",
        ],

        "foto": [
            ".jpg", ".jpeg", ".png", ".webp",
            ".heic", ".heif", ".avif",
        ],

        "audio": [
            ".mp3", ".m4a", ".wav", ".flac", ".ogg",
            ".opus", ".aac", ".amr", ".alac",
        ],

        "musik": [
            ".mp3", ".m4a", ".wav", ".flac", ".ogg",
            ".opus", ".aac", ".amr", ".alac",
        ],

        "lagu": [
            ".mp3", ".m4a", ".wav", ".flac", ".ogg",
            ".opus", ".aac", ".amr", ".alac",
        ],

        "video": [
            ".mp4", ".mkv", ".avi", ".mov", ".webm",
            ".flv", ".m4v", ".3gp", ".ts",
        ],

        "zip": [".zip"],

        "arsip": [
            ".zip", ".rar", ".7z", ".tar",
            ".gz", ".bz2", ".xz",
        ],

        "python": [".py"],
        "php": [".php"],

        "javascript": [".js", ".jsx"],
        "typescript": [".ts", ".tsx"],

        "html": [".html", ".htm"],
        "css": [".css", ".scss", ".sass"],
        "java": [".java"],

        "c": [".c", ".h"],
        "cpp": [".cpp", ".hpp"],

        "kode": [
            ".py", ".php", ".js", ".jsx",
            ".ts", ".tsx", ".html", ".htm",
            ".css", ".scss", ".sass", ".java",
            ".cpp", ".hpp", ".c", ".h", ".cs",
            ".go", ".rs", ".rb", ".kt", ".swift",
            ".dart", ".json", ".xml", ".yaml",
            ".yml", ".sql", ".sh", ".bat", ".ps1",
        ],

        "apk": [".apk", ".xapk", ".apks"],
        "aplikasi": [".apk", ".xapk", ".apks"],

        "font": [
            ".ttf", ".otf", ".woff", ".woff2",
        ],

        "database": [
            ".db", ".sqlite", ".sqlite3", ".sql",
        ],

        "config": [
            ".ini", ".conf", ".cfg", ".env",
            ".toml", ".properties",
        ],

        "ebook": [
            ".epub", ".mobi", ".azw", ".azw3",
        ],

        "design": [
            ".psd", ".ai", ".xd", ".fig", ".sketch",
            ".blend", ".glb", ".gltf", ".obj", ".fbx",
        ],

        "disk": [".iso", ".img"],
    }

    # =====================================================
    # DETEKSI KATEGORI
    # =====================================================

    detected_extensions = None

    for category, category_extensions in sorted(
        categories.items(),
        key=lambda item: len(item[0]),
        reverse=True,
    ):
        pattern = rf"\b{re.escape(category)}\b"

        if re.search(pattern, lower):
            detected_extensions = category_extensions
            break

    # =====================================================
    # DETEKSI EKSTENSI LANGSUNG
    # =====================================================

    if detected_extensions is None:
        extension_match = re.search(
            r"\.(pdf|docx?|xlsx?|csv|pptx?|txt|md|rtf|odt|epub|"
            r"mp3|m4a|wav|flac|ogg|opus|aac|amr|"
            r"mp4|mkv|avi|mov|webm|flv|m4v|3gp|ts|"
            r"jpg|jpeg|png|gif|webp|bmp|svg|heic|heif|avif|"
            r"tiff?|ico|"
            r"zip|rar|7z|tar|gz|bz2|xz|"
            r"py|php|js|jsx|ts|tsx|html?|css|scss|sass|"
            r"java|cpp|hpp|c|h|cs|go|rs|rb|kt|swift|dart|"
            r"json|xml|yaml|yml|sql|sh|bat|ps1|"
            r"apk|xapk|apks|"
            r"ttf|otf|woff2?|"
            r"db|sqlite3?|"
            r"ini|conf|cfg|env|toml|properties|"
            r"mobi|azw3?|"
            r"psd|ai|xd|fig|sketch|blend|glb|gltf|obj|fbx|"
            r"iso|img)\b",
            lower,
        )

        if extension_match:
            detected_extensions = [
                "." + extension_match.group(1)
            ]

    # =====================================================
    # DETEKSI FOLDER
    # =====================================================

    folder = None

    folder_patterns = {
        "downloads": "Download",
        "download": "Download",
        "music": "Music",
        "musik": "Music",
        "ai": "AI",
    }

    for keyword, folder_name in folder_patterns.items():
        if re.search(
            rf"\b(?:folder\s+)?{re.escape(keyword)}\b",
            lower,
        ):
            folder = folder_name
            break

    # =====================================================
    # DETEKSI PERINTAH PENCARIAN
    # =====================================================

    search_words = [
        "cari",
        "carikan",
        "mencari",
        "temukan",
        "find",
        "search",
        "tampilkan",
        "tunjukkan",
        "urutkan",
        "urut",
        "sortir",
        "sorting",
    ]

    is_search_request = any(
        word in lower
        for word in search_words
    )

    # =====================================================
    # SMART SEARCH
    # =====================================================

    if is_search_request:

        # =================================================
        # DETEKSI NAMA FILE
        # =================================================

        name = None

        non_filename_phrases = [
            "terbesar",
            "terkecil",
            "terbesar ke terkecil",
            "terkecil ke terbesar",
            "paling besar",
            "paling kecil",
            "besar ke kecil",
            "kecil ke besar",
            "ukuran terbesar",
            "ukuran terkecil",
            "seluruh file",
            "semua file",
        ]

        condition_starters = [
            "yang",
            "diatas",
            "di atas",
            "dibawah",
            "di bawah",
            "lebih dari",
            "kurang dari",
            "minimal",
            "maksimal",
            "paling",
            "terbesar",
            "terkecil",
            "semua",
            "seluruh",
        ]

        # -------------------------------------------------
        # NAMA SETELAH "BERNAMA" / "NAMA"
        # -------------------------------------------------

        name_match = re.search(
            r"(?:bernama|nama)\s+(.+?)(?:\s+di\s+|\s+dalam\s+|$)",
            lower,
        )

        if name_match:
            candidate = name_match.group(1).strip()

            if candidate not in non_filename_phrases:
                name = candidate

        # -------------------------------------------------
        # NAMA SETELAH KATA "FILE"
        # -------------------------------------------------

        if detected_extensions is None and name is None:

            name_match = re.search(
                r"\bfile\s+(.+?)(?:\s+di\s+|\s+dalam\s+|$)",
                lower,
            )

            if name_match:
                candidate = name_match.group(1).strip()

                if candidate.startswith("yang "):
                    candidate = candidate[5:].strip()

                is_condition = any(
                    candidate.startswith(condition)
                    for condition in condition_starters
                )

                if not is_condition:
                    candidate = re.sub(
                        r"\b(seluruh|semua)\s+",
                        "",
                        candidate,
                    ).strip()

                    if candidate not in non_filename_phrases:
                        name = candidate

        # -------------------------------------------------
        # DETEKSI SORTING
        # -------------------------------------------------

        sort_by = "name"
        reverse = False

        if any(
            phrase in lower
            for phrase in [
                "terbesar",
                "paling besar",
                "besar ke kecil",
                "besar sampai kecil",
                "ukuran terbesar",
                "ukuran besar ke kecil",
            ]
        ):
            sort_by = "size"
            reverse = True

        elif any(
            phrase in lower
            for phrase in [
                "terkecil",
                "paling kecil",
                "kecil ke besar",
                "kecil sampai besar",
                "ukuran terkecil",
                "ukuran kecil ke besar",
            ]
        ):
            sort_by = "size"
            reverse = False

        # -------------------------------------------------
        # DETEKSI FILTER UKURAN
        # -------------------------------------------------

        size_condition = parse_size_condition(lower)

        min_size = size_condition.get("min_size")
        max_size = size_condition.get("max_size")

        # =================================================
        # SMART SEARCH RESULT
        # =================================================

        if (
            detected_extensions
            or name
            or folder
            or sort_by is not None
            or min_size is not None
            or max_size is not None
        ):
            return (
                "search",
                {
                    "extensions": detected_extensions,
                    "folder": folder,
                    "name": name,
                    "sort_by": sort_by,
                    "reverse": reverse,
                    "min_size": min_size,
                    "max_size": max_size,
                    "max_results": 50,
                },
            )

    # =====================================================
    # LIST FOLDER DOWNLOAD
    # =====================================================

    if (
        "download" in lower
        and any(
            word in lower
            for word in [
                "isi",
                "lihat",
                "daftar",
                "list",
            ]
        )
    ):
        return ("list", "Download")

    # =====================================================
    # LIST FOLDER MUSIC
    # =====================================================

    if (
        any(
            word in lower
            for word in ["music", "musik"]
        )
        and any(
            word in lower
            for word in [
                "isi",
                "lihat",
                "daftar",
                "list",
            ]
        )
    ):
        return ("list", "Music")

    # =====================================================
    # LIST FOLDER AI
    # =====================================================

    if (
        "folder ai" in lower
        and any(
            word in lower
            for word in [
                "isi",
                "lihat",
                "daftar",
                "list",
            ]
        )
    ):
        return ("list", "AI")

    return None


def execute_tool(tool):
    if not tool:
        return None

    action, argument = tool

    try:

        # =================================================
        # SMART SEARCH
        # =================================================

        if action == "search":

            if isinstance(argument, dict):
                return search_files(
                    extension=argument.get("extension"),
                    extensions=argument.get("extensions"),
                    name=argument.get("name"),
                    max_results=None,
                    folder=argument.get("folder"),
                    sort_by=argument.get("sort_by"),
                    reverse=argument.get("reverse", False),
                    min_size=argument.get("min_size"),
                    max_size=argument.get("max_size"),
                )

            # Kompatibilitas dengan format lama
            return search_files(
                extension=argument,
                max_results=None,
            )

        # =================================================
        # LIST FOLDER
        # =================================================

        if action == "list":
            return list_files(argument)

        # =================================================
        # AUDIO BERDASARKAN DURASI
        # =================================================

        if action == "long_audio":
         return search_audio_longer_than(
                minutes=argument,
                max_results=None,
            )

        # =================================================
        # INFO FILE
        # =================================================

        if action == "info":

            paths = find_files_by_name(
                argument,
                max_results=1,
            )

            if not paths:
                return None

            path = Path(paths[0])

            try:

                size = path.stat().st_size

                return [
                    {
                        "name": path.name,
                        "path": str(path),
                        "size": size,
                    }
                ]

            except (
                PermissionError,
                OSError,
            ):
                return None

        return None

    except Exception as e:

        return f"❌ Terjadi error saat menjalankan tool: {e}"

# =========================================================
# FORMAT HASIL TOOL
# =========================================================

def format_tool_result(
    result,
    start_index=1,
    total_count=None,
    page=None,
    total_pages=None,
):

    if total_count is not None and page is not None:
        start = start_index
        end = start + len(result) - 1

        if total_count > PAGE_SIZE:
            header = (
                f"📁 Ditemukan {total_count} file.\n\n"
                f"📄 Menampilkan file {start}–{end} dari {total_count} "
                f"(halaman {page + 1}/{total_pages}):"
            )
        else:
            header = f"📁 Ditemukan {total_count} file:"
    else:
        header = f"📁 Ditemukan {len(result)} file:"

    if not result:
        return "❌ Tidak ditemukan hasil yang sesuai."

    if isinstance(result, list):

        if not result:
            return "❌ Tidak ditemukan file yang sesuai."

        # Hasil pencarian file
        if isinstance(result[0], dict) and "path" in result[0]:

            lines = [
                f"📁 Ditemukan {len(result)} file:\n"
            ]

            from tools.filesystem import format_file_size

            for i, item in enumerate(result, start=start_index):

                name = item.get("name", "Tanpa nama")
                path = item.get("path", "-")
                size = item.get("size")

                if size is not None:
                    size_display = format_file_size(size)
                else:
                    size_display = "-"

                lines.append(
                    f"{i}. 📄 {name}\n"
                    f"   📦 Size : {size_display}\n"
                    f"   📂 Lokasi : {path}\n"
                )

            return "\n".join(lines)

        # Hasil audio berdasarkan durasi
        if isinstance(result[0], dict) and "duration" in result[0]:

            lines = [
                f"🎵 Ditemukan {len(result)} file audio:\n"
            ]

            for i, item in enumerate(result, start=start_index):

                name = item.get("name", "Tanpa nama")
                duration = item.get("duration", "-")
                path = item.get("path", "-")

                lines.append(
                    f"{i}. 🎧 {name}\n"
                    f"   ⏱️ Durasi : {duration}\n"
                    f"   📂 Lokasi : {path}\n"
                )

            return "\n".join(lines)

        lines = [
            f"📁 Ditemukan {len(result)} file:\n"
        ]

        for i, item in enumerate(result, 1):
            lines.append(f"{i}. {item}")

        return "\n".join(lines)

    if isinstance(result, str):
        return result

    return str(result)

def is_pagination_command(text):
    """
    Mengecek apakah input merupakan perintah pagination.
    """
    command = text.strip().lower()

    if command in {
        "lanjut",
        "next",
        "berikutnya",
        "lanjutkan",
    }:
        return "next"

    if command in {
        "kembali",
        "sebelumnya",
        "back",
    }:
        return  "previous"

    if command in {
        "awal",
        "pertama",
        "first",
    }:
        return "first"

    return None


def set_pagination_results(results):
    """
    Menyimpan hasil pencarian baru dan kembali ke halaman pertama.
    """
    pagination_state["results"] = results
    pagination_state["page"] = 0
    pagination_state["active"] = bool(results)


def get_current_page():
    """
    Mengambil hasil sesuai halaman aktif.
    """
    results = pagination_state["results"]
    page = pagination_state["page"]

    total = len(results)

    if total == 0:
        return [], 0, 0, 0

    total_pages = math.ceil(total / PAGE_SIZE)

    start = page * PAGE_SIZE
    end = min(start + PAGE_SIZE, total)

    return (
        results[start:end],
        start + 1,
        end,
        total_pages,
    )


def change_page(action):
    """
    Mengubah halaman pagination.
    """
    if not pagination_state["active"]:
        return False, "❌ Belum ada daftar yang bisa dilanjutkan."

    results = pagination_state["results"]

    if not results:
        return False, "❌ Tidak ada hasil pencarian."

    total_pages = math.ceil(len(results) / PAGE_SIZE)
    current_page = pagination_state["page"]

    if action == "next":

        if current_page >= total_pages - 1:
            return False, "ℹ️ Semua file sudah ditampilkan."

        pagination_state["page"] += 1

    elif action == "previous":

        if current_page <= 0:
            return False, "ℹ️ Kamu sudah berada di halaman pertama."

        pagination_state["page"] -= 1

    elif action == "first":
        pagination_state["page"] = 0

    return True, None

# =========================================================
# MAIN
# =========================================================

def main():

    if not MODEL.exists():
        print("❌ Model tidak ditemukan:")
        print(MODEL)
        return

    print()
    print("🤖 Ciko AI Agent")
    print("📦 Qwen3 1.7B Q4_K_M")
    print("📂 Filesystem tools: ON")
    print("🎵 Audio duration tools: ON")
    print("🧠 Context: 4096")
    print("⚙️ Threads: 4")
    print("📝 Output: 2048")
    print()
    print("Ketik 'exit' atau 'quit' untuk keluar.")
    print()

    while True:

        try:
            user_input = input("You > ").strip()

        except (KeyboardInterrupt, EOFError):
            print("\n👋 Ciko berhenti.")
            break

        if not user_input:
            continue

        if user_input.lower() in ["exit", "quit"]:
            print("👋 Sampai jumpa!")
            break

        # =========================================================
        # PAGINATION COMMAND
        # =========================================================

        pagination_command = is_pagination_command(user_input)

        if pagination_command:
            success, message = change_page(pagination_command)

            print()

            if not success:
                print(message)
                print()
                continue

            page_results, start_index, end_index, total_pages = get_current_page()

            total_count = len(pagination_state["results"])

            print(
                format_tool_result(
                    page_results,
                    start_index=start_index,
                    total_count=total_count,
                    page=pagination_state["page"],
                    total_pages=total_pages,
                )
            )

            print()

            if end_index < total_count:
                remaining = total_count - end_index
                print(
                    f'➡️ Masih ada {remaining} file berikutnya. '
                    f'Ketik "lanjut".'
                )
            else:
                print("✅ Semua file sudah ditampilkan.")

            print()
            continue

        # =========================================================
        # NORMAL TOOL DETECTION
        # =========================================================

        tool = detect_tool(user_input)

        if tool:
            result = execute_tool(tool)

            print()

            if isinstance(result, list) and result:

                set_pagination_results(result)

                page_results, start_index, end_index, total_pages = get_current_page()

                total_count = len(result)

                print(
                    format_tool_result(
                        page_results,
                        start_index=start_index,
                        total_count=total_count,
                        page=pagination_state["page"],
                        total_pages=total_pages,
                    )
                )

                print()

                if end_index < total_count:
                    remaining = total_count - end_index
                    print(
                        f'➡️ Masih ada {remaining} file berikutnya. '
                        f'Ketik "lanjut".'
                    )
                else:
                    print("✅ Semua file sudah ditampilkan.")

            else:
                print(format_tool_result(result))

            print()
            continue

        # =========================================================
        # CHAT NORMAL
        # =========================================================

        response = run_llama(user_input)

        print()
        print(f"Ciko > {response}")
        print()


if __name__ == "__main__":
    main()
