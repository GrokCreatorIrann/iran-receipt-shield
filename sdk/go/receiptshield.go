package receiptshield

import (
	"bytes"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"mime/multipart"
	"net/http"
	"strconv"
	"strings"
	"time"
)

const (
	Author   = "@Camaeal"
	Channel  = "@GrokCreator"
	BotMaker = "@GrokCreatorBot"
)

type Client struct {
	APIKey  string
	BaseURL string
	HTTP    *http.Client
}

func New(apiKey, baseURL string) *Client {
	return &Client{
		APIKey:  apiKey,
		BaseURL: strings.TrimRight(baseURL, "/"),
		HTTP:    &http.Client{Timeout: 60 * time.Second},
	}
}

func (c *Client) doJSON(method, path string, payload any) (map[string]any, error) {
	var body io.Reader
	if payload != nil {
		b, err := json.Marshal(payload)
		if err != nil {
			return nil, err
		}
		body = bytes.NewReader(b)
	}
	req, err := http.NewRequest(method, c.BaseURL+path, body)
	if err != nil {
		return nil, err
	}
	req.Header.Set("X-API-Key", c.APIKey)
	if payload != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := c.HTTP.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	raw, _ := io.ReadAll(resp.Body)
	var out map[string]any
	_ = json.Unmarshal(raw, &out)
	if resp.StatusCode >= 400 {
		return out, fmt.Errorf("receiptshield http %d: %s", resp.StatusCode, string(raw))
	}
	return out, nil
}

func (c *Client) CreateInvoice(amount int64, userID string) (map[string]any, error) {
	return c.doJSON("POST", "/v1/invoice", map[string]any{"amount": amount, "user_id": userID})
}

func (c *Client) SendReceipt(invoiceID string, imgBytes []byte, wait bool) (map[string]any, error) {
	var buf bytes.Buffer
	w := multipart.NewWriter(&buf)
	_ = w.WriteField("invoice_id", invoiceID)
	mode := "sync"
	if !wait {
		mode = "async"
	}
	_ = w.WriteField("mode", mode)
	part, err := w.CreateFormFile("image", "receipt.jpg")
	if err != nil {
		return nil, err
	}
	_, _ = part.Write(imgBytes)
	_ = w.Close()

	req, err := http.NewRequest("POST", c.BaseURL+"/v1/receipt", &buf)
	if err != nil {
		return nil, err
	}
	req.Header.Set("X-API-Key", c.APIKey)
	req.Header.Set("Content-Type", w.FormDataContentType())
	resp, err := c.HTTP.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	raw, _ := io.ReadAll(resp.Body)
	var out map[string]any
	_ = json.Unmarshal(raw, &out)
	if resp.StatusCode >= 400 {
		return out, fmt.Errorf("receiptshield http %d: %s", resp.StatusCode, string(raw))
	}
	return out, nil
}

func VerifyWebhook(secret, timestamp, signature string, body []byte, toleranceSec int64) bool {
	ts, err := strconv.ParseInt(timestamp, 10, 64)
	if err != nil {
		return false
	}
	diff := time.Now().Unix() - ts
	if diff < 0 {
		diff = -diff
	}
	if diff > toleranceSec {
		return false
	}
	mac := hmac.New(sha256.New, []byte(secret))
	mac.Write([]byte(timestamp + "."))
	mac.Write(body)
	expected := hex.EncodeToString(mac.Sum(nil))
	return hmac.Equal([]byte(expected), []byte(signature))
}
