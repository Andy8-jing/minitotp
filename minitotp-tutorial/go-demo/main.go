// minitotp Go 最小示例
// 拉取：GOPROXY=https://goproxy.cn,direct go get …/sdk/go@v0.2.1
package main

import (
	"fmt"

	minitotp "github.com/Andy8-jing/minitotp/TOTP-SDK/sdk/go"
)

func main() {
	secret, _ := minitotp.GenerateSecret(160)
	uri := minitotp.BuildOtpauthUri("MySite", "user@example.com", secret, 30, 6)
	code, _ := minitotp.CalcTOTP(secret, 0, 30, 6)
	ok, _ := minitotp.VerifyCode(code, secret, 1, 30, 6, 0)

	fmt.Println("密钥 secret :", secret)
	fmt.Println("绑定 URI    :", uri)
	fmt.Println("当前动态码  :", code)
	if ok {
		fmt.Println("校验结果    : 通过 ✓")
	} else {
		fmt.Println("校验结果    : 失败 ✗")
	}
}
