// recovery.go —— 恢复码（一次性备用码）
//
// 口径与 Python / Node / Ruby / Java / PHP 版逐字节一致，共用 sdk/test-vectors.json 的 recovery 段。
// 字符集 31 位：去掉 0/O/1/I/L 这些手抄易错字符；10 位码 ≈ 49.6 bit 熵；10 个一组。
package minitotp

import (
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"strings"
)

const (
	// RecoveryAlphabet 恢复码字符集（无 0/O/1/I/L）。
	RecoveryAlphabet = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
	// RecoveryCodeLength 单个恢复码长度。
	RecoveryCodeLength = 10
	// RecoveryCodeCount 每次绑定的恢复码个数。
	RecoveryCodeCount = 10
)

// NormalizeRecoveryCode 规范化用户输入的恢复码：去掉空格和连字符、统一大写。
// 用户抄写时常带空格或 '-'，规范化后再哈希，才不会因为格式差异判错。
func NormalizeRecoveryCode(code string) string {
	var b strings.Builder
	for _, r := range code {
		switch r {
		case ' ', '-', '\t', '\r', '\n':
			continue
		}
		if r >= 'a' && r <= 'z' {
			r = r - 'a' + 'A'
		}
		b.WriteRune(r)
	}
	return b.String()
}

// HashRecoveryCode 恢复码 → SHA-256 十六进制（64 字符），这是唯一允许入库的形态。
func HashRecoveryCode(code string) string {
	sum := sha256.Sum256([]byte(NormalizeRecoveryCode(code)))
	return hex.EncodeToString(sum[:])
}

// HashRecoveryCodes 批量哈希：绑定成功时把 GenerateRecoveryCodes() 的结果直接落库用。
func HashRecoveryCodes(codes []string) []string {
	out := make([]string, 0, len(codes))
	for _, c := range codes {
		out = append(out, HashRecoveryCode(c))
	}
	return out
}

// GenerateRecoveryCodes 生成 count 个 length 位恢复码（加密安全随机）。
// 用拒绝采样避开取模偏置：31 不是 256 的约数，直接取模会让前几个字符概率偏高。
// count / length <= 0 时用默认值（10 / 10）。
func GenerateRecoveryCodes(count, length int) ([]string, error) {
	if count <= 0 {
		count = RecoveryCodeCount
	}
	if length <= 0 {
		length = RecoveryCodeLength
	}
	codes := make([]string, 0, count)
	buf := make([]byte, 1)
	for i := 0; i < count; i++ {
		var b strings.Builder
		for b.Len() < length {
			if _, err := rand.Read(buf); err != nil {
				return nil, err
			}
			if buf[0] < 248 { // 248 = 31*8，落在完整区间才取，其余丢弃重抽
				b.WriteByte(RecoveryAlphabet[buf[0]%31])
			}
		}
		codes = append(codes, b.String())
	}
	return codes, nil
}

// VerifyRecoveryCode 校验恢复码；命中则返回 hashes 里那一条（调用方据此标 used_at），ok=false 表示没命中。
// 返回命中的哈希而不是 bool：恢复码是一次性的，调用方需要知道该把哪一行作废。
// 比较走 constants 时间，避免按字节短路泄露命中位置。
func VerifyRecoveryCode(input string, hashes []string) (string, bool) {
	if input == "" || len(hashes) == 0 {
		return "", false
	}
	h := HashRecoveryCode(input)
	matched := ""
	found := false
	for _, stored := range hashes {
		if stored == "" {
			continue
		}
		if subtle.ConstantTimeCompare([]byte(h), []byte(strings.ToLower(stored))) == 1 {
			matched = stored
			found = true
		}
	}
	return matched, found
}
