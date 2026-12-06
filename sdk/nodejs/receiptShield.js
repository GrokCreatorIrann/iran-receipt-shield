const crypto = require("crypto");
const fs = require("fs");

const META = {
  author: "@Camaeal",
  channel: "@GrokCreator",
  botMaker: "@GrokCreatorBot",
};

class ReceiptShield {
  constructor(apiKey, baseUrl = "http://127.0.0.1:8000") {
    this.apiKey = apiKey;
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  async request(method, path, body = null, extraHeaders = {}) {
    const headers = { "X-API-Key": this.apiKey, ...extraHeaders };
    const opts = { method, headers };
    if (body instanceof FormData) {
      opts.body = body;
    } else if (body !== null) {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(this.baseUrl + path, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = data.error || {};
      throw new Error(`${res.status} ${err.code || "http_error"}: ${err.message || "request failed"}`);
    }
    return data;
  }

  listBanks() {
    return this.request("GET", "/v1/banks");
  }

  identifyBank(payload) {
    return this.request("POST", "/v1/banks/identify", payload);
  }

  getSettings() {
    return this.request("GET", "/v1/settings");
  }

  updateSettings(settings) {
    return this.request("PUT", "/v1/settings", settings);
  }

  createInvoice(amount, userId = null, cardId = null, idempotencyKey = null) {
    const body = { amount: Number(amount) };
    if (userId !== null) body.user_id = String(userId);
    if (cardId) body.card_id = cardId;
    const headers = idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {};
    return this.request("POST", "/v1/invoice", body, headers);
  }

  sendReceipt(invoiceId, imageInput, wait = true) {
    const buf = typeof imageInput === "string" ? fs.readFileSync(imageInput) : imageInput;
    const form = new FormData();
    form.append("invoice_id", invoiceId);
    form.append("mode", wait ? "sync" : "async");
    form.append("image", new Blob([buf]), "receipt.jpg");
    return this.request("POST", "/v1/receipt", form);
  }

  scanReceipt(imageInput, expected = {}) {
    const buf = typeof imageInput === "string" ? fs.readFileSync(imageInput) : imageInput;
    const form = new FormData();
    form.append("image", new Blob([buf]), "receipt.jpg");
    for (const [k, v] of Object.entries(expected)) {
      if (v !== undefined && v !== null) form.append(k, String(v));
    }
    return this.request("POST", "/v1/scan", form);
  }

  getInvoice(invoiceId) {
    return this.request("GET", `/v1/invoice/${invoiceId}`);
  }

  resolve(invoiceId, approve) {
    return this.request("POST", `/v1/invoice/${invoiceId}/resolve`, {
      action: approve ? "approve" : "reject",
    });
  }

  static verifyWebhook(secret, headers, rawBody, tolerance = 300) {
    const lower = Object.fromEntries(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), String(v)]));
    const ts = lower["x-timestamp"] || "";
    const sig = lower["x-signature"] || "";
    if (!/^\d+$/.test(ts) || Math.abs(Date.now() / 1000 - Number(ts)) > tolerance) return false;
    const expected = crypto.createHmac("sha256", secret).update(`${ts}.${rawBody}`).digest("hex");
    return expected.length === sig.length && crypto.timingSafeEqual(Buffer.from(expected), Buffer.from(sig));
  }
}

module.exports = { ReceiptShield, META };
