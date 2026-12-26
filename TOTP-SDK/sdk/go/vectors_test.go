package minitotp

// vectors_test.go —— 用共用测试向量（../test-vectors.json）校验 Go 实现
// 跑法：cd TOTP-SDK/sdk/go && go test ./...
// 基准文件与 Python / Node / Ruby 同一份，别在这里另写期望值。
// 注：本包不导出 base32 编解码，所以只校验对外 API 能覆盖的部分（算码/窗口/URI/密钥长度）。

import (
	"encoding/json"
	"os"
	"strings"
	"testing"
)

type vectors struct {
	Meta struct {
		SecretB32 string `json:"secret_b32"`
	} `json:"meta"`
	TOTP []struct {
		T      float64 `json:"t"`
		Digits int     `json:"digits"`
		Period int     `json:"period"`
		Code   string  `json:"code"`
	} `json:"totp"`
	SecretLengths []struct {
		Bits  int `json:"bits"`
		Bytes int `json:"bytes"`
	} `json:"secret_lengths"`
	URICases []struct {
		Issuer  string `json:"issuer"`
		Account string `json:"account"`
		URI     string `json:"uri"`
	} `json:"uri_cases"`
	Recovery struct {
		Alphabet   string `json:"alphabet"`
		CodeLength int    `json:"code_length"`
		CodeCount  int    `json:"code_count"`
		Normalize  []struct {
			Input      string `json:"input"`
			Normalized string `json:"normalized"`
		} `json:"normalize"`
		Hash []struct {
			Code      string `json:"code"`
			SHA256Hex string `json:"sha256_hex"`
		} `json:"hash"`
		Verify []struct {
			Input        string   `json:"input"`
			Hashes       []string `json:"hashes"`
			MatchedIndex *int     `json:"matched_index"`
		} `json:"verify"`
	} `json:"recovery"`
}

func loadVectors(t *testing.T) *vectors {
	t.Helper()
	raw, err := os.ReadFile("../test-vectors.json")
	if err != nil {
		t.Skipf("跳过：读不到共用向量文件（%v）；从 git 仓库根目录跑 go test 时才会存在", err)
	}
	var v vectors
	if err := json.Unmarshal(raw, &v); err != nil {
		t.Fatalf("向量文件解析失败: %v", err)
	}
	return &v
}

func TestSharedTOTPVectors(t *testing.T) {
	v := loadVectors(t)
	for _, c := range v.TOTP {
		got, err := CalcTOTP(v.Meta.SecretB32, c.T, c.Period, c.Digits)
		if err != nil {
			t.Fatalf("t=%v digits=%d: %v", c.T, c.Digits, err)
		}
		if got != c.Code {
			t.Errorf("t=%v digits=%d: got %s want %s", c.T, c.Digits, got, c.Code)
		}
		// 6 位 = 8 位的末 6 位
		six, _ := CalcTOTP(v.Meta.SecretB32, c.T, c.Period, 6)
		if want6 := c.Code[len(c.Code)-6:]; six != want6 {
			t.Errorf("t=%v digits=6: got %s want %s", c.T, six, want6)
		}
	}
}

func TestSharedVerifyWindow(t *testing.T) {
	v := loadVectors(t)
	s := v.Meta.SecretB32
	code, _ := CalcTOTP(s, 100, 30, 6)
	cases := []struct {
		now  float64
		want bool
	}{
		{100, true},  // 当前时间片
		{130, true},  // 前一个
		{70, true},   // 后一个
		{160, false}, // 窗口外
	}
	for _, c := range cases {
		got, err := VerifyCode(code, s, 1, 30, 6, c.now)
		if err != nil {
			t.Fatalf("now=%v: %v", c.now, err)
		}
		if got != c.want {
			t.Errorf("now=%v window=1: got %v want %v", c.now, got, c.want)
		}
	}
	if ok, _ := VerifyCode("000000", s, 1, 30, 6, 100); ok {
		t.Error("错码应被拒绝")
	}
}

func TestSharedSecretLengths(t *testing.T) {
	v := loadVectors(t)
	for _, c := range v.SecretLengths {
		sec, err := GenerateSecret(c.Bits)
		if err != nil {
			t.Fatalf("GenerateSecret(%d): %v", c.Bits, err)
		}
		// base32 无填充长度 = ceil(bytes*8/5)
		wantLen := (c.Bytes*8 + 4) / 5
		if len(sec) != wantLen {
			t.Errorf("GenerateSecret(%d) 长度 %d，期望 %d", c.Bits, len(sec), wantLen)
		}
		code, err := CalcTOTP(sec, 0, 30, 6)
		if err != nil || len(code) != 6 {
			t.Errorf("GenerateSecret(%d) 生成的密钥算不出码: %v %q", c.Bits, err, code)
		}
		if ok, _ := VerifyCode(code, sec, 0, 30, 6, 0); !ok {
			t.Errorf("GenerateSecret(%d) 生成的密钥无法自校验", c.Bits)
		}
	}
}

func TestSharedURIStructure(t *testing.T) {
	v := loadVectors(t)
	uri := BuildOtpauthUri("MySite", "user@example.com", v.Meta.SecretB32, 30, 6)
	if !strings.HasPrefix(uri, "otpauth://totp/MySite:user%40example.com?") {
		t.Errorf("URI 前缀不对: %s", uri)
	}
	if !strings.Contains(uri, "secret="+v.Meta.SecretB32) {
		t.Errorf("URI 缺 secret: %s", uri)
	}
	for _, k := range []string{"issuer=MySite", "period=30", "digits=6", "algorithm=SHA1"} {
		if !strings.Contains(uri, k) {
			t.Errorf("URI 缺 %s: %s", k, uri)
		}
	}
}

// 各语言 URI 必须逐字节一致（空格、加号、中文的转义口径统一，否则同一账号在不同语言实现下扫码结果不同）
func TestSharedURIParity(t *testing.T) {
	v := loadVectors(t)
	if len(v.URICases) == 0 {
		t.Fatal("向量文件缺 uri_cases")
	}
	for _, c := range v.URICases {
		got := BuildOtpauthUri(c.Issuer, c.Account, v.Meta.SecretB32, 30, 6)
		if got != c.URI {
			t.Errorf("%s:%s\n got  %s\n want %s", c.Issuer, c.Account, got, c.URI)
		}
	}
}

// 恢复码：字符集 / 长度 / 规范化 / 哈希 / 命中判定，六语言必须逐字节一致
func TestSharedRecoveryCodes(t *testing.T) {
	v := loadVectors(t)
	r := v.Recovery
	if r.Alphabet == "" {
		t.Fatal("向量文件缺 recovery 段")
	}
	if RecoveryAlphabet != r.Alphabet {
		t.Errorf("字符集不一致: got %s want %s", RecoveryAlphabet, r.Alphabet)
	}
	if RecoveryCodeLength != r.CodeLength || RecoveryCodeCount != r.CodeCount {
		t.Errorf("长度/个数不一致: got %d/%d want %d/%d",
			RecoveryCodeLength, RecoveryCodeCount, r.CodeLength, r.CodeCount)
	}
	for _, c := range r.Normalize {
		if got := NormalizeRecoveryCode(c.Input); got != c.Normalized {
			t.Errorf("normalize %q got %q want %q", c.Input, got, c.Normalized)
		}
	}
	for _, c := range r.Hash {
		if got := HashRecoveryCode(c.Code); got != c.SHA256Hex {
			t.Errorf("hash %s got %s want %s", c.Code, got, c.SHA256Hex)
		}
	}
	for _, c := range r.Verify {
		got, ok := VerifyRecoveryCode(c.Input, c.Hashes)
		want, wantOK := "", false
		if c.MatchedIndex != nil {
			want, wantOK = c.Hashes[*c.MatchedIndex], true
		}
		if got != want || ok != wantOK {
			t.Errorf("verify %q got (%q,%v) want (%q,%v)", c.Input, got, ok, want, wantOK)
		}
	}
	codes, err := GenerateRecoveryCodes(0, 0)
	if err != nil {
		t.Fatalf("生成失败: %v", err)
	}
	if len(codes) != r.CodeCount {
		t.Errorf("生成个数 %d want %d", len(codes), r.CodeCount)
	}
	seen := map[string]bool{}
	for _, c := range codes {
		if len(c) != r.CodeLength {
			t.Errorf("码长 %d want %d: %s", len(c), r.CodeLength, c)
		}
		for _, ch := range c {
			if !strings.ContainsRune(r.Alphabet, ch) {
				t.Errorf("码含非法字符 %q: %s", ch, c)
			}
		}
		if seen[c] {
			t.Errorf("生成出现重复码: %s", c)
		}
		seen[c] = true
	}
	if _, ok := VerifyRecoveryCode(codes[3], HashRecoveryCodes(codes)); !ok {
		t.Error("批量哈希后自校验失败")
	}
}
