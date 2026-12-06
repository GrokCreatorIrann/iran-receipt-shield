import asyncio
import io
import os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message

from sdk.python.receipt_shield import ReceiptShield

AUTHOR = "@Camaeal"
CHANNEL = "@GrokCreator"
BOT_MAKER = "@GrokCreatorBot"

bot = Bot(token=os.environ["TG_BOT_TOKEN"])
dp = Dispatcher()
rs = ReceiptShield(os.environ["RS_API_KEY"], os.getenv("RS_BASE_URL", "http://127.0.0.1:8000"))
active_invoices = {}


@dp.message(Command("pay"))
async def cmd_pay(message: Message):
    inv = await asyncio.to_thread(rs.create_invoice, 150000, message.from_user.id)
    active_invoices[message.from_user.id] = inv["invoice_id"]
    await message.answer(
        f"مبلغ دقیق: {inv['pay_amount']:,} تومان\n"
        f"شماره کارت: {inv.get('card_number') or inv['card_last4']}\n"
        f"عکس رسید را ارسال کنید."
    )


@dp.message(F.photo)
async def on_photo(message: Message):
    inv_id = active_invoices.get(message.from_user.id)
    if not inv_id:
        return
    buf = io.BytesIO()
    await bot.download(message.photo[-1], destination=buf)
    res = await asyncio.to_thread(rs.send_receipt, inv_id, buf.getvalue(), True)
    if res["decision"] == "approved":
        active_invoices.pop(message.from_user.id, None)
        await message.answer(f"تراکنش تایید شد | امتیاز اعتماد: {res.get('trust_score')}/100")
    elif res["decision"] == "review":
        await message.answer("رسید در صف بررسی دستی قرار گرفت.")
    else:
        await message.answer(f"رسید نامعتبر است: {', '.join(res.get('reasons', []))}")


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
