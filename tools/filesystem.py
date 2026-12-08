from pathlib import Path
import os
import subprocess


STORAGE = Path.home() / "storage" / "shared"
AI_FOLDER = STORAGE / "AI"


def list_files(path="."):
    target = (STORAGE / path).resolve()

    if not target.exists():
        return f"Folder tidak ditemukan: {path}"

    if not target.is_dir():
        return f"Bukan folder: {path}"

    results = []

    try:
        for item in target.iterdir():
            kind = "DIR " if item.is_dir() else "FILE"
            results.append(f"{kind} {item.name}")

    except PermissionError:
        return f"Tidak memiliki izin membaca folder: {path}"

    if not results:
        return "Folder kosong."

    return "\n".join(sorted(results, key=str.lower))

def search_files(
    extension=None,
    name=None,
    max_results=50,
    folder=None,
    extensions=None,
    sort_by="name",
    reverse=False,
    min_size=None,
    max_size=None,
):

    """
    Smart file search.

    Bisa filter:
    - extension / extensions
    - nama
    - folder
    - ukuran minimum
    - ukuran maksimum

    Bisa sorting:
    - size
    - name
    """

    results = []

    # =========================================================
    # NORMALISASI EKSTENSI
    # =========================================================

    allowed_extensions = set()

    if extension:
        if isinstance(extension, str):
            extension = extension.lower().strip()

            if not extension.startswith("."):
                extension = "." + extension

            allowed_extensions.add(extension)

    if extensions:
        for ext in extensions:
            ext = ext.lower().strip()

            if not ext.startswith("."):
                ext = "." + ext

            allowed_extensions.add(ext)

    # =========================================================
    # TENTUKAN FOLDER
    # =========================================================

    if folder:
        search_root = STORAGE / folder
    else:
        search_root = STORAGE

    if not search_root.is_dir():
        return []

    # =========================================================
    # SCAN FILE
    # =========================================================

    for root, dirs, files in os.walk(search_root):

        dirs[:] = [
            d for d in dirs
            if d not in {
                "data",
                "obb",
                ".thumbnails",
                ".cache",
            }
        ]

        for filename in files:

            path = Path(root) / filename

            # -------------------------------------------------
            # FILTER EKSTENSI
            # -------------------------------------------------

            if allowed_extensions:
                if path.suffix.lower() not in allowed_extensions:
                    continue

            # -------------------------------------------------
            # FILTER NAMA
            # -------------------------------------------------

            if name:
                if name.lower() not in filename.lower():
                    continue

            # -------------------------------------------------
            # AMBIL UKURAN
            # -------------------------------------------------

            try:
              stat = path.stat()
              size = stat.st_size
              mtime = stat.st_mtime
            except (PermissionError, OSError):
                    continue

            # -------------------------------------------------
            # FILTER UKURAN MINIMUM
            # -------------------------------------------------

            if min_size is not None:
                if size <= min_size:
                    continue

            # -------------------------------------------------
            # FILTER UKURAN MAKSIMUM
            # -------------------------------------------------

            if max_size is not None:
                if size >= max_size:
                    continue

            # -------------------------------------------------
            # SIMPAN HASIL
            # -------------------------------------------------

            results.append({
                "name": filename,
                "path": str(path),
                "size": size,
		"mtime": mtime,
            })

    # =========================================================
    # SORTING
    # =========================================================

    if sort_by == "size":
       results.sort(
            key=lambda item: item["size"],
            reverse=reverse,
    )

    elif sort_by == "name":
         results.sort(
              key=lambda item: item["name"].lower(),
              reverse=reverse,
    )

    elif sort_by in {"date", "mtime", "modified"}:
         results.sort(
              key=lambda item: item["mtime"],
              reverse=reverse,
    )

    # =========================================================
    # BATASI HASIL SETELAH SORTING
    # =========================================================

    if max_results is None:
       return results

    return results[:max_results]

def find_files_by_name(name, max_results=20):
    """
    Mencari file berdasarkan nama secara case-insensitive.
    Mengembalikan maksimal max_results path file.
    """

    target_name = name.strip().lower()

    if not target_name:
        return []

    results = []

    # Coba lokasi langsung terlebih dahulu.
    possible_paths = [
        Path(name),
        STORAGE / name,
    ]

    for path in possible_paths:
        try:
            if path.is_file():
                return [str(path.resolve())]
        except (PermissionError, OSError):
            pass

    # Pencarian ke storage.
    for root, dirs, files in os.walk(STORAGE):

        # Jangan masuk ke folder yang tidak perlu.
        dirs[:] = [
            d for d in dirs
            if d not in {
                "data",
                "obb",
                ".thumbnails",
                ".cache",
            }
        ]

        for filename in files:

            # Case-insensitive
            if filename.lower() != target_name:
                continue

            full_path = os.path.join(root, filename)

            try:
                if os.path.isfile(full_path):
                    results.append(full_path)

                    if len(results) >= max_results:
                        return results

            except (PermissionError, OSError):
                continue

    return results


def file_info(path):
    """
    Menampilkan informasi dasar file.
    """

    target = Path(path)

    if not target.is_absolute():
        target = STORAGE / path

    try:
        target = target.resolve()

        if not target.exists():
            return f"File tidak ditemukan: {path}"

        if not target.is_file():
            return f"Bukan file: {path}"

        stat = target.stat()
        size = stat.st_size

        if size < 1024:
            size_text = f"{size} B"

        elif size < 1024 ** 2:
            size_text = f"{size / 1024:.2f} KB"

        elif size < 1024 ** 3:
            size_text = f"{size / (1024 ** 2):.2f} MB"

        else:
            size_text = f"{size / (1024 ** 3):.2f} GB"

        return (
            f"Nama     : {target.name}\n"
            f"Path     : {target}\n"
            f"Ukuran   : {size_text}\n"
            f"Ekstensi : {target.suffix or '-'}"
        )

    except PermissionError:
        return f"Tidak memiliki izin membaca file: {path}"

    except OSError as e:
        return f"Gagal membaca file: {e}"


def media_info(path):
    """
    Membaca metadata media menggunakan ffprobe.
    """

    target = Path(path)

    if not target.is_absolute():
        target = STORAGE / path

    try:
        target = target.resolve()

        if not target.exists():
            return f"File tidak ditemukan: {target}"

        if not target.is_file():
            return f"Bukan file: {target}"

    except (PermissionError, OSError) as e:
        return f"Gagal mengakses file: {e}"

    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=filename,duration,size,format_name",
        "-of",
        "default=noprint_wrappers=1",
        str(target),
    ]

    try:
        result = subprocess.run(
            command,
            text=True,
            capture_output=True,
            timeout=15,
        )

        if result.returncode != 0:
            return (
                "Gagal membaca informasi media.\n"
                + result.stderr.strip()
            )

        return result.stdout.strip()

    except FileNotFoundError:
        return (
            "ffprobe tidak ditemukan. "
            "Pastikan ffmpeg sudah terinstall."
        )

    except subprocess.TimeoutExpired:
        return "ffprobe terlalu lama membaca file."

    except Exception as e:
        return f"Error media_info: {e}"

def format_file_size(size):
    """
    Mengubah ukuran byte menjadi format yang mudah dibaca.
    """

    units = [
        "B",
        "KB",
        "MB",
        "GB",
        "TB",
    ]

    size = float(size)

    for unit in units:

        if size < 1024:
            if unit == "B":
                return f"{int(size)} B"

            return f"{size:.2f} {unit}"

        size /= 1024

    return f"{size:.2f} PB"


def search_audio_longer_than(minutes, max_results=50, folder="Download"):
    """
    Mencari file audio dengan durasi lebih dari jumlah menit
    pada folder tertentu.
    """

    results = []

    extensions = {
        ".mp3",
        ".m4a",
        ".wav",
        ".flac",
        ".ogg",
        ".opus",
        ".aac",
    }

    minimum_seconds = minutes * 60

    # Default: langsung ke folder Download.
    search_root = STORAGE / folder

    if not search_root.is_dir():
        return f"❌ Folder tidak ditemukan: {search_root}"

    for root, dirs, files in os.walk(search_root):

        # Abaikan folder yang tidak diperlukan.
        dirs[:] = [
            d for d in dirs
            if d not in {
                ".thumbnails",
                ".cache",
            }
        ]

        for filename in files:

            path = os.path.join(root, filename)

            # Hanya file audio yang didukung.
            if Path(filename).suffix.lower() not in extensions:
                continue

            try:
                command = [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    path,
                ]

                result = subprocess.run(
                    command,
                    text=True,
                    capture_output=True,
                    timeout=5,
                )

                if result.returncode != 0:
                    continue

                duration_text = result.stdout.strip()

                if not duration_text:
                    continue

                duration = float(duration_text)

                if duration > minimum_seconds:

                    total_seconds = int(duration)

                    hours = total_seconds // 3600
                    mins = (total_seconds % 3600) // 60
                    secs = total_seconds % 60

                    if hours > 0:
                        duration_display = (
                            f"{hours}:{mins:02d}:{secs:02d}"
                        )
                    else:
                        duration_display = (
                            f"{mins}:{secs:02d}"
                        )

                    results.append({
                        "name": filename,
                        "path": path,
                        "size": os.path.getsize(path),
                        "duration": duration_display,
                    })

                    if max_results is not None and len(results) >= max_results:
                        return results

            except (
                subprocess.TimeoutExpired,
                ValueError,
                OSError,
                PermissionError,
            ):
                continue

    return results
