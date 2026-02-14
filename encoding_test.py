# -*- coding: utf-8 -*-
print("Тест кодировки: русский текст")
with open('config.py', 'r', encoding='utf-8') as f:
    content = f.read()
    print("Файл config.py прочитан успешно")