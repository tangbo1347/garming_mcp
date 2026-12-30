"""One-time interactive login (supports MFA). Caches tokens for server.py."""

from garmin_auth import TOKEN_DIR, make_client

g = make_client(prompt_mfa=lambda: input("MFA 验证码: ").strip())
print("登录成功:", g.get_full_name())
print("令牌已保存到:", TOKEN_DIR)
