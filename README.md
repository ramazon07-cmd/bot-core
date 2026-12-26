# Bot asosi (restoran va o'quv markaz)

Bitta kod. Har bir mijoz uchun `configs/` ichida bitta JSON fayl bo'ladi.

**Mijoz uchun:** stol band qilish yoki sinov darsiga yozilish, menyu yoki kurslar, manzil.
**Admin uchun:** yangi ariza guruhga keladi, ✅/❌ bosiladi, mijozga javob avtomatik boradi.
**Eslatma:** tasdiqlangan bron yoki darsdan 2–3 soat oldin bot mijozga eslatadi.

## Ishga tushirish

1. Telegramda @BotFather → /newbot → token oling.
2. `.env.example` ni `.env` deb nusxalang va tokenni yozing. **Tokenni hech kimga yubormang.**
3. Ishga tushiring:
   ```
   python3 bot.py
   ```
   O'quv markaz versiyasi uchun `.env` ga `BOT_CONFIG=configs/education.json` qo'shing.
4. Admin guruh oching, botni guruhga qo'shing, guruhda `/id` yozing.
5. Chiqqan raqamni (masalan `-100123...`) config'dagi `admin_chat_id` ga yozing va botni qayta ishga tushiring.

## Yangi mijoz qo'shish

`configs/restaurant.json` dan nusxa oling va shularni almashtiring:
- `name`
- `items` (menyu yoki kurslar)
- `address`, `hours`, `location`
- `texts` ichidagi matnlar

Keyin `python3 test_logic.py` ni ishga tushiring: config'dagi xatolarni topadi.

## Tekshiruv

```
python3 test_logic.py
```

## Render'ga joylash (bepul demo)

`render.yaml` o'quv markaz demosini (`configs/education.json`) bitta bepul web servis qilib joylaydi.
Render'da bot polling emas, webhook orqali ishlaydi (`RENDER_EXTERNAL_URL` bo'lsa o'zi tanlaydi).

1. Kodni private GitHub repo'ga push qiling.
2. Render → **New → Blueprint** → repo'ni tanlang.
3. So'ralganda kiriting:
   - `EDU_BOT_TOKEN`: demo bot tokeni (@BotFather).
   - `ADMIN_CHAT_ID`: admin guruh raqami (guruhda `/id` yozib oling, masalan `-100...`).
4. Deploy tugagach `https://<servis>.onrender.com/healthz` → `ok`. Botga `/start` yozing.

**Bepul rejaning cheklovlari (demo uchun yetadi, mijoz uchun emas):**
- 15 daqiqa xabar kelmasa bot uxlaydi. Keyingi xabarga javob 1 daqiqagacha kechikadi.
- Uxlaganda disk tozalanadi: arizalar va eslatmalar yo'qoladi. Demoni bir o'tirishda ko'rsating.
- Pullik mijoz uchun: Render'ning pullik rejasi va Turso baza (`rbis-peermentoring-bot/db.py` dagidek).

## Xorijiy agentliklar uchun inglizcha demo

`render.yaml` yana ikkita bepul servis ochadi. Ikkalasi xalqaro telefon raqamini qabul qiladi va Kiyev vaqtida ishlaydi.

| Servis | Config | Token o'zgaruvchisi |
|---|---|---|
| `bot-core-demo-bistro` | `configs/demo-bistro-kyiv.json` (stol broni) | `DEMO_BISTRO_BOT_TOKEN` |
| `bot-core-demo-school` | `configs/demo-school-kyiv.json` (sinov darsi) | `DEMO_SCHOOL_BOT_TOKEN` |

Har biri uchun:
1. @BotFather → /newbot → yangi bot va token.
2. Admin guruh oching, botni qo'shing, guruhda `/id` yozing.
3. Render'da shu servisga token va `ADMIN_CHAT_ID` ni kiriting.

`restaurant-en.json` va `education-en.json` xorijga mos emas: ular faqat +998 raqamni qabul qiladi.
Boshqa davlat uchun config'dan nusxa olib, `timezone`, manzil va narxlarni almashtiring.

**Diqqat:** bitta token bilan bot faqat bitta joyda ishlaydi. Render'dagi botning tokeni bilan Mac'da
`python3 bot.py` ishga tushirsangiz, webhook o'chadi va Render'dagi bot javob bermay qoladi. Render'ni
qayta ishga tushirsangiz (Manual Deploy → Restart) webhook qaytadi.
