def detect_tool(text):
    text = text.strip()
    lower = normalize_typos(text.lower())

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

        sort_by = None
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
