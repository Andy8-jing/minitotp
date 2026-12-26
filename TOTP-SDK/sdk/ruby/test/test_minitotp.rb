# sdk/ruby/test/test_minitotp.rb —— 读共用测试向量校验 Ruby 实现
#
# 用法：cd TOTP-SDK/sdk/ruby && ruby -Ilib test/test_minitotp.rb
# 基准文件：sdk/test-vectors.json（所有语言共用，别在这里另写一套期望值）
require "json"
require_relative "../lib/minitotp"

VEC = JSON.parse(File.read(File.expand_path("../../test-vectors.json", __dir__)))
S   = VEC["meta"]["secret_b32"]

$fail  = 0
$total = 0

def check(name, got, want)
  $total += 1
  if got == want
    puts "PASS #{name}"
  else
    $fail += 1
    puts "FAIL #{name}  got=#{got.inspect} want=#{want.inspect}"
  end
end

# ① RFC 6238 六组向量（8 位），6 位 = 末 6 位
VEC["totp"].each do |v|
  t, d, code = v["t"], v["digits"], v["code"]
  check("totp t=#{t} digits=#{d}", Minitotp.calc_totp(S, t, v["period"], d), code)
  check("totp t=#{t} digits=6",     Minitotp.calc_totp(S, t, v["period"], 6), code[-6, 6])
end

# ② base32 编码（含末组补位：空串 / 1~4 字节 / 20 字节 / 全 0xFF）
VEC["base32_encode"].each do |e|
  raw = [e["bytes_hex"]].pack("H*")
  check("base32 encode #{e["bytes_hex"][0, 12].to_s.empty? ? "(空)" : e["bytes_hex"][0, 12]}",
        Minitotp.b32encode(raw), e["b32"])
end

# ③ base32 解码容错（小写 / 空格 / 补位 =）
VEC["base32_decode_tolerant"].each do |e|
  check("base32 decode #{e["input"][0, 18].inspect}", Minitotp.b32decode(e["input"]).unpack1("H*"), e["bytes_hex"])
end

# ④ generate_secret 长度与自校验
VEC["secret_lengths"].each do |s|
  sec = Minitotp.generate_secret(s["bits"])
  check("generate_secret(#{s["bits"]}) 字节数", Minitotp.b32decode(sec).bytesize, s["bytes"])
  check("generate_secret(#{s["bits"]}) 可自校验", Minitotp.verify_code(Minitotp.calc_totp(sec), sec), true)
end

# ⑤ 校验窗口
code_100 = Minitotp.calc_totp(S, 100, 30, 6)
check("verify 当前时间片",   Minitotp.verify_code(code_100, S, 1, 30, 6, 100), true)
check("verify 前一个时间片", Minitotp.verify_code(code_100, S, 1, 30, 6, 130), true)
check("verify 后一个时间片", Minitotp.verify_code(code_100, S, 1, 30, 6, 70),  true)
check("verify 窗口外(-2)",   Minitotp.verify_code(code_100, S, 1, 30, 6, 160), false)
check("verify 错码",         Minitotp.verify_code("000000", S, 1, 30, 6, 100), false)

# ⑥ otpauth URI 结构
uri = Minitotp.build_otpauth_uri("MySite", "user@example.com", S)
check("uri 前缀", uri.start_with?("otpauth://totp/MySite:user%40example.com?"), true)
check("uri 带 secret", uri.include?("secret=#{S}"), true)
check("uri 带 issuer/period/digits/algorithm",
      %w[issuer=MySite period=30 digits=6 algorithm=SHA1].all? { |k| uri.include?(k) }, true)

# ⑦ otpauth URI 逐字节一致（含空格、加号、中文——各语言转义口径必须相同）
VEC["uri_cases"].to_a.each do |c|
  check("uri #{c['issuer']}:#{c['account']}",
        Minitotp.build_otpauth_uri(c["issuer"], c["account"], S), c["uri"])
end

# ⑧ 恢复码（字符集 / 长度 / 规范化 / 哈希 / 命中判定，六语言必须逐字节一致）
R = VEC["recovery"]
check("recovery 字符集", Minitotp::RECOVERY_ALPHABET, R["alphabet"])
check("recovery 码长", Minitotp::RECOVERY_CODE_LENGTH, R["code_length"])
check("recovery 每组个数", Minitotp::RECOVERY_CODE_COUNT, R["code_count"])
R["normalize"].each do |c|
  check("recovery normalize #{c['input'][0, 14].inspect}",
        Minitotp.normalize_recovery_code(c["input"]), c["normalized"])
end
R["hash"].each do |c|
  check("recovery hash #{c['code']}", Minitotp.hash_recovery_code(c["code"]), c["sha256_hex"])
end
R["verify"].each do |c|
  got  = Minitotp.verify_recovery_code(c["input"], c["hashes"])
  want = c["matched_index"].nil? ? nil : c["hashes"][c["matched_index"]]
  check("recovery verify #{c['input'][0, 14].inspect}", got, want)
end
codes = Minitotp.generate_recovery_codes
check("recovery 生成个数", codes.length, R["code_count"])
check("recovery 生成码长", codes.all? { |x| x.length == R["code_length"] }, true)
check("recovery 生成字符集", codes.all? { |x| x.chars.all? { |ch| R["alphabet"].include?(ch) } }, true)
check("recovery 生成不重复", codes.uniq.length, R["code_count"])
check("recovery 批量哈希后自校验",
      !Minitotp.verify_recovery_code(codes[3], Minitotp.hash_recovery_codes(codes)).nil?, true)

puts
if $fail.zero?
  puts "✅ #{$total} 项全部通过"
  exit 0
else
  puts "❌ #{$fail}/#{$total} 项失败"
  exit 1
end
