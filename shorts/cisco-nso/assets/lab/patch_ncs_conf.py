"""Apply the three edits we need to Cisco's own /defaults/ncs.conf (so no vendor file is published):
1. local authentication on (vendor default is PAM-only, so ADMIN_USERNAME/ADMIN_PASSWORD would do nothing);
2. listeners on `::` instead of `0.0.0.0` (Datum Instances are IPv6-only);
3. webui/match-host-name=false (default rejects any Host other than `localhost`, i.e. anything behind a proxy).
Usage: python3 patch_ncs_conf.py /defaults/ncs.conf"""
import re, sys
p = sys.argv[1]
s = open(p).read()
s, n1 = re.subn(r"(<local-authentication>\s*<enabled>)false", r"\1true", s)
s, n2 = re.subn(r"0\.0\.0\.0", "::", s)
s, n3 = re.subn(r"<webui>\n", "<webui>\n    <match-host-name>false</match-host-name>\n", s, count=1)
assert (n1, n3) == (1, 1) and n2 > 0, (n1, n2, n3)
open(p, "w").write(s)
