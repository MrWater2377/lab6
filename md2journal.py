#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
md2journal.py — превращает README.md (журнал ЛР 6 «Квант-6») в journal_<номер>.json.

Этот JSON принимает кнопка «Восстановить из файла» в журнале задачника (work.html);
после неё остаётся нажать «Скачать журнал для сдачи» — и получится тот же файл,
что и при заполнении журнала руками.

    python md2journal.py                      # README.md -> journal_<номер>.json
    python md2journal.py путь/к/README.md
    python md2journal.py README.md -o out.json

Картинки (экран картриджа, график кучи) подхватываются из ссылки вида
![](out/screen_22КИ213.png) или ![[screen_22КИ213.png]]; если ссылки нет,
скрипт ищет out/screen_<картридж>.png и out/heap_<картридж>.png сам.
Большие картинки сжимаются так же, как в журнале (нужен Pillow: pip install pillow).
"""

import argparse
import base64
import io
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------- описание журнала

FRONT = {"картридж": "cart", "студент": "name", "группа": "group"}

# подпись пункта списка "- Подпись: значение" -> ключ журнала
BULLETS = {
    "Ёмкость кучи": "c1heap",
    "Глобальных переменных": "c1glob",
    "Точка входа": "c1entry",
    "Строк в пуле": "c1nstr",
    "Длина кода, байт": "c1clen",
    "КОД-1": "code1",
    "КОД-2": "code2",
    "Послание инженера": "msg",
    "Нативный Python, та же задача, с": "c7native",
}

# ключ таблицы -> названия столбцов
TABLES = {
    "log": ["Дата", "Что сделано, что сломалось, как нашлось"],
    "funcs": ["Адрес", "Ваше название", "Что делает (одна фраза)"],
    "bench": ["Версия", "Что изменили", "Время, с", "КВАНТ-ИНДЕКС"],
    "ai": ["Дата", "О чём спросили", "Что ответил ИИ", "Что проверили или поняли сами"],
}
for _n in (1, 2, 3):
    TABLES[f"x{_n}t"] = ["№ ASSERT", "a", "b", "ожидается"]
    TABLES[f"x{_n}h"] = ["Гипотеза", "Результат проверки"]

# таблицы, стоящие прямо под заголовком второго уровня
SECTION_TABLES = {"Ход работы": "log", "Помощь ИИ": "ai"}

# начало заголовка -> (вид поля, ключ); {x} подставляется из подзаголовка X1/X2/X3
HEADINGS = [
    ("Что было непонятно", "text", "c1note"),
    ("Функции вашего картриджа", "table", "funcs"),
    ("Что общего у dis.dis", "text", "c3dis"),
    ("Наиболее показательная ошибка", "text", "c3bug"),
    ("Что нарисовал ваш картридж", "image", "c4img"),
    ("Что на картинке", "text", "c4desc"),
    ("На каком ASSERT", "text", "c4assert"),
    ("Тесты из листинга", "table", "x{x}t"),
    ("Гипотезы по порядку", "table", "x{x}h"),
    ("Итог:", "text", "x{x}res"),
    ("Свой пример", "text", "x{x}ex"),
    ("График кучи", "image", "c6img"),
    ("Объяснение графика", "text", "c6expl"),
    ("Эксперимент с gc", "text", "c6exp"),
    ("Версии машины", "table", "bench"),
    ("Во сколько раз", "text", "c7why"),
]

# заголовки-контейнеры: под ними лежат пункты списка "- Подпись: значение"
CONTAINERS = ("Поля вашего картриджа", "КОД-1", "КОД-2", "Сравнение с нативным")

IMAGE_PREFIX = {"c4img": "screen", "c6img": "heap"}

# что не требуется заполнять (в отчёте не считается пустым)
OPTIONAL = {"log", "ai", "bench", "c7native", "c7why"}

TIP_RE = re.compile(r"^\s*>\s*\[!TIP\]", re.I)
IMG_RE = re.compile(
    r"!\[\[([^\]|]+)(?:\|[^\]]*)?\]\]|!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"
)
SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")

warnings, notes = [], []


# ---------------------------------------------------------------- чистка текста

def plain(text):
    """В журнале всё хранится простым текстом, поэтому разметку снимаем."""
    text = "\n".join(l for l in text.split("\n") if not l.lstrip().startswith("```"))
    text = re.sub(r"`([^`\n]+)`", r"\1", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r"\1 (\2)", text)
    return text.strip()


def drop_tips(lines):
    out, skip = [], False
    for ln in lines:
        if TIP_RE.match(ln):
            skip = True
            continue
        if skip and ln.lstrip().startswith(">"):
            continue
        skip = False
        out.append(ln)
    return out


# ---------------------------------------------------------------- таблицы

def split_row(ln):
    ln = ln.strip()
    if ln.startswith("|"):
        ln = ln[1:]
    if ln.endswith("|") and not ln.endswith("\\|"):
        ln = ln[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", ln)]


def clean_cell(c):
    c = re.sub(r"<br\s*/?>", "\n", c, flags=re.I).replace("\\|", "|")
    return plain(c)


def parse_table(key, lines):
    cols = TABLES[key]
    rows = [l.strip() for l in lines if l.strip().startswith("|")]
    if not rows:
        return None
    header = [clean_cell(c) for c in split_row(rows[0])]
    if header != cols:
        warnings.append(f"таблица «{key}»: заголовок {header} не совпадает с ожидаемым {cols}")
    out = []
    for ln in rows[1:]:
        if SEP_RE.match(ln):
            continue
        cells = [clean_cell(c) for c in split_row(ln)]
        if len(cells) != len(cols):
            warnings.append(f"таблица «{key}»: в строке {len(cells)} ячеек вместо {len(cols)}: {ln[:60]}")
            cells = (cells + [""] * len(cols))[: len(cols)]
        if any(cells):
            out.append(cells)
    return out or [[""] * len(cols)]


# ---------------------------------------------------------------- картинки

def find_image(body, base, key, cart):
    path = None
    for ln in body:
        m = IMG_RE.search(ln)
        if m:
            raw = unquote(m.group(1) or m.group(2))
            name = Path(raw).name
            for cand in (base / raw, base / "out" / name):
                if cand.is_file():
                    path = cand
                    break
            else:
                found = next(base.rglob(name), None)
                if found and found.is_file():
                    path = found
            if not path:
                warnings.append(f"картинка «{raw}» не найдена (раздел {key})")
            break
    if not path and cart:
        cand = base / "out" / f"{IMAGE_PREFIX[key]}_{cart}.png"
        if cand.is_file():
            path = cand
    return path


def data_url(p):
    raw = p.read_bytes()
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
            ".webp": "image/webp"}.get(p.suffix.lower(), "image/png")
    big = len(raw) > 350000
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        if big or im.width > 1400:
            sc = min(1, 1400 / im.width)
            size = (round(im.width * sc), round(im.height * sc))
            rgba = im.convert("RGBA").resize(size, Image.LANCZOS)
            bg = Image.new("RGB", size, "white")
            bg.paste(rgba, mask=rgba.split()[3])
            buf = io.BytesIO()
            bg.save(buf, "JPEG", quality=85)
            raw, mime = buf.getvalue(), "image/jpeg"
    except ImportError:
        if big:
            warnings.append(f"{p.name}: файл больше 350 КБ, а Pillow не установлен "
                            "(pip install pillow) — журнал может не сохраниться в браузере")
    except Exception as e:
        warnings.append(f"{p.name}: не удалось обработать картинку ({e}), вставлена как есть")
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


# ---------------------------------------------------------------- разбор README

def parse(md, base):
    text = md.replace("\r\n", "\n")
    v, t, img = {}, {}, {}

    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    if m:
        for ln in m.group(1).split("\n"):
            k, _, val = ln.partition(":")
            if k.strip().lower() in FRONT:
                v[FRONT[k.strip().lower()]] = val.strip().strip("\"'")
        text = text[m.end():]
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)

    # режем на блоки по заголовкам (заголовки внутри ``` не считаем)
    blocks, fence, cur = [], False, [0, "", []]
    for ln in text.split("\n"):
        if ln.lstrip().startswith("```"):
            fence = not fence
        mh = None if fence else re.match(r"^(#{1,6})\s+(.+?)\s*$", ln)
        if mh:
            blocks.append(cur)
            cur = [len(mh.group(1)), re.sub(r"\s+", " ", mh.group(2)), []]
        else:
            cur[2].append(ln)
    blocks.append(cur)

    cart = v.get("cart", "")
    state = {"x": None, "field": None}

    def scan_bullets(body):
        for ln in body:
            mb = re.match(r"^\s*[-*+]\s+([^:]+?)\s*:\s*(.*)$", ln.replace("**", ""))
            if mb and mb.group(1).strip() in BULLETS and mb.group(2).strip():
                v[BULLETS[mb.group(1).strip()]] = plain(mb.group(2))

    def finish():
        f = state["field"]
        if not f:
            return
        kind, key, _, body = f
        body = drop_tips(body)
        if kind == "text":
            val = plain("\n".join(body))
            if val:
                v[key] = val
        elif kind == "table":
            rows = parse_table(key, body)
            if rows:
                t[key] = rows
        elif kind == "image":
            p = find_image(body, base, key, cart)
            if p:
                img[key] = data_url(p)
        state["field"] = None

    for level, title, body in blocks:
        if level <= 1:
            continue
        f = state["field"]
        if f and level > f[2]:                      # подзаголовок внутри ответа
            f[3].append("#" * level + " " + title)
            f[3].extend(body)
            continue
        finish()
        if level == 2:
            state["x"] = None
            if title in SECTION_TABLES:
                state["field"] = ["table", SECTION_TABLES[title], 2, list(body)]
            elif re.match(r"^\d\.", title):
                scan_bullets(body)
            else:
                notes.append(f"раздел «{title}» не относится к журналу, пропущен")
            continue
        mx = re.fullmatch(r"X([123])", title)
        if mx:
            state["x"] = mx.group(1)
            continue
        if title.startswith(CONTAINERS):
            scan_bullets(body)
            continue
        for prefix, kind, key in HEADINGS:
            if title.startswith(prefix):
                if "{x}" in key:
                    if not state["x"]:
                        warnings.append(f"«{title}» стоит вне подраздела X1/X2/X3, пропущено")
                        break
                    key = key.format(x=state["x"])
                state["field"] = [kind, key, level, list(body)]
                break
        else:
            warnings.append(f"заголовок «{title}» не распознан, текст под ним в журнал не попадёт")
    finish()
    return v, t, img


def labels():
    """Ключ -> подпись для отчёта о пустых полях."""
    out = {k: lab for lab, k in BULLETS.items()}
    for prefix, kind, key in HEADINGS:
        if kind == "text":
            if "{x}" in key:
                for n in (1, 2, 3):
                    out[key.format(x=n)] = f"X{n}: {prefix}"
            else:
                out[key] = prefix
    return {k: v.rstrip(":") for k, v in out.items()}


def main():
    ap = argparse.ArgumentParser(description="README.md -> journal_<номер>.json")
    ap.add_argument("md", nargs="?", default="README.md")
    ap.add_argument("-o", "--out")
    a = ap.parse_args()

    src = Path(a.md)
    if not src.is_file():
        sys.exit(f"Не найден файл {src}")
    base = src.resolve().parent
    v, t, img = parse(src.read_text(encoding="utf-8-sig"), base)

    if not v.get("cart"):
        warnings.append("в шапке не указан номер картриджа (картридж:)")

    cart_safe = re.sub(r"[^0-9A-Za-zА-Яа-яЁё_-]", "", v.get("cart", "")) or "без_номера"
    out = Path(a.out) if a.out else base / f"journal_{cart_safe}.json"
    data = {"v": v, "t": t, "img": img, "upd": int(time.time() * 1000)}
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    lab = labels()
    empty = [lab[k] for k in lab if k not in v and k not in OPTIONAL and k != "name" and k != "group"]
    names = {"c4img": "картинка: экран картриджа (глава 4)", "c6img": "картинка: график кучи (глава 6)"}
    empty += [names[k] for k in IMAGE_PREFIX if k not in img]
    for k in ("name", "group"):
        if not v.get(k):
            empty.append({"name": "студент", "group": "группа"}[k])

    print(f"Готово: {out}")
    print(f"Текстовых полей заполнено: {sum(1 for k in v if k in lab)} из {len(lab)}, "
          f"таблиц со строками: {sum(1 for k, r in t.items() if any(any(x) for x in r))}, "
          f"картинок: {len(img)}")
    if empty:
        print("Пока пусто:")
        for e in empty:
            print("  -", e)
    for n in notes:
        print("i", n)
    for w in warnings:
        print("!", w)
    print("Дальше: журнал в задачнике -> «Восстановить из файла» -> этот JSON -> «Скачать журнал для сдачи».")


if __name__ == "__main__":
    main()
