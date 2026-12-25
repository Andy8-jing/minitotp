-- minitotp 接入现有项目：用户表最少需要的三个字段（MySQL 写法，其它库只改类型）
-- 对应 S4 结尾「真实项目：用户表加三个字段」
ALTER TABLE users
  ADD COLUMN totp_secret    VARCHAR(128) NULL    COMMENT 'Base32 密钥（32 位），= generate_secret() 的返回值；实际要加密后存，留足密文长度，未绑定为 NULL',
  ADD COLUMN totp_enabled   TINYINT(1)  NOT NULL DEFAULT 0 COMMENT '0=未绑定 / 1=已绑定启用',
  ADD COLUMN totp_last_step BIGINT      NOT NULL DEFAULT 0 COMMENT '最近一次成功校验的时间步 floor(ts/30)，防同一码重放';

-- 绑定流程落库顺序：
--   1) 打开绑定页   → generate_secret() → 写 totp_secret，totp_enabled 仍为 0
--   2) 扫码 + 首次校验通过（verify_code 返回 True）
--                  → totp_enabled = 1，同时写 totp_last_step = floor(ts/30)
--   3) 之后每次登录  → 先查 totp_enabled；校验通过后再比对 totp_last_step，
--                      code 的时间步 <= totp_last_step 一律拒绝（同一个码只能用一次）
