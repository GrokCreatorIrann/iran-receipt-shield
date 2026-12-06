import os
import telebot

from sdk.python.receipt_shield import ReceiptShield

AUTHOR = "@Camaeal"
CHANNEL = "@GrokCreator"
BOT_MAKER = "@GrokCreatorBot"

bot = telebot.TeleBot(os.environ["TG_BOT_TOKEN"])
rs = ReceiptShield(os.environ["RS_API_KEY"], os.getenv("RS_BASE_URL", "http://127.0.0.1:8000"))
active_invoices = {}


@bot.message_handler(commands=["pay"])
def start_payment(message):
    inv = rs.create_invoice(amount=100000, user_id=message.from_user.id)
    active_invoices[message.from_user.id] = inv["invoice_id"]
    card_txt = inv.get("card_number") or f"****-****-****-{inv['card_last4']}"
    bot.reply_to(
        message,
        f"مبلغ دقیق قابل واریز: {inv['pay_amount']:,} تومان\n"
        f"کارت مقصد ({inv.get('bank') or 'بانک'}): {card_txt}\n"
        f"پس از واریز، تصویر رسید را ارسال کنید.",
    )


@bot.message_handler(content_types=["photo"])
def handle_receipt(message):
    inv_id = active_invoices.get(message.from_user.id)
    if not inv_id:
        return
    file_info = bot.get_file(message.photo[-1].file_id)
    img_bytes = bot.download_file(file_info.file_path)
    res = rs.send_receipt(inv_id, img_bytes, wait=True)
    if res["decision"] == "approved":
        active_invoices.pop(message.from_user.id, None)
        bot.reply_to(message, f"پرداخت تایید شد. کد پیگیری: {res.get('tracking_no')}")
    elif res["decision"] == "review":
        bot.reply_to(message, "رسید برای بررسی ادمین ارسال شد.")
    else:
        bot.reply_to(message, f"رسید رد شد. دلیل: {', '.join(res.get('reasons', []))}")


if __name__ == "__main__":
    bot.infinity_polling()
