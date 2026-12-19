# BotFather: copy-paste qadamlar (restoran namunasi)

## 1. Bot yaratish
@BotFather ga yozing:
```
/newbot
```
Nom so'raydi:
```
Namuna Restoran
```
Username so'raydi (oxiri `bot` bilan tugashi shart):
```
namuna_restoran_bot
```
Band bo'lsa, shulardan birini yozing: `restoran_namuna_bot`, `rz_restoran_bot`, `ramazon_restoran_bot`

BotFather token beradi (`123456:ABC...`). **Tokenni hech kimga yubormang.** `bot-core/.env` fayliga yozing:
```
BOT_TOKEN=shu_yerga_token
```

## 2. Bot ma'lumotlari
```
/setdescription
```
Botni tanlang va yuboring:
```
Stol band qilish, menyu va manzil. Bron 1 daqiqada, administrator tez orada tasdiqlaydi.
```
```
/setabouttext
```
```
Restoran uchun bron boti
```
```
/setcommands
```
```
start - Bosh menyu
cancel - Bekor qilish
```

## 3. Admin guruh
1. Telegramda yangi guruh oching. Nomi:
   ```
   Namuna Restoran | Arizalar
   ```
2. Guruhga `@namuna_restoran_bot` ni qo'shing.
3. Botni ishga tushiring (`python3 bot.py`) va guruhga yozing:
   ```
   /id@namuna_restoran_bot
   ```
4. Bot `chat_id: -100...` deb javob beradi. Shu raqamni `configs/restaurant.json` dagi `admin_chat_id` ga qo'ying va botni qayta ishga tushiring.

## 4. Sinov
O'zingiz botga `/start` yozing, stol band qiling, guruhda ✅ bosing. Sizga "Broningiz tasdiqlandi" xabari kelishi kerak.

---

# O'quv markaz boti (ikkinchi bot)

## 1. Bot yaratish
@BotFather ga:
```
/newbot
```
Nom:
```
Namuna O'quv Markazi
```
Username:
```
namuna_oquv_markaz_bot
```
Band bo'lsa: `oquv_markaz_namuna_bot` yoki `ramazon_edu_bot`

Tokenni `bot-core/.env` ga **yangi qator** qilib yozing (restoran tokeniga tegmang):
```
EDU_BOT_TOKEN=shu_yerga_token
```

## 2. Bot ma'lumotlari
```
/setdescription
```
```
Bepul sinov darsiga yozilish, kurslar va manzil. Ariza 1 daqiqada, administrator tez orada bog'lanadi.
```
```
/setabouttext
```
```
O'quv markaz uchun ro'yxatdan o'tish boti
```
```
/setcommands
```
```
start - Bosh menyu
cancel - Bekor qilish
```

## 3. Admin guruh
Guruh nomi:
```
Namuna O'quv Markazi | Arizalar
```
Botni qo'shing (Admin Rights **o'chiq**), keyin guruhda:
```
/id@namuna_oquv_markaz_bot
```

## 4. Ishga tushirish (restoran boti bilan bir vaqtda, alohida terminalda)
```
BOT_CONFIG=configs/education.json python3 bot.py
```
