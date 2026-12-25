# sdk/ruby/lib/minitotp.rb —— TOTP (RFC6238) 后端 SDK，仅用 Ruby 标准库
#
# 只有 openssl（HMAC-SHA1）和 securerandom（密钥随机）两个标准库依赖，
# base32 按 RFC4648 §6 自己实现（Ruby 标准库没有 base32，Base64 是另一套编码）。
require "openssl"
require "securerandom"

module Minitotp
  VERSION = "0.3.0".freeze
  ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".freeze
  INDEX = {}.tap { |h| ALPHABET.each_char.with_index { |c, i| h[c] = i } }.freeze

  module_function

  # 生成 base32 编码随机密钥（加密安全随机），默认 160 bit = 32 位 base32。
  def generate_secret(bits = 160)
    b32encode(SecureRandom.random_bytes((bits + 7) / 8))
  end

  # 构造 otpauth://totp URI（二维码的内容）。issuer/account 按 RFC3986 百分号转义。
  def build_otpauth_uri(issuer, account, secret, period = 30, digits = 6)
    "otpauth://totp/#{pct(issuer)}:#{pct(account)}?secret=#{secret}" \
      "&issuer=#{pct(issuer)}&period=#{period}&digits=#{digits}&algorithm=SHA1"
  end

  # 计算 TOTP 验证码。ts 为 unix 秒；ts 为 nil 或 <=0 时用当前时间（与其它语言一致）。
  def calc_totp(secret_b32, ts = nil, period = 30, digits = 6)
    ts = Time.now.to_i if ts.nil? || ts <= 0
    key = b32decode(secret_b32)
    counter = [ts / period].pack("Q>")            # 时间步，8 字节大端（Ruby 整数除自动取整）
    digest = OpenSSL::HMAC.digest("SHA1", key, counter)
    offset = digest.getbyte(19) & 0x0F            # 动态截断：末字节低 4 位当偏移
    bin = digest[offset, 4].unpack1("N") & 0x7FFFFFFF  # 'N' = 无符号 32 位大端
    (bin % 10**digits).to_s.rjust(digits, "0")
  end

  # 校验验证码，window=1 表示容忍前后各一个时间片（±30 秒）。
  def verify_code(input_code, secret_b32, window = 1, period = 30, digits = 6, ts = nil)
    ts = Time.now.to_i if ts.nil? || ts <= 0
    (-window..window).any? { |i| calc_totp(secret_b32, ts + i * period, period, digits) == input_code }
  end

  # base32 编码（无填充）。末组不足 5 bit 时右侧补 0，输出不带 "="。
  # 曾经的坑：少了补位，b"abc"(24bit) 会输出 "MFRG" 而不是 "MFRGG"，密钥少一组字符。
  def b32encode(buf)
    bits = buf.unpack1("B*")
    bits += "0" * ((5 - bits.length % 5) % 5)
    bits.scan(/.{5}/).map { |b| ALPHABET[b.to_i(2)] }.join
  end

  # base32 解码：忽略大小写、空格、"=" 补位等非字母表字符（与其它语言实现一致）。
  def b32decode(str)
    bits = str.to_s.upcase.gsub(/[^A-Z2-7]/, "").chars.map { |c| format("%05b", INDEX[c]) }.join
    [bits[0, bits.length - bits.length % 8]].pack("B*")
  end

  # RFC3986 百分号转义（不用 CGI.escape：它把空格转成 "+"，验证器会解析错）
  def pct(s)
    s.to_s.gsub(/[^A-Za-z0-9\-._~]/) { |c| c.bytes.map { |b| format("%%%02X", b) }.join }
  end
end
