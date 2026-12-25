// Package minitotp 提供 TOTP (RFC6238) 后端 SDK：生成密钥、otpauth URI、校验验证码。
package minitotp

import (
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha1"
	"encoding/base32"
	"fmt"
	"strings"
	"time"
)

// GenerateSecret 生成 base32 编码随机密钥（加密安全随机）。
func GenerateSecret(bits int) (string, error) {
	if bits <= 0 {
		bits = 160
	}
	l := (bits + 7) / 8
	buf := make([]byte, l)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(buf), nil
}

// BuildOtpauthUri 构造 otpauth://totp URI（issuer / account 按 RFC3986 百分号转义，
// 与 Python / Node / Ruby 版输出逐字节一致；0.3.0 起转义，0.2.x 不转义）。
func BuildOtpauthUri(issuer, account, secret string, period, digits int) string {
	return fmt.Sprintf(
		"otpauth://totp/%s:%s?secret=%s&issuer=%s&period=%d&digits=%d&algorithm=SHA1",
		pctEscape(issuer), pctEscape(account), secret, pctEscape(issuer), period, digits,
	)
}

// pctEscape 按 RFC3986 转义：unreserved（A-Za-z0-9-._~）以外的字节写 %XX（大写）。
// 不用 url.QueryEscape：它把空格转成 "+"，扫码方不按表单解码，验证器会解析错。
func pctEscape(s string) string {
	const hex = "0123456789ABCDEF"
	var b strings.Builder
	b.Grow(len(s))
	for i := 0; i < len(s); i++ {
		c := s[i]
		if ('A' <= c && c <= 'Z') || ('a' <= c && c <= 'z') || ('0' <= c && c <= '9') ||
			c == '-' || c == '.' || c == '_' || c == '~' {
			b.WriteByte(c)
			continue
		}
		b.WriteByte('%')
		b.WriteByte(hex[c>>4])
		b.WriteByte(hex[c&0x0F])
	}
	return b.String()
}

// CalcTOTP 计算 TOTP 验证码。
// ts: unix 秒，<=0 视为当前时间（与 VerifyCode、Node calcTOTP、Python calc_totp 一致；
// 早期版本把 0 当字面 1970 年，导致 CalcTOTP(s,0,...) 算出的码永远验不过且不报错）。
// period: 步长（默认 30）；digits: 位数（默认 6）。
func CalcTOTP(secretB32 string, ts float64, period, digits int) (string, error) {
	if ts <= 0 {
		ts = float64(time.Now().Unix())
	}
	if period <= 0 {
		period = 30
	}
	if digits <= 0 {
		digits = 6
	}
	key, err := base32.StdEncoding.WithPadding(base32.NoPadding).DecodeString(strings.ToUpper(secretB32))
	if err != nil {
		return "", err
	}

	T := uint64(ts / float64(period))
	tBuf := make([]byte, 8)
	for i := 7; i >= 0; i-- {
		tBuf[i] = byte(T & 0xff)
		T >>= 8
	}

	mac := hmac.New(sha1.New, key)
	mac.Write(tBuf)
	hash := mac.Sum(nil)

	offset := hash[19] & 0x0f
	bin := int64(hash[offset]&0x7f)<<24 |
		int64(hash[offset+1])<<16 |
		int64(hash[offset+2])<<8 |
		int64(hash[offset+3])

	mod := int64(1)
	for i := 0; i < digits; i++ {
		mod *= 10
	}
	code := bin % mod
	return fmt.Sprintf("%0*d", digits, code), nil
}

// VerifyCode 校验验证码，支持时间窗口容错（window=1 校验 ±1 时间片）。
// ts==0 时使用当前时间。
func VerifyCode(inputCode, secretB32 string, window, period, digits int, ts float64) (bool, error) {
	if ts == 0 {
		ts = float64(time.Now().Unix())
	}
	for i := -window; i <= window; i++ {
		c, err := CalcTOTP(secretB32, ts+float64(i*period), period, digits)
		if err != nil {
			return false, err
		}
		if c == inputCode {
			return true, nil
		}
	}
	return false, nil
}
