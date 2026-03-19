import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

# Загрузить .env, если есть
load_dotenv()

YANDEX_API_BASE = "https://cloud-api.yandex.net/v1/disk/resources"
CATAAS_BASE = "https://cataas.com/cat/says"


def sanitize_filename(name: str, max_len: int = 100) -> str:
    """Сделать имя файла безопасным: убрать слэши и лишние пробелы, ограничить длину."""
    name = name.strip()
    # заменить пробелы на подчёрки
    name = re.sub(r"\s+", "_", name)
    # убрать символы, запрещённые в именах путей
    name = re.sub(r"[\\/:*?\"<>|]", "", name)
    if not name:
        name = "cat"
    if len(name) > max_len:
        name = name[:max_len]
    return name


def get_image_bytes(text: str, size: int = 200, timeout: int = 15) -> (bytes, str):
    """Запрос картинки с cataas и возврат её байтов и расширения файла."""
    q = quote(text, safe='')
    url = f"{CATAAS_BASE}/{q}?size={size}"
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "image/jpeg")
    if "png" in content_type:
        ext = ".png"
    elif "gif" in content_type:
        ext = ".gif"
    else:
        ext = ".jpg"
    return resp.content, ext


def get_upload_href(token: str, disk_path: str) -> str:
    """Запросить ссылку для загрузки (PUT) файлов на Яндекс.Диск."""
    url = f"{YANDEX_API_BASE}/upload"
    headers = {"Authorization": f"OAuth {token}"}
    params = {"path": disk_path, "overwrite": "true"}
    r = requests.get(url, headers=headers, params=params)
    r.raise_for_status()
    return r.json()["href"]


def upload_to_yadisk(token: str, disk_path: str, data: bytes) -> None:
    href = get_upload_href(token, disk_path)
    # Сделаем PUT
    r = requests.put(href, data=data)
    r.raise_for_status()


def get_file_info(token: str, disk_path: str) -> dict:
    url = f"{YANDEX_API_BASE}"
    headers = {"Authorization": f"OAuth {token}"}
    params = {"path": disk_path}
    r = requests.get(url, headers=headers, params=params)
    r.raise_for_status()
    return r.json()


def main():
    p = argparse.ArgumentParser(description="Backup cat images from cataas.com to Yandex.Disk")
    p.add_argument("--text", help="Text to put on the cat image")
    p.add_argument("--token", help="Yandex.Disk OAuth token (if absent, taken from env YANDEX_TOKEN)")
    p.add_argument("--group", default="NETOLOGY_GROUP_NAME", help="Folder name on Yandex.Disk (replace with your Netology group)")
    p.add_argument("--count", type=int, default=1, help="How many images to create")
    args = p.parse_args()

    text = args.text
    token = args.token or os.getenv("YANDEX_TOKEN")
    group = args.group

    if not text:
        text = input("Введите текст для картинки: ").strip()
    if not token:
        token = input("Введите OAuth-token Яндекс.Диска (не публикуйте в GitHub): ").strip()

    if not text:
        print("Требуется текст для картинки. Выход.")
        sys.exit(1)

    report = []

    for i in range(args.count):
        text_i = text if args.count == 1 else f"{text} {i+1}"
        try:
            img_bytes, ext = get_image_bytes(text_i)
        except Exception as e:
            print(f"Ошибка при получении картинки для '{text_i}': {e}")
            continue

        safe_name = sanitize_filename(text_i)
        filename = f"{safe_name}{ext}"
        disk_path = f"/{group}/{filename}"

        try:
            upload_to_yadisk(token, disk_path, img_bytes)
        except Exception as e:
            print(f"Ошибка загрузки файла {filename} на Я.Диск: {e}")
            continue

        try:
            info = get_file_info(token, disk_path)
            size = info.get('size', len(img_bytes))
        except Exception:
            size = len(img_bytes)

        report.append({
            "filename": filename,
            "size": size,
            "path": disk_path,
        })

        print(f"Загружено: {disk_path} ({size} bytes)")

    # сохранить локальный json-файл
    out_path = Path("upload_report.json")
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"Отчёт сохранён в {out_path.resolve()}")


if __name__ == '__main__':
    main()
