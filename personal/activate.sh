#!/bin/sh
# Only after approval of public HTTPS, HTTP-01 and the Let's Encrypt terms.
set -eu
cd "$(dirname "$0")/.."
PANEL_IP=$(sed -n "s/^PANEL_IP=//p" .env)
sh personal/compose.sh run --pull never --rm --no-deps -T -e ONCE=1 issuer
sh personal/compose.sh run --pull never --rm --no-deps -T --entrypoint python issuer -c '
import os
from cryptography import x509
from ipaddress import ip_address
from pathlib import Path
src=Path("/etc/letsencrypt/live/personal-ip")
cert=x509.load_pem_x509_certificate((src/"cert.pem").read_bytes())
assert ip_address(os.environ["PANEL_IP"]) in cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress)
assert (src/"fullchain.pem").read_bytes()==Path("/tls/current/fullchain.pem").read_bytes()
'
sh personal/compose.sh up -d --pull never --no-build --wait --wait-timeout 45 app web issuer
curl --noproxy '*' -fsS --retry 4 --retry-connrefused --max-time 8 "https://$PANEL_IP:8443/" | grep -q 'id="login"'
