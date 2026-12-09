import pathlib
p = pathlib.Path(r"D:\PigHoush Tools\PigHoush Proxy\更新日志.md")
s = p.read_text(encoding="utf-8", newline="")
print("len", len(s))
print("head", repr(s[:30]))
anchor = "# PigHoush Proxy 更新日志\r\n\r\n"
print("anchor in s ->", anchor in s)
print("len anchor", len(anchor))
