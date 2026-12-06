<?php

require_once __DIR__ . '/../ReceiptShield.php';

$botToken = getenv('TG_BOT_TOKEN') ?: '';
$rsKey = getenv('RS_API_KEY') ?: '';
$rsUrl = getenv('RS_BASE_URL') ?: 'https://your-domain.ir';

$rs = new ReceiptShield($rsKey, $rsUrl);
$update = json_decode(file_get_contents('php://input'), true);
if (!is_array($update) || !isset($update['message'])) {
    exit;
}

$msg = $update['message'];
$chatId = $msg['chat']['id'];

function tgRequest(string $token, string $method, array $params = []): array
{
    $ch = curl_init("https://api.telegram.org/bot{$token}/{$method}");
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => $params,
        CURLOPT_TIMEOUT => 20,
    ]);
    $res = curl_exec($ch);
    curl_close($ch);
    return json_decode($res ?: '{}', true) ?: [];
}

if (isset($msg['text']) && $msg['text'] === '/pay') {
    $inv = $rs->createInvoice(100000, $chatId);
    file_put_contents(sys_get_temp_dir() . "/inv_{$chatId}.txt", $inv['invoice_id']);
    $card = $inv['card_number'] ?: ('****-****-****-' . $inv['card_last4']);
    tgRequest($botToken, 'sendMessage', [
        'chat_id' => $chatId,
        'text' => "مبلغ دقیق: {$inv['pay_amount']} تومان\nکارت: {$card}\nعکس رسید را ارسال کنید.",
    ]);
    exit;
}

if (isset($msg['photo'])) {
    $stateFile = sys_get_temp_dir() . "/inv_{$chatId}.txt";
    if (!file_exists($stateFile)) {
        exit;
    }
    $invoiceId = trim(file_get_contents($stateFile));
    $photo = end($msg['photo']);
    $fileInfo = tgRequest($botToken, 'getFile', ['file_id' => $photo['file_id']]);
    $filePath = $fileInfo['result']['file_path'] ?? '';
    if (!$filePath) {
        exit;
    }
    $imgData = file_get_contents("https://api.telegram.org/file/bot{$botToken}/{$filePath}");
    $tmp = tempnam(sys_get_temp_dir(), 'rcp_');
    file_put_contents($tmp, $imgData);
    try {
        $res = $rs->sendReceipt($invoiceId, $tmp, true);
        if (($res['decision'] ?? '') === 'approved') {
            @unlink($stateFile);
            $text = 'پرداخت تایید شد. کد پیگیری: ' . ($res['tracking_no'] ?? '-');
        } elseif (($res['decision'] ?? '') === 'review') {
            $text = 'رسید جهت بررسی دستی ارسال شد.';
        } else {
            $text = 'رسید رد شد: ' . implode(', ', $res['reasons'] ?? []);
        }
        tgRequest($botToken, 'sendMessage', ['chat_id' => $chatId, 'text' => $text]);
    } finally {
        @unlink($tmp);
    }
}
