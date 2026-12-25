# sdk/ruby/minitotp.gemspec —— minitotp Ruby 打包配置
require_relative "lib/minitotp"

Gem::Specification.new do |s|
  s.name        = "minitotp"
  s.version     = Minitotp::VERSION
  s.summary     = "TOTP (RFC6238) 二次验证 SDK：生成密钥、otpauth URI、校验验证码"
  s.description = "纯 Ruby 标准库实现的 TOTP 后端 SDK，零运行时依赖；" \
                  "配套微信小程序 Mina令牌 或任意标准 TOTP 验证器使用。"
  s.authors     = ["Andy Jing"]
  s.license     = "MIT"
  s.homepage    = "https://github.com/Andy8-jing/minitotp"
  s.files       = ["lib/minitotp.rb"]
  s.required_ruby_version = ">= 2.6"

  s.metadata = {
    "source_code_uri" => "https://github.com/Andy8-jing/minitotp/tree/main/TOTP-SDK/sdk/ruby",
  }
end
