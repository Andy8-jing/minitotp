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
