<?php

class ReceiptShield
{
    public const AUTHOR = '@Camaeal';
    public const CHANNEL = '@GrokCreator';
    public const BOT_MAKER = '@GrokCreatorBot';

    private string $apiKey;
    private string $baseUrl;
    private int $timeout;

    public function __construct(string $apiKey, string $baseUrl = 'http://127.0.0.1:8000', int $timeout = 60)
    {
        $this->apiKey = $apiKey;
        $this->baseUrl = rtrim($baseUrl, '/');
        $this->timeout = $timeout;
    }

    private function call(string $method, string $path, $body = null, array $extraHeaders = []): array
    {
        $headers = array_merge(['X-API-Key: ' . $this->apiKey], $extraHeaders);
        $opts = [
            CURLOPT_URL => $this->baseUrl . $path,
            CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => $this->timeout,
        ];
        if (is_array($body) && !isset($body['__multipart'])) {
            $headers[] = 'Content-Type: application/json';
            $opts[CURLOPT_POSTFIELDS] = json_encode($body, JSON_UNESCAPED_UNICODE);
        } elseif (is_array($body)) {
            unset($body['__multipart']);
            $opts[CURLOPT_POSTFIELDS] = $body;
        }
        $opts[CURLOPT_HTTPHEADER] = $headers;
        $ch = curl_init();
        curl_setopt_array($ch, $opts);
        $raw = curl_exec($ch);
        $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $err = curl_error($ch);
        curl_close($ch);
        if ($raw === false) {
            throw new RuntimeException('ReceiptShield request failed: ' . $err);
        }
        $data = json_decode($raw, true);
        if (!is_array($data)) {
            $data = [];
        }
        if ($status >= 400) {
            $e = $data['error'] ?? [];
            throw new RuntimeException(($e['code'] ?? 'http_error') . ': ' . ($e['message'] ?? substr($raw, 0, 200)), $status);
        }
        return $data;
    }

    public function listBanks(): array
    {
        return $this->call('GET', '/v1/banks');
    }

    public function identifyBank(?string $cardNumber = null, ?string $sheba = null, ?string $text = null): array
    {
        $body = array_filter([
            'card_number' => $cardNumber,
            'sheba' => $sheba,
            'text' => $text,
        ], fn($v) => $v !== null && $v !== '');
        return $this->call('POST', '/v1/banks/identify', $body);
    }

    public function getSettings(): array
    {
        return $this->call('GET', '/v1/settings');
    }

    public function updateSettings(array $settings): array
    {
        return $this->call('PUT', '/v1/settings', $settings);
    }

    public function resetSettings(): array
    {
        return $this->call('POST', '/v1/settings/reset');
    }

    public function addCard(array $card): array
    {
        return $this->call('POST', '/v1/cards', $card);
    }

    public function createInvoice(int $amount, $userId = null, ?string $cardId = null, ?string $idempotencyKey = null): array
    {
        $body = ['amount' => $amount];
        if ($userId !== null) {
            $body['user_id'] = (string) $userId;
        }
        if ($cardId) {
            $body['card_id'] = $cardId;
        }
        $headers = $idempotencyKey ? ['Idempotency-Key: ' . $idempotencyKey] : [];
        return $this->call('POST', '/v1/invoice', $body, $headers);
    }

    public function sendReceipt(string $invoiceId, string $filePath, bool $wait = true): array
    {
        $body = [
            '__multipart' => true,
            'invoice_id' => $invoiceId,
            'mode' => $wait ? 'sync' : 'async',
            'image' => new CURLFile($filePath),
        ];
        return $this->call('POST', '/v1/receipt', $body);
    }

    public function scanReceipt(string $filePath, array $expected = []): array
    {
        $body = array_merge(['__multipart' => true, 'image' => new CURLFile($filePath)], $expected);
        return $this->call('POST', '/v1/scan', $body);
    }

    public function getInvoice(string $invoiceId): array
    {
        return $this->call('GET', '/v1/invoice/' . $invoiceId);
    }

    public function resolve(string $invoiceId, bool $approve): array
    {
        return $this->call('POST', '/v1/invoice/' . $invoiceId . '/resolve', ['action' => $approve ? 'approve' : 'reject']);
    }

    public function stats(): array
    {
        return $this->call('GET', '/v1/stats');
    }

    public static function verifyWebhook(string $secret, array $headers, string $body, int $tolerance = 300): bool
    {
        $h = array_change_key_case($headers, CASE_LOWER);
        $ts = $h['x-timestamp'] ?? '';
        $sig = $h['x-signature'] ?? '';
        if (!ctype_digit($ts) || abs(time() - (int) $ts) > $tolerance) {
            return false;
        }
        return hash_equals(hash_hmac('sha256', $ts . '.' . $body, $secret), $sig);
    }
}
